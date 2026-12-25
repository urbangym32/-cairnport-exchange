#!/usr/bin/env bash
# Cairnport swap seller kit: run Cairnport's VEY seller (BTC -> VEY atomic swaps) and Cairnport's
# rendezvous point on an Ubuntu server, Tor only. See deploy/swap-seller/README.md. Run as root
# (sudo) from the unpacked cairnport-swap-seller folder of a signed Portwallet release:
#
#   sudo ./cairnport-seller.sh install --btc 0.00011  install, start, print the release lines
#                                                     (fixed price in BTC per VEY)
#   sudo ./cairnport-seller.sh price --btc 0.00011    change the fixed price
#   sudo ./cairnport-seller.sh limits MIN MAX         smallest and largest buy, in BTC
#   sudo ./cairnport-seller.sh ids                    the lines for swap/portwallet/release-inputs/
#   sudo ./cairnport-seller.sh address                the seller's VEY address (send its VEY here)
#   sudo ./cairnport-seller.sh balance                the seller's VEY and BTC balances
#   sudo ./cairnport-seller.sh backup                 write the wallet secrets to one file (never shown)
#   sudo ./cairnport-seller.sh status                 what runs, prices, recent log lines
#   sudo ./cairnport-seller.sh rekey                  new seed, wallets and peer id (old data kept aside)
#   sudo ./cairnport-seller.sh remove                 stop and disable (wallets and onion keys stay)
#
# It touches nothing else on the server: its own user (cpseller), its own Tor instance
# (tor@cpseller: SOCKS 127.0.0.1:9190, onions for the seller 9939 and the rendezvous point 8888),
# its own folders (/opt/cairnport-seller, /etc/cairnport/seller, /var/lib/cairnport-seller).
# It needs a VEY mainnet node with RPC on this machine (tries http://127.0.0.1:58089, then
# :58081); override with VEY_NODE=http://127.0.0.1:PORT. Bitcoin comes from public
# Electrum servers over Tor (no Bitcoin node needed).
set -euo pipefail
umask 022

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FILES="$HERE/files"
OPT=/opt/cairnport-seller
ETC=/etc/cairnport/seller
VAR=/var/lib/cairnport-seller
INSTANCE=cpseller
HS=/var/lib/tor-instances/$INSTANCE
VEY_NODE=${VEY_NODE:-}
PEER='12D3KooW[1-9A-HJ-NP-Za-km-z]{44}'
# The same independent public TLS servers the app uses (eigenwallet patch 0098).
ELECTRUM='"ssl://electrum.blockstream.info:50002", "ssl://bitcoin.stackwallet.com:50002", "ssl://btc-electrum.cakewallet.com:50002", "ssl://bitcoin.mullvad.net:5010", "ssl://electrum.diynodes.com:50022", "ssl://electrum.acinq.co:50002"'

say()  { printf '\n[cairnport-seller] %s\n' "$*"; }
die()  { printf '\n[cairnport-seller] ERROR: %s\n' "$*" >&2; exit 1; }
need_root() { [ "$(id -u)" = 0 ] || die "run this with sudo"; }

port_check() { # free, or held by our own unit
    [ -z "$(ss -Hltn "sport = :$1" 2>/dev/null)" ] && return 0
    systemctl is-active --quiet "$2" && return 0
    die "port $1 is already used by another program: $(ss -Hltnp "sport = :$1" || true)"
}

onion() { cat "$HS/$1/hostname" 2>/dev/null | sed 's/\.onion$//'; }

# BTC per VEY from --btc N. (No USD option: the price node quotes in XMR terms, so a USD
# conversion there would be easy to get wrong; work it out from the BTC price yourself.)
price_btc() {
    case "${1:-}" in
        --btc) [[ "${2:-}" =~ ^0?\.[0-9]{1,8}$|^[0-9]+(\.[0-9]{1,8})?$ ]] || die "--btc needs a number like 0.00005"; printf '%s' "$2" ;;
        *) die "give the price as --btc N (BTC per VEY)" ;;
    esac
}

vey_ok() { curl -fsS --max-time 10 "$1/get_info" 2>/dev/null | grep -qE '"mainnet": *true'; }

# The given VEY_NODE, else the restricted RPC 58089, else the loopback-only full RPC 58081 (some
# nodes reset connections on 58089 when its per-IP connection limit is reached). Retries each.
find_vey_node() {
    local u i
    for u in ${VEY_NODE:-http://127.0.0.1:58089 http://127.0.0.1:58081}; do
        for i in 1 2 3; do vey_ok "$u" && { printf '%s' "$u"; return 0; }; sleep 3; done
    done
    return 1
}

write_config() { # write_config PRICE MIN MAX
    local s r rid
    s="$(onion seller)"; r="$(onion rendezvous)"; rid="$(cat "$ETC/rendezvous.peer" 2>/dev/null || true)"
    [ -n "$s" ] && [ -n "$r" ] && [ -n "$rid" ] || die "onions or rendezvous peer id missing (run install)"
    # Plain redirection: some install(1) builds (uutils, Ubuntu 25.10+) refuse /dev/stdin.
    : > "$ETC/config.toml"; chgrp cpseller "$ETC/config.toml"; chmod 0640 "$ETC/config.toml"
    cat > "$ETC/config.toml" <<EOF
# Written by deploy/swap-seller/cairnport-seller.sh. Change it with that script (price, limits).
[data]
dir = "$VAR/seller"

[network]
listen = ["/ip4/127.0.0.1/tcp/9939"]
rendezvous_point = ["/onion3/$r:8888/p2p/$rid"]
external_addresses = ["/onion3/$s:9939"]

[bitcoin]
electrum_rpc_urls = [$ELECTRUM]
target_block = 3
network = "Mainnet"
use_mempool_space_fee_estimation = false

[monero]
daemon_url = "$VEY_NODE"
network = "Mainnet"
trusted_daemon = true

[tor]
register_hidden_service = false
hidden_service_num_intro_points = 3
wormhole_enabled = false

[maker]
min_buy_btc = $2
max_buy_btc = $3
ask_spread = 0
cairnport_fixed_price_btc_per_vey = $1
developer_tip = 0
hermes_enabled = false
price_ticker_source_kraken_enabled = false
price_ticker_source_bitfinex_enabled = false
price_ticker_source_htx_enabled = false
price_ticker_source_hyperliquid_enabled = false
EOF
    printf 'PRICE=%s\nMIN=%s\nMAX=%s\nVEY_NODE=%s\n' "$1" "$2" "$3" "$VEY_NODE" > "$ETC/settings"
}

setting() { sed -n "s/^$1=//p" "$ETC/settings" 2>/dev/null; }

wait_peer() { # wait_peer UNIT TEXT SINCE: the peer id from the unit's log line containing TEXT, logged after SINCE (unix time)
    local id="" i
    for i in $(seq 1 300); do
        id="$(journalctl -u "$1" -o cat --no-pager --since "@$3" 2>/dev/null | grep -F "$2" | grep -oE "$PEER" | tail -n1 || true)"
        [ -n "$id" ] && { printf '%s' "$id"; return 0; }
        sleep 2
    done
    return 1
}

cmd_install() {
    need_root
    local price min max
    price="$(price_btc "$@")"; min="${MIN_BTC:-0.0001}"; max="${MAX_BTC:-0.001}"
    for b in cairnport-swap-seller rendezvous-node veylorah-wallet-rpc; do
        [ -x "$HERE/$b" ] || [ -f "$HERE/$b" ] || die "$b is missing: run this from the unpacked cairnport-swap-seller folder"
    done
    VEY_NODE="$(find_vey_node)" || die "no VEY mainnet node answers on 127.0.0.1:58089 or :58081 (set VEY_NODE=http://127.0.0.1:PORT)"
    say "VEY node: $VEY_NODE"
    port_check 9939 cairnport-seller; port_check 8888 cairnport-rendezvous; port_check 8889 cairnport-rendezvous; port_check 9190 "tor@$INSTANCE"

    say "Packages (tor)"
    DEBIAN_FRONTEND=noninteractive apt-get install -y -q tor curl python3 >/dev/null
    id cpseller >/dev/null 2>&1 || useradd --system --home-dir "$VAR" --shell /usr/sbin/nologin cpseller
    install -d -m 0755 "$OPT/bin"; install -d -m 0750 -o root -g cpseller "$ETC"
    install -d -m 0700 -o cpseller -g cpseller "$VAR" "$VAR/seller" "$VAR/rendezvous"
    for b in cairnport-swap-seller rendezvous-node veylorah-wallet-rpc; do install -m 0755 "$HERE/$b" "$OPT/bin/$b"; done
    printf 'CAIRNPORT_VEY_WALLET_RPC_SHA256=%s\n' "$(sha256sum "$OPT/bin/veylorah-wallet-rpc" | cut -d' ' -f1)" > "$ETC/seller.env"

    say "Tor instance tor@$INSTANCE (seller and rendezvous onions)"
    if [ ! -d "/etc/tor/instances/$INSTANCE" ] || ! id "_tor-$INSTANCE" >/dev/null 2>&1; then tor-instance-create "$INSTANCE"; fi
    install -m 0644 "$FILES/torrc.$INSTANCE" "/etc/tor/instances/$INSTANCE/torrc"
    systemctl enable "tor@$INSTANCE.service" >/dev/null 2>&1; systemctl restart "tor@$INSTANCE.service"
    for i in $(seq 1 60); do [ -n "$(onion seller)" ] && [ -n "$(onion rendezvous)" ] && break; sleep 2; done
    [ -n "$(onion seller)" ] && [ -n "$(onion rendezvous)" ] || die "Tor did not create the onions (journalctl -u tor@$INSTANCE)"

    say "Rendezvous point"
    install -m 0644 "$FILES/cairnport-rendezvous.service" "$FILES/cairnport-seller.service" /etc/systemd/system/
    [ -f "$ETC/rendezvous.env" ] || printf 'VERIFIED_SELLER_ARGS=\n' > "$ETC/rendezvous.env"
    systemctl daemon-reload; systemctl enable cairnport-rendezvous.service >/dev/null 2>&1
    t=$(date +%s); systemctl restart cairnport-rendezvous.service
    wait_peer cairnport-rendezvous "Rendezvous server peer id" "$t" > "$ETC/rendezvous.peer" || die "rendezvous point did not start (journalctl -u cairnport-rendezvous)"

    say "Seller (fixed price $price BTC per VEY, buys from $min to $max BTC)"
    write_config "$price" "$min" "$max"
    systemctl enable cairnport-seller.service >/dev/null 2>&1
    start_seller_and_verify
    cmd_ids
    say "Next: back up the wallet secrets to a file (sudo ./cairnport-seller.sh backup), then send VEY to the address from: sudo ./cairnport-seller.sh address"
}

start_seller_and_verify() { # (re)start the seller, read its peer id, let the rendezvous point trust it
    local t; t=$(date +%s)
    systemctl restart cairnport-seller.service
    wait_peer cairnport-seller "New listen address reported" "$t" > "$ETC/seller.peer" || die "seller did not report its address within 10 minutes (journalctl -u cairnport-seller)"
    # The rendezvous point always lets Cairnport's own seller register (--verified-seller).
    printf 'VERIFIED_SELLER_ARGS=--verified-seller %s\n' "$(cat "$ETC/seller.peer")" > "$ETC/rendezvous.env"
    systemctl restart cairnport-rendezvous.service
}

# New seller identity (after its secrets were exposed): the old data folder is moved aside, not
# deleted, a new seed and wallets are made, and the new peer id is verified at the rendezvous
# point. The onions stay. Then the old wallets' balances are read, for information only.
cmd_rekey() {
    need_root
    [ -d "$VAR/seller" ] || die "not installed"
    local old="$VAR/seller.replaced-$(date +%Y%m%d%H%M%S)"
    systemctl stop cairnport-seller.service
    mv "$VAR/seller" "$old"
    install -d -m 0700 -o cpseller -g cpseller "$VAR/seller"
    say "Old seller data kept in $old; starting a new seller (can take a few minutes)"
    start_seller_and_verify
    cmd_ids
    say "Old wallets' balances (information only; reading can take a few minutes over Tor)"
    sed "s#^dir = .*#dir = \"$old\"#" "$ETC/config.toml" > "$ETC/config-old.toml"
    chgrp cpseller "$ETC/config-old.toml"; chmod 0640 "$ETC/config-old.toml"
    runuser -u cpseller -- env HOME="$VAR" NO_COLOR=1 CAIRNPORT_NETWORK=tor CAIRNPORT_TOR_SOCKS=127.0.0.1:9190 \
        CAIRNPORT_VEY_WALLET_RPC="$OPT/bin/veylorah-wallet-rpc" $(cat "$ETC/seller.env") \
        timeout 900 "$OPT/bin/cairnport-swap-seller" --config "$ETC/config-old.toml" balance 2>&1 \
        | grep -viE 'xprv|tprv|seed|mnemonic|spend.?key|view.?key|descriptor' | grep -iE 'balance|error|fail' | tail -n 8 || true
    rm -f "$ETC/config-old.toml"
}

cmd_ids() {
    local s r rid sid
    s="$(onion seller)"; r="$(onion rendezvous)"; rid="$(cat "$ETC/rendezvous.peer" 2>/dev/null)"; sid="$(cat "$ETC/seller.peer" 2>/dev/null)"
    [ -n "$rid" ] && [ -n "$sid" ] || die "not installed yet"
    cat <<EOF

==== CAIRNPORT SELLER LINES (send these back) ====
verified-sellers.txt: $sid
rendezvous.txt: /onion3/$r:8888/p2p/$rid
seller address: /onion3/$s:9939/p2p/$sid
==================================================
EOF
}

restart_seller() { systemctl restart cairnport-seller.service; say "Seller restarted"; }

cmd_price() { need_root; VEY_NODE="$(setting VEY_NODE)"; write_config "$(price_btc "$@")" "$(setting MIN)" "$(setting MAX)"; restart_seller; say "Price now $(setting PRICE) BTC per VEY"; }

cmd_limits() {
    need_root
    [[ "${1:-}" =~ ^[0-9]*\.?[0-9]+$ && "${2:-}" =~ ^[0-9]*\.?[0-9]+$ ]] || die "usage: limits MIN_BTC MAX_BTC (e.g. limits 0.0001 0.002)"
    VEY_NODE="$(setting VEY_NODE)"; write_config "$(setting PRICE)" "$1" "$2"; restart_seller
}

seller_cmd() { # run a seller command as cpseller while the service is stopped
    systemctl stop cairnport-seller.service
    trap 'systemctl start cairnport-seller.service' EXIT
    runuser -u cpseller -- env HOME="$VAR" NO_COLOR=1 CAIRNPORT_NETWORK=tor CAIRNPORT_TOR_SOCKS=127.0.0.1:9190 \
        CAIRNPORT_VEY_WALLET_RPC="$OPT/bin/veylorah-wallet-rpc" $(cat "$ETC/seller.env") \
        "$OPT/bin/cairnport-swap-seller" --config "$ETC/config.toml" "$@"
}

cmd_address() {
    need_root
    local a
    a="$(journalctl -u cairnport-seller -o cat --no-pager -n 2000 | grep -F 'Monero wallet address' | grep -oE '[1-9A-HJ-NP-Za-km-z]{90,110}' | tail -n1 || true)"
    [ -n "$a" ] || die "address not in the log yet; wait a minute (sudo ./cairnport-seller.sh status)"
    printf '\nSeller VEY address (send the VEY to sell here):\n%s\n' "$a"
}

cmd_balance() { need_root; seller_cmd balance; }

cmd_backup() {
    # Never prints a secret: writes the VEY wallet seed and seed.pem (Bitcoin wallet, peer id and
    # swap keys all derive from it) to one 0600 file for the operator to copy off the server and
    # then shred. Nothing to copy from the screen, nothing to paste anywhere.
    need_root
    local d out
    out="/root/cairnport-seller-backup-$(date +%Y%m%d%H%M).tar"
    d="$(mktemp -d)"; chmod 0700 "$d"
    seller_cmd export-monero-wallet > "$d/vey-wallet-seed.txt" 2>/dev/null
    grep -q 'Seed' "$d/vey-wallet-seed.txt" || { rm -rf "$d"; die "could not read the VEY wallet seed"; }
    cp "$VAR/seller/seed.pem" "$d/btc-and-identity-seed.pem"
    (umask 077; tar -C "$d" -cf "$out" .)
    rm -rf "$d"
    say "Backup written to $out (secret: copy it to an offline place, then: shred -u $out). It was not shown on screen; never paste it anywhere."
}

cmd_status() {
    for u in "tor@$INSTANCE" cairnport-rendezvous cairnport-seller; do printf '  %-24s %s\n' "$u" "$(systemctl is-active "$u" 2>/dev/null || true)"; done
    [ -f "$ETC/settings" ] && printf '  price %s BTC per VEY, buys %s to %s BTC\n' "$(setting PRICE)" "$(setting MIN)" "$(setting MAX)"
    echo; journalctl -u cairnport-seller -o cat --no-pager -n 15 2>/dev/null || true
}

cmd_remove() {
    need_root
    systemctl disable --now cairnport-seller.service cairnport-rendezvous.service "tor@$INSTANCE.service" 2>/dev/null || true
    say "Stopped. Wallets ($VAR), onion keys ($HS) and settings ($ETC) are kept."
}

case "${1:-}" in
    install) shift; cmd_install "$@" ;;
    price)   shift; cmd_price "$@" ;;
    limits)  shift; cmd_limits "$@" ;;
    ids)     cmd_ids ;;
    address) cmd_address ;;
    balance) cmd_balance ;;
    backup)  cmd_backup ;;
    status)  cmd_status ;;
    remove)  cmd_remove ;;
    rekey)   cmd_rekey ;;
    *) sed -n '2,17p' "$0"; exit 1 ;;
esac
