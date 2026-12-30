#!/bin/bash
# Cairnport arbitrator server ("box"): runs the 3 arbitrators and the launch admin nodes headless, as services.
# Run as root on the arbitrator server. Steps:
#   ./cairnport-box.sh install              download + verify the release daemon, install the API client
#   ./cairnport-box.sh arbitrators          start arbitrators 1-3 as services (asks each account password once) and register them
#   ./cairnport-box.sh admin envy|pavilion|victus   set up that PC's admin key and sign its launch actions (paste signatures from Electrum)
#   ./cairnport-box.sh market               public market-data node (open offers, volume) for the website
#   ./cairnport-box.sh status               show services, registered arbitrators and the admin state
#   ./cairnport-box.sh stop-admins          stop the admin nodes once the launch actions are done
#   ./cairnport-box.sh upgrade TAG          install the signed release TAG's daemon and restart the running nodes on it
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
TAG=${CAIRNPORT_TAG:-haveno-v1.0.0-mainnet}
REL=https://github.com/urbangym32/-cairnport-exchange/releases/download/$TAG
MINISIGN_KEY=RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by
OPT=/opt/cairnport
NODES=/etc/cairnport/nodes
LIB=/usr/local/lib/cairnport
CPCTL="python3 -I $LIB/cpctl.py"

say() { printf '\n[cairnport] %s\n' "$*"; }
die() { printf '\n[cairnport] ERROR: %s\n' "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "run as root"

cmd_install() {
    apt-get install -y -q minisign python3-grpcio python3-grpc-tools openjdk-21-jre-headless curl >/dev/null
    local t; t="$(mktemp -d)"
    (cd "$t" && curl -fsSLO "$REL/daemon.jar" && curl -fsSLO "$REL/SHA256SUMS.txt" && curl -fsSLO "$REL/SHA256SUMS.txt.minisig")
    minisign -V -P "$MINISIGN_KEY" -m "$t/SHA256SUMS.txt" || die "release signature does not verify"
    (cd "$t" && grep ' daemon.jar$' SHA256SUMS.txt | sha256sum -c -) || die "daemon.jar hash does not match the signed release"
    local h; h="$(sha256sum "$t/daemon.jar" | cut -c1-16)"
    install -d -m 755 "$OPT/daemon/$h" "$LIB"
    install -m 644 "$t/daemon.jar" "$OPT/daemon/$h/daemon.jar"
    ln -sfn "$OPT/daemon/$h" "$OPT/daemon/current"
    install -m 644 "$HERE/cpctl.py" "$LIB/cpctl.py"
    python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import cpctl; print("\n".join(cpctl.PINNED))' "$LIB" > "$LIB/pinned-arbitrators.txt"
    install -d -m 755 "$LIB/certs" && install -m 644 "$HERE"/mainnet-certs/*.b64 "$LIB/certs/"
    install -d -m 700 "$NODES"
    rm -rf "$t"
    say "Installed release daemon $h. Next: ./cairnport-box.sh arbitrators"
}

# write_unit NAME USER DATADIR NODEPORT APIPORT HEAP [OPEN-FLAGS] [EXTRA-JVM-OPTIONS]
write_unit() {
    local name=$1 user=$2 dir=$3 np=$4 apip=$5 heap=$6 oflags=${7:-} jopts=${8:-}
    cat > "/etc/systemd/system/cairnport-$name.service" <<EOF
[Unit]
Description=Cairnport node $name (VEY mainnet)
After=network-online.target tor.service cp-vey.service
Wants=network-online.target

[Service]
User=$user
Group=$user
SupplementaryGroups=debian-tor cairnport-rpc
WorkingDirectory=$dir
StandardInput=null
ExecStart=/usr/bin/java -Xmx$heap -XX:-UseBASE64Intrinsics -XX:+DisableAttachMechanism $jopts \\
  -Dcairnport.btcRpc=http://127.0.0.1:8332 -Dcairnport.btcRpcPasswordFile=/etc/cairnport/btc-rpc-password \\
  -Dcairnport.xmrCheckRpc=http://127.0.0.1:18083 -Dcairnport.xmrCheckDaemon=http://127.0.0.1:18081 \\
  -Dcairnport.xmrRpcPasswordFile=/etc/cairnport/xmr-rpc-password \\
  -cp $OPT/daemon/current/daemon.jar haveno.daemon.app.HavenoDaemonMain \\
  --baseCurrencyNetwork=VEY_MAINNET --appDataDir=$dir --nodePort=$np --apiPort=$apip \\
  --torControlPort=9051 --torControlCookieFile=/run/tor/control.authcookie --torControlUseSafeCookieAuth \\
  --xmrNode=http://127.0.0.1:58081
ExecStartPost=+$CPCTL open $name $oflags
Restart=on-failure
RestartSec=30
TimeoutStartSec=2400
TimeoutStopSec=120
UMask=0077

[Install]
WantedBy=multi-user.target
EOF
}

# node_files NAME DATADIR APIPORT USER: API password in the node's own config file, details for cpctl
node_files() {
    local name=$1 dir=$2 apip=$3 user=$4 nd="$NODES/$1"
    install -d -m 700 "$nd"
    [ -s "$nd/api-password" ] || openssl rand -hex 24 > "$nd/api-password"
    [ -s "$nd/admin-password" ] || openssl rand -hex 16 > "$nd/admin-password"
    echo "$apip" > "$nd/port"; echo "$dir" > "$nd/datadir"
    local props="$dir/haveno.properties"
    touch "$props"; sed -i '/^apiPassword=/d' "$props"
    echo "apiPassword=$(cat "$nd/api-password")" >> "$props"
    chown "$user:$user" "$props"; chmod 600 "$props"
    chmod 600 "$nd"/*
}

cmd_arbitrators() {
    [ -e "$OPT/daemon/current/daemon.jar" ] || die "run './cairnport-box.sh install' first"
    local n u dir pw
    for n in 1 2 3; do
        u=arb$n
        id "$u" >/dev/null 2>&1 || die "no login $u on this server"
        # the app folder whose identity file holds this arbitrator's pinned line (never a fresh folder: its identity
        # would differ from the release pin)
        local want f; want="$(sed -n "${n}p" "$LIB/pinned-arbitrators.txt")"
        dir=""
        while IFS= read -r f; do
            [ "$(tr -d '[:space:]' < "$f")" = "$want" ] && { dir="$(dirname "$f")"; break; }
        done < <(find /home/$u /root -maxdepth 6 -name cairnport-arbitrator-identity-VEY_MAINNET.txt 2>/dev/null)
        if [ -z "$dir" ]; then
            find /home/$u /root -maxdepth 6 -name cairnport-arbitrator-identity-VEY_MAINNET.txt -printf '%p: ' -exec cat {} \; 2>/dev/null || true
            die "$u: no app folder holds the pinned identity ${want%%|*}; nothing started for it"
        fi
        case "$dir" in /home/$u/*) ;; *) die "$u: the pinned identity is in $dir, outside /home/$u; move that folder into /home/$u/.local/share/ first" ;; esac
        say "Arbitrator $n: app folder $dir holds the pinned identity ${want%%.onion*}..."
        systemctl stop "cairnport-$u" 2>/dev/null || true
        pkill -TERM -u "$u" -f 'java' 2>/dev/null && sleep 15 || true
        pkill -KILL -u "$u" -f 'java' 2>/dev/null || true
        node_files "$u" "$dir" "998$n" "$u"
        if [ ! -s "$NODES/$u/account-password" ]; then
            read -r -s -p "Type the account password of arbitrator $n (the one set when its app first started), then Enter: " pw; echo
            [ -n "$pw" ] || die "empty password"
            printf '%s' "$pw" > "$NODES/$u/account-password"; chmod 600 "$NODES/$u/account-password"
        fi
        write_unit "$u" "$u" "$dir" "999$n" "998$n" 2g --no-create
    done
    systemctl daemon-reload
    for n in 1 2 3; do
        say "Starting arbitrator $n (first start takes a few minutes)"
        systemctl enable -q cairnport-arb$n
        systemctl restart cairnport-arb$n || { journalctl -u cairnport-arb$n -n 15 --no-pager | cut -c1-240; die "arbitrator $n did not start; if it says the password is wrong, run: rm $NODES/arb$n/account-password, then this command again"; }
    done
    for n in 1 2 3; do $CPCTL register arb$n; done
    say "All 3 arbitrators run as services and are registered. Next: ./cairnport-box.sh admin envy"
}

admin_node() { # admin_node NAME N: an admin node in login cpadmin
    local name=$1 n=$2 dir=/home/cpadmin/$1
    id cpadmin >/dev/null 2>&1 || { adduser --disabled-password --comment "" cpadmin >/dev/null; usermod -aG debian-tor,cairnport-rpc cpadmin; chmod 750 /home/cpadmin; }
    install -d -m 700 -o cpadmin -g cpadmin "$dir"
    node_files "$name" "$dir" "998$n" cpadmin
    [ -s "$NODES/$name/account-password" ] || { openssl rand -hex 16 > "$NODES/$name/account-password"; chmod 600 "$NODES/$name/account-password"; }
    write_unit "$name" cpadmin "$dir" "999$n" "998$n" 1g
    systemctl daemon-reload; systemctl enable -q "cairnport-$name"
    say "Starting admin node $name (first start creates its wallet, a few minutes)"
    systemctl start "cairnport-$name" || { journalctl -u "cairnport-$name" -n 15 --no-pager | cut -c1-240; die "admin node $name did not start"; }
}

cmd_admin() {
    [ -e "$LIB/cpctl.py" ] || die "run './cairnport-box.sh install' first"
    local C=$LIB/certs
    case "${1:-}" in
        envy)
            admin_node adm-arb1 4
            $CPCTL admin-setup adm-arb1 --wallet cairnport-arbadmin-1 --pub 03e2917f53d0123b0bef7b3ad0231c1cc99b09568ba41e36d1a41be8dcf772e33f \
                --cert $C/cert-arbitrator-admin-1.b64 --approval $C/approve-arbitrator-admin-1.b64
            $CPCTL add-arbitrators adm-arb1 --wallet cairnport-arbadmin-1
            say "Envy done. Next, with the Pavilion's Electrum: ./cairnport-box.sh admin pavilion" ;;
        pavilion)
            admin_node adm-arb2 5
            $CPCTL admin-setup adm-arb2 --wallet cairnport-arbadmin-2 --pub 0252350bb79f2a6a6d9c48f837800672e4411567c536f1b9b3179ac50d06a15968 \
                --cert $C/cert-arbitrator-admin-2.b64 --approval $C/approve-arbitrator-admin-2.b64
            $CPCTL cosign adm-arb2 --wallet cairnport-arbadmin-2 --type ARBITRATOR_ADD --expect 3
            say "Pavilion done: the 3 arbitrators are admitted. Next, with the Victus's Electrum: ./cairnport-box.sh admin victus" ;;
        victus)
            admin_node adm-price 6
            $CPCTL admin-setup adm-price --wallet cairnport-pricing-1 --pub 022761b5d4315aa67acaf512033bff874bdcd4479973bf7938232b00fcb52b28ec \
                --cert $C/cert-pricing-admin-1.b64 --approval $C/approve-pricing-admin-1.b64
            $CPCTL set-price adm-price --wallet cairnport-pricing-1 --usd 5 --markets BTC,XMRM
            say "Victus done: VEY is fixed at 5 USD. Check with ./cairnport-box.sh status" ;;
        *) die "say which PC: admin envy, admin pavilion or admin victus" ;;
    esac
}

# The public market-data node: an ordinary node (no keys, no trades) that serves the read-only market-data API
# (open offers, 24 h volume) on 127.0.0.1:8095 and as its own onion, for the website's live markets page.
cmd_market() {
    [ -e "$LIB/cpctl.py" ] || die "run './cairnport-box.sh install' first"
    local dir=/home/cpmarket/market
    id cpmarket >/dev/null 2>&1 || { adduser --disabled-password --comment "" cpmarket >/dev/null; usermod -aG debian-tor,cairnport-rpc cpmarket; chmod 750 /home/cpmarket; }
    install -d -m 700 -o cpmarket -g cpmarket "$dir"
    node_files market "$dir" 9987 cpmarket
    [ -s "$NODES/market/account-password" ] || { openssl rand -hex 16 > "$NODES/market/account-password"; chmod 600 "$NODES/market/account-password"; }
    write_unit market cpmarket "$dir" 9997 9987 1g "" "-Dcairnport.marketApiPort=8095 -Dcairnport.marketApiOnion=true"
    systemctl daemon-reload; systemctl enable -q cairnport-market
    say "Starting the market-data node (first start creates its wallet, a few minutes)"
    systemctl restart cairnport-market || { journalctl -u cairnport-market -n 15 --no-pager | cut -c1-240; die "market-data node did not start"; }
    market_onion
}

market_onion() { # waits for the API's onion service and prints it (the log hides onion names, so read the key folder)
    local o="" f
    for _ in $(seq 1 60); do
        if grep -aq 'market-data API onion service' /home/cpmarket/market/haveno.log 2>/dev/null; then
            f="$(find /home/cpmarket/market -path '*cairnport-market-api*' -name hostname -type f 2>/dev/null | head -n1 || true)"
            [ -n "$f" ] && o="$(grep -oE '^[a-z2-7]{56}\.onion' "$f" | head -n1 || true)"
        fi
        [ -n "$o" ] && break
        sleep 10
    done
    [ -n "$o" ] || die "the market-data onion did not appear within 10 minutes (see /home/cpmarket/market/haveno.log)"
    echo "$o" > "$NODES/market/onion"
    say "Market-data API onion (public; give this line to the website server):"
    echo "market-api $o"
}

cmd_upgrade() { # upgrade TAG: verify and install that release's daemon, then restart every node that runs
    local tag="${1:-}" before s
    [[ $tag =~ ^haveno-v[0-9]+\.[0-9]+\.[0-9]+-mainnet$ ]] || die "give the release tag, for example: ./cairnport-box.sh upgrade haveno-v1.0.4-mainnet"
    before="$(readlink -f "$OPT/daemon/current" 2>/dev/null || true)"
    local code f
    code="$(curl -s -m 10 -o /dev/null -w '%{http_code}' -d '{}' http://127.0.0.1:58081/get_transaction_pool || true)"
    [ "$code" = 200 ] || die "the VEY node's full RPC 127.0.0.1:58081 does not answer get_transaction_pool (got '$code'); nothing changed"
    CAIRNPORT_TAG="$tag" bash "$0" install
    # 1.0.5: the arbitrators need the node's full RPC (127.0.0.1 only): the restricted port 58089 answers 404 to
    # get_transaction_pool, which they need to check reserve and deposit transactions, so every offer was refused.
    for f in /etc/systemd/system/cairnport-arb1.service /etc/systemd/system/cairnport-arb2.service /etc/systemd/system/cairnport-arb3.service /etc/systemd/system/cairnport-market.service; do
        [ -f "$f" ] && grep -q -- '--xmrNode=http://127.0.0.1:58089' "$f" || continue
        sed -i 's#--xmrNode=http://127.0.0.1:58089#--xmrNode=http://127.0.0.1:58081#' "$f"
        say "$(basename "$f" .service) now uses the node's full RPC 127.0.0.1:58081"
    done
    systemctl daemon-reload
    for s in cairnport-arb1 cairnport-arb2 cairnport-arb3 cairnport-market; do
        systemctl is-active --quiet "$s" || continue
        say "Restarting $s on the new daemon"
        systemctl restart "$s" || { journalctl -u "$s" -n 15 --no-pager | cut -c1-240; die "$s did not start again (the old daemon is kept in $before: ln -sfn $before $OPT/daemon/current, then restart)"; }
    done
    say "Upgraded to $tag. The arbitrators' onions need a few minutes to be reachable again."
}

cmd_status() {
    local s
    for s in cp-vey cp-btc cp-xmr cp-xmr-check cairnport-market cairnport-arb1 cairnport-arb2 cairnport-arb3 cairnport-adm-arb1 cairnport-adm-arb2 cairnport-adm-price; do
        systemctl cat "$s" >/dev/null 2>&1 && printf '  %-24s %s\n' "$s" "$(systemctl is-active "$s" || true)"
    done
    [ -s "$NODES/market/onion" ] && echo "  market-api $(cat "$NODES/market/onion")"
    for s in adm-price adm-arb2 adm-arb1; do
        systemctl is-active -q "cairnport-$s" 2>/dev/null && { $CPCTL status "$s"; return; }
    done
    return 0
}

cmd_stop_admins() {
    local s; for s in adm-arb1 adm-arb2 adm-price; do systemctl disable -q --now "cairnport-$s" 2>/dev/null || true; done
    say "Admin nodes stopped (their keys stay on your PCs; start one again with: ./cairnport-box.sh admin <pc>)"
}

case "${1:-}" in
    install) cmd_install ;;
    arbitrators) cmd_arbitrators ;;
    admin) shift; cmd_admin "$@" ;;
    market) cmd_market ;;
    market-onion) market_onion ;;
    status) cmd_status ;;
    stop-admins) cmd_stop_admins ;;
    upgrade) shift; cmd_upgrade "$@" ;;
    *) die "usage: $0 install | arbitrators | admin envy|pavilion|victus | market | status | stop-admins" ;;
esac
