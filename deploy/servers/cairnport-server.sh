#!/usr/bin/env bash
# Cairnport server kit: seed node and price node on an Ubuntu 26.04 server, Tor only.
# See deploy/servers/README.md. Run as root (sudo) from this folder:
#
#   sudo ./cairnport-server.sh prepare [--price] [--vey-rpc-port N]
#                                                     packages, users, Tor instances, firewall; prints the onions
#   sudo ./cairnport-server.sh price                 build and start the price node (after prepare --price)
#   sudo ./cairnport-server.sh seed --jar FILE --sums FILE --minisign-key KEY
#                                                     install and start the seed node from a release
#   sudo ./cairnport-server.sh status                what runs, the onions, leak counters, price check
#   sudo ./cairnport-server.sh backup-keys           copy the onion keys to one file to take off the server
#   sudo ./cairnport-server.sh remove                stop and remove everything Cairnport (onion keys are kept)
#
# It never touches other services: it adds its own users (cairnport-*), its own Tor instances
# (tor@cpseed, tor@cpprice), its own firewall tables (inet cairnport, ip cairnport_nat), and its own
# folders (/etc/cairnport, /opt/cairnport, /var/lib/cairnport-*). The system Tor (tor.service) is left
# as it is.
set -euo pipefail
umask 022

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FILES="$HERE/files"
ETC=/etc/cairnport
OPT=/opt/cairnport

# Pinned price node source (upstream haveno-dex/haveno-pricenode) and its submodules
PRICENODE_REPO=https://github.com/haveno-dex/haveno-pricenode.git
PRICENODE_COMMIT=3f0b1345bb789e1acbb41f0a48bce2100e08df53
PRICENODE_SUB_HAVENO=2312d05b48c92478c7f7a60816e9e9420c307a86
PRICENODE_SUB_GRADLE=7a66e5341f9d1bba2192d9dd0d772908f5c55185

MIN_JAVA=21.0.13.1      # red-team C-1
MIN_TOR=0.4.8.1         # onion-service proof of work

say()  { printf '\n[cairnport] %s\n' "$*"; }
die()  { printf '\n[cairnport] ERROR: %s\n' "$*" >&2; exit 1; }
need_root() { [ "$(id -u)" = 0 ] || die "run this with sudo"; }

version_ge() { # version_ge A B: A >= B
    [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -n1)" = "$2" ]
}

port_free_or_ours() { # port_free_or_ours PORT INSTANCE
    local owner
    owner="$(ss -Hltunp "sport = :$1" 2>/dev/null || true)"
    [ -z "$owner" ] && return 0
    # the port is ours if our own Tor instance holds it
    grep -q '(("tor",' <<<"$owner" && systemctl is-active --quiet "tor@$2" && return 0
    die "port $1 is already used by another program on this server: $owner"
}

check_os() {
    . /etc/os-release
    [ "${ID:-}" = ubuntu ] || die "this kit is written for Ubuntu (found ${ID:-unknown})"
    case "${VERSION_ID:-}" in
        26.04) ;;
        *) say "WARNING: written and tested for Ubuntu 26.04; this is ${VERSION_ID:-unknown}. Continuing." ;;
    esac
}

install_packages() {
    say "Installing packages (tor, vanguards, nftables, Java 21)"
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -q
    apt-get install -y -q tor vanguards nftables openjdk-21-jre-headless curl ca-certificates git
    local tv jv
    tv="$(tor --version | head -n1 | sed -E 's/^Tor version ([0-9.]+).*/\1/')"
    tv="${tv%.}"
    version_ge "$tv" "$MIN_TOR" || die "Tor $tv is too old (need $MIN_TOR or newer)"
    tor --list-modules | grep -q '^pow: yes' || die "this Tor was built without onion-service proof of work"
    jv="$(java -XshowSettings:properties -version 2>&1 | sed -n 's/^ *java.runtime.version = \([0-9.]*\).*/\1/p' | head -n1)"
    version_ge "$jv" "$MIN_JAVA" || die "Java $jv is too old (need $MIN_JAVA or newer, red-team C-1)"
    say "Tor $tv, Java $jv"
}

make_user() { # make_user NAME HOME
    if ! id "$1" >/dev/null 2>&1; then
        useradd --system --home-dir "$2" --create-home --shell /usr/sbin/nologin --user-group "$1"
    fi
    install -d -o "$1" -g "$1" -m 0700 "$2"
}

make_tor_instance() { # make_tor_instance NAME CONTROL_PORT TORRC PORTS...
    local name="$1" cport="$2" torrc="$3"; shift 3
    if [ ! -d "/etc/tor/instances/$name" ]; then
        tor-instance-create "$name"
    fi
    for p in "$@"; do port_free_or_ours "$p" "$name"; done
    printf 'CONTROL_PORT=%s\n' "$cport" > "$ETC/vanguards-$name.env"
    if install_if_changed "$FILES/$torrc" "/etc/tor/instances/$name/torrc"; then
        systemctl enable "tor@$name.service"
        systemctl restart "tor@$name.service"   # a changed torrc (first run, or a kit update)
    else
        systemctl enable --now "tor@$name.service"
    fi
    systemctl enable --now "cairnport-vanguards@$name.service"
}

wait_for_onion() { # wait_for_onion FILE
    local i
    for i in $(seq 1 60); do
        [ -s "$1" ] && return 0
        sleep 2
    done
    die "Tor did not create $1 (see: journalctl -u tor@...)"
}

FW_CONF="$ETC/firewall.conf"

render_firewall() { # writes and loads the firewall from files/cairnport-firewall.nft.in and $FW_CONF
    local port price=0
    port="$(sed -n 's/^VEY_RPC_PORT=\([0-9]*\)$/\1/p' "$FW_CONF")"
    [ -n "$port" ] || die "no VEY_RPC_PORT in $FW_CONF"
    # the price rules follow whether this server has a price node at all, never a command-line flag (review H2)
    id cairnport-price >/dev/null 2>&1 && price=1
    if [ $price = 1 ]; then
        sed -e "s/@VEY_RPC_PORT@/$port/g" -e 's/^@PRICE@//' "$FILES/cairnport-firewall.nft.in" > "$ETC/cairnport-firewall.nft.new"
    else
        sed -e "s/@VEY_RPC_PORT@/$port/g" -e '/^@PRICE@/d' "$FILES/cairnport-firewall.nft.in" > "$ETC/cairnport-firewall.nft.new"
    fi
    nft -c -f "$ETC/cairnport-firewall.nft.new" || die "firewall rules did not pass nft's check"
    mv "$ETC/cairnport-firewall.nft.new" "$ETC/cairnport-firewall.nft"
    chmod 0644 "$ETC/cairnport-firewall.nft"
    install -m 0644 "$FILES/cairnport-firewall.service" /etc/systemd/system/
    systemctl daemon-reload
    systemctl enable cairnport-firewall.service
    # reload the rules in place; restarting the unit would also restart the seed and price node
    if systemctl is-active --quiet cairnport-firewall.service; then
        nft -f "$ETC/cairnport-firewall.nft"
    else
        systemctl start cairnport-firewall.service
    fi
}

install_if_changed() { # install_if_changed SRC DEST: 0 if changed
    if [ -f "$2" ] && cmp -s "$1" "$2"; then return 1; fi
    install -m 0644 "$1" "$2"
    return 0
}

cmd_prepare() {
    local with_price=0 vey_port
    vey_port="$(sed -n 's/^VEY_RPC_PORT=\([0-9]*\)$/\1/p' "$FW_CONF" 2>/dev/null || true)"
    vey_port="${vey_port:-58089}"
    id cairnport-price >/dev/null 2>&1 && with_price=1   # once a price node, always (remove it with "remove")
    while [ $# -gt 0 ]; do
        case "$1" in
            --price) with_price=1 ;;
            --vey-rpc-port) vey_port="$2"; shift ;;
            *) die "unknown option for prepare: $1" ;;
        esac
        shift
    done
    case "$vey_port" in ''|*[!0-9]*) die "--vey-rpc-port must be a number" ;; esac
    [ "$vey_port" != 58081 ] || die "58081 is the VEY node's full-control RPC; give the seed the restricted port (58089)"
    check_os
    install_packages
    install -d -m 0755 "$ETC" "$OPT"

    say "Checking that Cairnport's ports are free"
    # 2002 and 8078 may be held by our own seed and price node on a re-run
    if ss -Hltn "sport = :2002" | grep -q . && ! systemctl is-active --quiet cairnport-seed; then
        die "port 2002 is used by another program"
    fi
    if [ $with_price = 1 ] && ss -Hltn "sport = :8078" | grep -q . && ! systemctl is-active --quiet cairnport-price; then
        die "port 8078 is used by another program"
    fi

    say "Creating users"
    make_user cairnport-seed /var/lib/cairnport-seed
    if [ $with_price = 1 ]; then
        make_user cairnport-price /var/lib/cairnport-price
        make_user cairnport-build /var/lib/cairnport-build
        # the running price node must not be able to leave settings for its next start (review M)
        install -d -o root -g root -m 0755 /var/lib/cairnport-price/.config
    fi

    say "Installing the Cairnport firewall (its own tables; other rules stay as they are)"
    printf 'VEY_RPC_PORT=%s\n' "$vey_port" > "$FW_CONF"
    render_firewall
    install -m 0644 "$FILES/cairnport-vanguards@.service" /etc/systemd/system/
    install -m 0644 "$FILES/cairnport-seed.service" /etc/systemd/system/
    [ $with_price = 1 ] && install -m 0644 "$FILES/cairnport-price.service" /etc/systemd/system/
    systemctl daemon-reload

    say "Starting Cairnport's own Tor for the seed node (tor@cpseed)"
    make_tor_instance cpseed 9161 torrc.cpseed 9160 9161
    usermod -a -G _tor-cpseed cairnport-seed
    wait_for_onion /var/lib/tor-instances/cpseed/seed/hostname

    if [ $with_price = 1 ]; then
        say "Starting Cairnport's own Tor for the price node (tor@cpprice)"
        make_tor_instance cpprice 9172 torrc.cpprice 9170 9171 9172
        wait_for_onion /var/lib/tor-instances/cpprice/price/hostname
    fi

    write_onions
    say "Done. Send these onion addresses to be pinned into the app (they are public, not secret):"
    cat "$ETC/onions.txt"
    say "Next: run 'sudo ./cairnport-server.sh backup-keys' and keep that file somewhere safe off this server."
}

write_onions() {
    {
        printf '# Cairnport onions on %s (%s)\n' "$(hostname)" "$(date -u +%FT%TZ)"
        printf 'seed  %s:2002\n' "$(cat /var/lib/tor-instances/cpseed/seed/hostname)"
        if [ -s /var/lib/tor-instances/cpprice/price/hostname ]; then
            printf 'price http://%s/\n' "$(cat /var/lib/tor-instances/cpprice/price/hostname)"
        fi
    } > "$ETC/onions.txt"
    chmod 0644 "$ETC/onions.txt"
}

as_build() { # run a command as cairnport-build: its traffic goes through Tor (firewall), and it cannot use
              # systemd-resolved, avahi or dbus to look names up in the clear
    systemd-run --quiet --wait --pipe --collect --uid=cairnport-build --gid=cairnport-build \
        -p WorkingDirectory=/var/lib/cairnport-build \
        -p 'InaccessiblePaths=-/run/systemd/resolve -/run/avahi-daemon -/run/dbus' \
        -p ProtectHome=yes -p PrivateTmp=yes -p NoNewPrivileges=yes -p RestrictNetworkInterfaces=lo \
        --setenv=HOME=/var/lib/cairnport-build \
        --setenv=GRADLE_USER_HOME=/var/lib/cairnport-build/gradle \
        --setenv=JAVA_TOOL_OPTIONS=-Djava.net.preferIPv4Stack=true \
        -- "$@"
}

cmd_price() {
    id cairnport-price >/dev/null 2>&1 || die "run 'prepare --price' first"
    id cairnport-build >/dev/null 2>&1 || die "run 'prepare --price' again (this kit builds as cairnport-build)"
    systemctl is-active --quiet tor@cpprice || die "tor@cpprice is not running; run 'prepare --price' first"
    nft list table ip cairnport_nat 2>/dev/null | grep -q "redirect to :9170" || die "the Cairnport firewall is not loaded; run 'prepare --price'"
    systemctl stop cairnport-price.service 2>/dev/null || true
    # the price node runs with RestrictNetworkInterfaces=lo (it may only send and receive on loopback, so it
    # stays off the internet even if the firewall tables are flushed while it runs); check that Tor still works
    # under that lock before relying on it
    say "Checking that the price node's user reaches the internet only as a Tor exit"
    local ip
    ip="$(systemd-run --quiet --wait --pipe --collect --uid=cairnport-price -p RestrictNetworkInterfaces=lo \
          -p 'InaccessiblePaths=-/run/systemd/resolve -/run/avahi-daemon -/run/dbus' \
          curl -s -m 60 https://check.torproject.org/api/ip || true)"
    grep -q '"IsTor":true' <<<"$ip" || die "the price node's user did not come out of a Tor exit under its lock (got: ${ip:-nothing}); nothing was changed"
    # the build may reach local ports 32768-60999 (its own Gradle daemon), but never one another program
    # listens on: those go into the firewall's build_deny set now (and stay there)
    local ports
    ports="$(ss -Hltn | awk '{n=split($4,a,":"); print a[n]}' | sort -un | paste -sd, -)"
    if [ -n "$ports" ]; then nft add element inet cairnport build_deny "{ $ports }"; fi
    say "Building the price node from pinned source (downloads go through Tor; this can take 15-30 minutes)"
    apt-get install -y -q openjdk-21-jdk-headless
    install -d -o root -g root -m 0755 "$OPT/pricenode"
    local src="$OPT/pricenode/src"
    if [ -d "$src" ]; then
        chown -R cairnport-build:cairnport-build "$src"   # a rebuild (it is root-owned between builds)
    else
        install -d -o cairnport-build -g cairnport-build -m 0755 "$src"
    fi
    [ -d "$src/.git" ] || as_build git clone --no-checkout "$PRICENODE_REPO" "$src"
    as_build git -C "$src" fetch --quiet origin "$PRICENODE_COMMIT"
    as_build git -C "$src" -c advice.detachedHead=false checkout --quiet --force "$PRICENODE_COMMIT"
    as_build git -C "$src" submodule update --init --recursive
    [ "$(as_build git -C "$src" rev-parse HEAD)" = "$PRICENODE_COMMIT" ] || die "price node source is not at the pinned commit"
    [ "$(as_build git -C "$src/haveno" rev-parse HEAD)" = "$PRICENODE_SUB_HAVENO" ] || die "price node 'haveno' submodule is not at the pinned commit"
    [ "$(as_build git -C "$src/haveno-gradle" rev-parse HEAD)" = "$PRICENODE_SUB_GRADLE" ] || die "price node 'haveno-gradle' submodule is not at the pinned commit"
    # built by cairnport-build (not the user the price node runs as), so the running price node cannot change
    # what the next build uses; Java uses IPv4 because the firewall drops IPv6 for this user
    as_build sh -c "cd '$src' && ./gradlew --no-daemon build -x test < /dev/null"
    [ -x "$src/haveno-pricenode" ] || die "the build did not produce $src/haveno-pricenode"
    chown -R root:root "$src"   # the running service cannot change its own code

    cat > "$ETC/price.env" <<'EOF'
# Cairnport price node settings (read by cairnport-price.service)
SERVER_ADDRESS=127.0.0.1
JAVA_OPTS=-Xmx768m -XX:+ExitOnOutOfMemoryError -XX:-UseBASE64Intrinsics -XX:+DisableAttachMechanism -Djava.net.preferIPv4Stack=true
EOF
    systemctl daemon-reload
    systemctl enable cairnport-price.service
    systemctl restart cairnport-price.service
    say "Price node started. First prices appear after about a minute; check with: sudo ./cairnport-server.sh status"
}

cmd_seed() {
    local jar="" sums="" mkey="" allow_unsigned=0 vey_port heap="2g"
    vey_port="$(sed -n 's/^VEY_RPC_PORT=\([0-9]*\)$/\1/p' "$FW_CONF" 2>/dev/null || true)"
    [ -n "$vey_port" ] || die "run 'prepare' first"
    while [ $# -gt 0 ]; do
        case "$1" in
            --jar) jar="$2"; shift ;;
            --sums) sums="$2"; shift ;;
            --minisign-key) mkey="$2"; shift ;;
            --allow-unsigned-release) allow_unsigned=1 ;;
            --heap) heap="$2"; shift ;;
            *) die "unknown option for seed: $1" ;;
        esac
        shift
    done
    [ -f "$jar" ] || die "give the release seednode.jar with --jar"
    [ -f "$sums" ] || die "give the release SHA256SUMS.txt with --sums"
    [ -s /var/lib/tor-instances/cpseed/seed/hostname ] || die "run 'prepare' first"
    local vey_rpc="http://127.0.0.1:$vey_port"   # the port the firewall lets the seed reach (prepare --vey-rpc-port)

    if [ -n "$mkey" ]; then
        command -v minisign >/dev/null || apt-get install -y -q minisign
        [ -f "$sums.minisig" ] || die "no $sums.minisig next to the sums file"
        minisign -V -P "$mkey" -m "$sums" || die "the release signature does not verify"
    elif [ $allow_unsigned = 1 ]; then
        say "WARNING: --allow-unsigned-release: the release signature was NOT checked, only the hash in $sums."
    else
        die "give the release signing key with --minisign-key (the hash alone proves nothing if the sums file is swapped)"
    fi
    local want got
    want="$(awk '$2=="seednode.jar"||$2=="*seednode.jar"{print $1}' "$sums")"
    [ -n "$want" ] || die "seednode.jar is not listed in $sums"
    got="$(sha256sum "$jar" | awk '{print $1}')"
    [ "$want" = "$got" ] || die "seednode.jar hash $got does not match the release ($want)"

    say "Checking the VEY node at $vey_rpc"
    local info
    info="$(curl -s --max-time 10 "$vey_rpc/get_info" || true)"
    grep -q '"mainnet": *true' <<<"$info" || die "no VEY mainnet node answered at $vey_rpc/get_info (set its restricted RPC port with 'prepare --vey-rpc-port N')"

    local dir="$OPT/seednode/$got"
    install -d -m 0755 "$OPT/seednode" "$dir"
    install -m 0644 "$jar" "$dir/seednode.jar"
    ln -sfn "$dir" "$OPT/seednode/current"
    cat > "$ETC/seed.env" <<EOF
# Cairnport seed node settings (read by cairnport-seed.service)
SEED_ONION=$(cat /var/lib/tor-instances/cpseed/seed/hostname)
VEY_RPC=$vey_rpc
SEED_MAX_HEAP=$heap
EOF
    install -d -o cairnport-seed -g cairnport-seed -m 0700 /var/lib/cairnport-seed/data
    systemctl daemon-reload
    systemctl enable cairnport-seed.service
    systemctl restart cairnport-seed.service
    say "Seed node started from release $got. Check with: sudo ./cairnport-server.sh status"
}

price_summary() { # price_summary LABEL JSON: how many prices, and whether USD and BTC (what Cairnport uses) are there
    local n have=""
    n="$( { grep -o '"counterCurrencyCode"' <<<"$2" || true; } | wc -l)"
    for c in USD BTC; do
        grep -qE "\"(base|counter)CurrencyCode\" *: *\"$c\"" <<<"$2" && have="$have $c"
    done
    echo "Price node ($1): $n prices served${have:+, including$have}"
}

cmd_status() {
    local s
    for s in cairnport-firewall tor@cpseed cairnport-vanguards@cpseed cairnport-seed tor@cpprice cairnport-vanguards@cpprice cairnport-price; do
        if systemctl list-unit-files "${s%@*}@.service" "$s.service" >/dev/null 2>&1 && systemctl cat "$s" >/dev/null 2>&1; then
            printf '  %-32s %s\n' "$s" "$(systemctl is-active "$s" 2>/dev/null || true)"
        fi
    done
    [ -f "$ETC/onions.txt" ] && { echo; cat "$ETC/onions.txt"; }
    echo
    echo "Leak counters (connections Cairnport programs tried outside Tor; should stay at 0 packets):"
    nft list counter inet cairnport seed_leak 2>/dev/null | grep packets || echo "  firewall not loaded"
    nft list counter inet cairnport price_leak 2>/dev/null | grep packets || true
    if systemctl is-active --quiet cairnport-price 2>/dev/null; then
        echo
        local body onion
        body="$(curl -s --max-time 10 http://127.0.0.1:8078/getAllMarketPrices || true)"
        price_summary "local" "$body"
        onion="$(cat /var/lib/tor-instances/cpprice/price/hostname 2>/dev/null || true)"
        if [ -n "$onion" ] && systemctl is-active --quiet tor@cpseed; then
            body="$(curl -s --max-time 120 --socks5-hostname 127.0.0.1:9160 "http://$onion/getAllMarketPrices" || true)"
            price_summary "over its onion" "$body"
        fi
    fi
    if systemctl is-active --quiet cairnport-seed 2>/dev/null; then
        echo
        echo "Seed node, last log lines:"
        journalctl -u cairnport-seed -n 5 --no-pager -o cat || true
    fi
}

cmd_backup_keys() {
    local out
    local dirs=()
    [ -d /var/lib/tor-instances/cpseed/seed ] && dirs+=(var/lib/tor-instances/cpseed/seed)
    [ -d /var/lib/tor-instances/cpprice/price ] && dirs+=(var/lib/tor-instances/cpprice/price)
    [ ${#dirs[@]} -gt 0 ] || die "no Cairnport onion keys on this server yet"
    local owner="${SUDO_USER:-root}" home
    home="$(getent passwd "$owner" | cut -d: -f6)"
    out="$home/cairnport-onion-keys-$(hostname)-$(date -u +%Y%m%d).tar"
    (umask 077; tar -C / -cf "$out" "${dirs[@]}")
    chown "$owner": "$out"
    chmod 0600 "$out"
    say "Onion keys written to $out (readable only by $owner)"
    echo "From your PC, copy it to an offline place (USB stick, password manager):"
    echo "    scp $owner@<this server>:$(basename "$out") ."
    echo "then delete it here:  shred -u $out"
    echo "Never copy these keys to another server: whoever holds them can pretend to be this node."
}

cmd_remove() {
    local s
    for s in cairnport-seed cairnport-price cairnport-vanguards@cpseed cairnport-vanguards@cpprice tor@cpseed tor@cpprice cairnport-firewall; do
        systemctl disable --now "$s" 2>/dev/null || true
    done
    nft delete table inet cairnport 2>/dev/null || true
    nft delete table ip cairnport_nat 2>/dev/null || true
    rm -f /etc/systemd/system/cairnport-*.service
    systemctl daemon-reload
    say "Cairnport services stopped and removed. Kept: /var/lib/tor-instances/cp* (onion keys), /etc/cairnport,"
    echo "/opt/cairnport, /var/lib/cairnport-* and the cairnport-* users. Delete those by hand only if you are sure:"
    echo "a deleted onion key means a new address that every app release has to learn."
}

main() {
    need_root
    local cmd="${1:-}"; shift || true
    case "$cmd" in
        prepare) cmd_prepare "$@" ;;
        price) cmd_price "$@" ;;
        seed) cmd_seed "$@" ;;
        status) cmd_status "$@" ;;
        backup-keys) cmd_backup_keys "$@" ;;
        remove) cmd_remove "$@" ;;
        *) sed -n '2,17p' "$0"; exit 1 ;;
    esac
}

main "$@"
