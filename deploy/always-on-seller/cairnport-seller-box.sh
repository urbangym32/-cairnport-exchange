#!/bin/bash
# Cairnport always-on seller: one dedicated Ubuntu 24.04/26.04 server that keeps VEY offers up and finishes the sales
# while the seller's own computer is off. Run as root:
#   ./cairnport-seller-box.sh nodes         first step: updates, firewall, key-only login, the VEY and Bitcoin nodes; no wallet, no app
#   ./cairnport-seller-box.sh setup         install everything, start it, link the Bitcoin payout wallet (safe to run again)
#   ./cairnport-seller-box.sh repair        new settings and scripts on a server already set up, then a restart of its services
#   ./cairnport-seller-box.sh status        what runs, how far the nodes are, balance, offers, open sales
#   ./cairnport-seller-box.sh sell SIZE OPEN TOTAL   keep OPEN offers of SIZE VEY each up until TOTAL VEY is sold or on offer
#   ./cairnport-seller-box.sh stop          take the offers down and place no more (open sales still finish)
#   ./cairnport-seller-box.sh withdraw ADDRESS       send every free VEY on this server to ADDRESS
#   ./cairnport-seller-box.sh release SALE      release one sale by hand (status says when one needs it); checks both Bitcoin nodes first
#   ./cairnport-seller-box.sh backup        write /root/cairnport-seller-backup.tar (keys inside: copy it off, then delete)
#   ./cairnport-seller-box.sh lock-login    key-only SSH login; refuses unless this very login used a key
set -Eeuo pipefail
trap 'echo "== FAILED at line $LINENO (exit $?): $BASH_COMMAND" >&2' ERR
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
TAG=${CAIRNPORT_TAG:-haveno-v1.0.5-mainnet}
REL=https://github.com/urbangym32/-cairnport-exchange/releases/download/$TAG
MINISIGN_KEY=RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by
BTC_VERSION=31.3
BTC_SHA256=864a06a5106e437a1b87b3c048cd7f14ee6140555262aae9d0e9e3b7bea87568   # deploy/electrum/verify-bitcoin-release.sh 31.3: 9 builder keys agree
CHAIN=${SELLER_BTC_CHAIN:-main}        # regtest only in this kit's own test
MIN_DISK_GB=${SELLER_MIN_DISK_GB:-100}
OPT=/opt/cairnport
LIB=/usr/local/lib/cairnport
ETC=/etc/cairnport
NODE=$ETC/nodes/seller
DATA=/var/lib/cpseller/app
PY="python3 -I $LIB/cpseller.py"

say() { printf '\n[seller] %s\n' "$*"; }
die() { printf '\n== FAILED: %s\n' "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "run as root"

write_file() { # write_file PATH MODE [OWNER:GROUP]: from stdin, replaced in one step
    local t; t="$(mktemp "$1.XXXXXX")"; cat > "$t"; chmod "$2" "$t"; [ -z "${3:-}" ] || chown "$3" "$t"; mv -f "$t" "$1"
}

preflight() {
    . /etc/os-release
    [ "$ID" = ubuntu ] && { [ "$VERSION_ID" = 24.04 ] || [ "$VERSION_ID" = 26.04 ]; } || die "this needs Ubuntu 24.04 or 26.04 (here: $PRETTY_NAME)"
    [ "$(uname -m)" = x86_64 ] || die "this needs an x86_64 server"
    # the seller's keys must not share a machine with an arbitrator, a pool or any other VEY node
    local u; for u in cairnport-arb1 cairnport-arb2 cairnport-arb3 cairnport-seed cairnport-price veylorah-node veylorah-pool; do
        ! systemctl cat "$u" >/dev/null 2>&1 || die "this server already runs $u; the seller needs a server of its own"
    done
    [ -e $ETC/seller-installed ] && return
    local free; free=$(df -BG --output=avail /var | tail -1 | tr -dc 0-9)
    [ "$free" -ge "$MIN_DISK_GB" ] || die "only $free GB free, $MIN_DISK_GB GB needed"
    [ "$(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo)" -ge 7000 ] || die "8 GB of memory needed"
}

packages() {
    say "Installing Ubuntu packages (a few minutes)"
    export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1 NEEDRESTART_MODE=l
    local o=(-o DPkg::Lock::Timeout=600 -y -q)
    apt-get "${o[@]}" update >/dev/null
    apt-get "${o[@]}" install tor minisign openjdk-21-jre-headless python3-grpcio python3-grpc-tools curl openssl ufw unattended-upgrades rsync >/dev/null
    if [ -z "$(swapon --noheadings)" ] && [ ! -e /swapfile ]; then
        fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap -q /swapfile && swapon /swapfile && echo '/swapfile none swap sw 0 0' >> /etc/fstab || say "no swap file on this server, going on without"
    fi
    timedatectl set-ntp true 2>/dev/null || true
}

updates() {
    say "Installing Ubuntu's own updates (a few minutes), and switching on automatic security updates"
    export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1 NEEDRESTART_MODE=l
    local log=/var/log/cairnport-seller-updates.log
    if ! apt-get -o DPkg::Lock::Timeout=600 -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold -y -q upgrade </dev/null >$log 2>&1; then
        # one package that cannot update must not stop the seller; the automatic updates try it again every day
        dpkg --configure -a --force-confold </dev/null >>$log 2>&1 || true
        say "Some updates did not install, going on without them (details: $log)"; grep -A4 -m3 'error processing' $log || true
    fi
    printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' | write_file /etc/apt/apt.conf.d/20auto-upgrades 644
}

firewall() {
    # every port this server's SSH answers on stays open, so the firewall cannot lock anyone out
    local port; for port in 22 $(sshd -T 2>/dev/null | awk '/^port /{print $2}'); do ufw allow "$port/tcp" >/dev/null; done
    ufw default deny incoming >/dev/null; ufw default allow outgoing >/dev/null
    ufw --force enable >/dev/null
}

tor_setup() {
    if ! grep -q '^# Cairnport seller' /etc/tor/torrc; then
        printf '\n# Cairnport seller\nControlPort 127.0.0.1:9051\nCookieAuthentication 1\nCookieAuthFileGroupReadable 1\nSocksPort 127.0.0.1:9050\n' >> /etc/tor/torrc
        systemctl restart tor@default
    fi
    systemctl enable -q tor
}

users() {
    getent group cairnport-rpc >/dev/null || groupadd --system cairnport-rpc
    id cpnodes >/dev/null 2>&1 || useradd --system --home-dir /var/lib/cpnodes --shell /usr/sbin/nologin cpnodes
    id cpseller >/dev/null 2>&1 || useradd --system --home-dir /var/lib/cpseller --shell /usr/sbin/nologin cpseller
    usermod -aG cairnport-rpc,debian-tor cpseller
    install -d -m 700 -o cpnodes -g cpnodes /var/lib/cpnodes /var/lib/cpnodes/vey /var/lib/cpnodes/btc1 /var/lib/cpnodes/btc2
    install -d -m 700 -o cpseller -g cpseller /var/lib/cpseller "$DATA"
    install -d -m 755 $ETC $ETC/nodes "$OPT" "$LIB"
    install -d -m 750 -o root -g cpseller $NODE
}

vey_node() {
    say "VEY node v0.20.0.0"
    python3 -I - "$HERE/../vey-node/vey-node-upgrade.py" <<'P'
import importlib.util, sys
s = importlib.util.spec_from_file_location("v", sys.argv[1]); v = importlib.util.module_from_spec(s); s.loader.exec_module(v)
try: v.install()
except v.Stop as e: sys.exit(str(e))
P
    write_file /etc/systemd/system/cp-vey.service 644 <<'U'
[Unit]
Description=VEY mainnet node (loopback RPC only)
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
User=cpnodes
Group=cpnodes
ExecStart=/opt/veylorah-v0.20.0.0/bin/veylorahd --non-interactive --data-dir /var/lib/cpnodes/vey --log-file /var/lib/cpnodes/vey/node.log --max-log-files 3 --no-zmq \
  --rpc-bind-ip 127.0.0.1 --rpc-bind-port 58081 --rpc-restricted-bind-ip 127.0.0.1 --rpc-restricted-bind-port 58089 \
  --rpc-max-connections-per-private-ip=200 --rpc-max-connections=400
# the Bitcoin sync must not starve this node: it goes first for processor and disk, and last when memory runs out
CPUWeight=500
IOWeight=500
OOMScoreAdjust=-400
Restart=always
RestartSec=15
TimeoutStopSec=180
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=/var/lib/cpnodes
UMask=0077

[Install]
WantedBy=multi-user.target
U
}

bitcoin_nodes() {
    say "Two Bitcoin nodes (automatic releases need two that agree)"
    if [ ! -x /opt/bitcoin-$BTC_VERSION/bin/bitcoind ]; then
        local t f; t="$(mktemp -d)"; f=bitcoin-$BTC_VERSION-x86_64-linux-gnu.tar.gz
        curl -fsSL --retry 4 -o "$t/$f" "https://bitcoincore.org/bin/bitcoin-core-$BTC_VERSION/$f"
        echo "$BTC_SHA256  $t/$f" | sha256sum -c --quiet || die "the Bitcoin download does not match its pinned checksum"
        tar -xzf "$t/$f" -C "$t"; rm -rf /opt/bitcoin-$BTC_VERSION; chown -R root:root "$t/bitcoin-$BTC_VERSION"; chmod -R u=rwX,go=rX "$t/bitcoin-$BTC_VERSION"
        mv "$t/bitcoin-$BTC_VERSION" /opt/; rm -rf "$t"
    fi
    if [ ! -s $ETC/btc-rpc-password ]; then
        openssl rand -hex 32 | tr -d '\n' | write_file $ETC/btc-rpc-password 640 root:cairnport-rpc
    fi
    # rpcauth keeps only a salted hash of the password in the nodes' own config
    local auth; auth="$(python3 -I -c 'import hmac,secrets,sys; s=secrets.token_hex(16); print("cairnport:%s$%s"%(s,hmac.new(s.encode(),open(sys.argv[1]).read().encode(),"sha256").hexdigest()))' $ETC/btc-rpc-password)"
    local section=main; [ "$CHAIN" = main ] || section=$CHAIN
    printf 'chain=%s\nserver=1\nlisten=0\nprune=10000\ndbcache=450\nmaxmempool=100\nrpcauth=%s\nmaxuploadtarget=500\n[%s]\nrpcbind=127.0.0.1\nrpcallowip=127.0.0.1\nrpcport=8332\n' "$CHAIN" "$auth" "$section" | write_file /var/lib/cpnodes/btc1/bitcoin.conf 600 cpnodes:cpnodes
    # the second node talks to the network only over Tor, so the two never share their view of it
    printf 'chain=%s\nserver=1\nlisten=0\nprune=10000\ndbcache=300\nmaxmempool=50\nrpcauth=%s\nproxy=127.0.0.1:9050\nonlynet=onion\n[%s]\nrpcbind=127.0.0.1\nrpcallowip=127.0.0.1\nrpcport=8342\n' "$CHAIN" "$auth" "$section" | write_file /var/lib/cpnodes/btc2/bitcoin.conf 600 cpnodes:cpnodes
    local n
    for n in 1 2; do
        [ -e /var/lib/cpnodes/btc$n.env ] || echo 'EXTRA=' > /var/lib/cpnodes/btc$n.env
        write_file /etc/systemd/system/cp-btc$n.service 644 <<U
[Unit]
Description=Bitcoin node $n (pruned, no private keys)
After=network-online.target tor@default.service
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
User=cpnodes
Group=cpnodes
EnvironmentFile=/var/lib/cpnodes/btc$n.env
ExecStart=/opt/bitcoin-$BTC_VERSION/bin/bitcoind -datadir=/var/lib/cpnodes/btc$n -printtoconsole=0 \$EXTRA
Nice=10
CPUWeight=20
IOWeight=20
OOMScoreAdjust=500
Restart=always
RestartSec=20
TimeoutStopSec=600
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=/var/lib/cpnodes
UMask=0077

[Install]
WantedBy=multi-user.target
U
    done
    # First sync: node 1 alone with a bigger cache, small enough for the VEY node and the app beside it. When it is done its chain is copied to node 2 (no second 800 GB download).
    if [ ! -e /var/lib/cpnodes/.btc-ready ]; then
        [ -e /var/lib/cpnodes/btc1/.synced ] || echo "EXTRA=-dbcache=$(awk '/MemTotal/{m=int($2/1024*0.2); print (m>6000)?6000:m}' /proc/meminfo)" > /var/lib/cpnodes/btc1.env
    fi
}

kit_files() {
    install -m 644 "$HERE/cpseller.py" "$LIB/cpseller.py"; install -m 755 "$HERE/seller-watch.sh" "$LIB/seller-watch.sh"
    install -d -m 755 $OPT/seller-kit/always-on-seller $OPT/seller-kit/vey-node
    [ "$HERE" = "$OPT/seller-kit/always-on-seller" ] || { cp "$HERE"/*.sh "$HERE"/*.py $OPT/seller-kit/always-on-seller/; cp "$HERE/../vey-node/vey-node-upgrade.py" $OPT/seller-kit/vey-node/; }
    ln -sfn $OPT/seller-kit/always-on-seller/cairnport-seller-box.sh /usr/local/sbin/cairnport-seller
    write_file /etc/systemd/system/cairnport-seller-watch.service 644 <<U
[Unit]
Description=Cairnport seller: second Bitcoin node and own-onion check

[Service]
Type=oneshot
ExecStart=$LIB/seller-watch.sh
TimeoutStartSec=3h
U
    write_file /etc/systemd/system/cairnport-seller-watch.timer 644 <<'U'
[Unit]
Description=Cairnport seller check every 5 minutes

[Timer]
OnBootSec=5min
OnUnitInactiveSec=5min

[Install]
WantedBy=timers.target
U
}

daemon() {
    say "Cairnport $TAG"
    local t h; t="$(mktemp -d)"
    if [ -n "${SELLER_TEST_JAR:-}" ]; then cp "$SELLER_TEST_JAR" "$t/daemon.jar"; say "TEST BUILD of the daemon, not a signed release"
    else
        for h in daemon.jar SHA256SUMS.txt SHA256SUMS.txt.minisig; do curl -fsSL --retry 4 -o "$t/$h" "$REL/$h" || die "release $TAG is not published yet, or the download failed; run this again later"; done
        minisign -Vq -P "$MINISIGN_KEY" -m "$t/SHA256SUMS.txt" || die "the release signature does not verify"
        (cd "$t" && grep -E ' \*?daemon\.jar$' SHA256SUMS.txt | sed 's/\*//' | sha256sum -c --quiet -) || die "daemon.jar does not match the signed release"
    fi
    h="$(sha256sum "$t/daemon.jar" | cut -c1-16)"
    install -d -m 755 "$OPT/daemon/$h"; install -m 644 "$t/daemon.jar" "$OPT/daemon/$h/daemon.jar"; ln -sfn "$OPT/daemon/$h" "$OPT/daemon/current"
    rm -rf "$t"
    local f; for f in api-password account-password; do
        [ -s $NODE/$f ] || openssl rand -hex 24 | tr -d '\n' | write_file $NODE/$f 640 root:cpseller
    done
    echo 9980 > $NODE/port; echo "$DATA" > $NODE/datadir
    [ -e "$DATA/haveno.properties" ] || install -m 600 -o cpseller -g cpseller /dev/null "$DATA/haveno.properties"
    sed -i '/^apiPassword=/d' "$DATA/haveno.properties"; echo "apiPassword=$(cat $NODE/api-password)" >> "$DATA/haveno.properties"
    write_file /etc/systemd/system/cairnport-seller.service 644 <<U
[Unit]
Description=Cairnport seller (VEY mainnet)
After=network-online.target tor@default.service cp-vey.service cp-btc1.service
Wants=network-online.target cp-vey.service
# the app publishes its onion once, at its start: when Tor restarts, it must restart too
Requires=tor@default.service
PartOf=tor@default.service
StartLimitIntervalSec=0

[Service]
User=cpseller
Group=cpseller
SupplementaryGroups=debian-tor cairnport-rpc
WorkingDirectory=/var/lib/cpseller
StandardInput=null
ExecStart=/usr/lib/jvm/java-21-openjdk-amd64/bin/java -Xmx1800m -XX:-UseBASE64Intrinsics -XX:+DisableAttachMechanism -XX:+ExitOnOutOfMemoryError \\
  -Dcairnport.btcRpc=http://127.0.0.1:8332,http://127.0.0.1:8342 -Dcairnport.btcRpcUser=cairnport -Dcairnport.btcRpcPasswordFile=$ETC/btc-rpc-password \\
  -cp $OPT/daemon/current/daemon.jar haveno.daemon.app.HavenoDaemonMain \\
  --baseCurrencyNetwork=VEY_MAINNET --appDataDir=$DATA --nodePort=9990 --apiPort=9980 \\
  --torControlPort=9051 --torControlCookieFile=/run/tor/control.authcookie --torControlUseSafeCookieAuth \\
  --xmrNode=http://127.0.0.1:58081
ExecStartPost=+$PY open
CPUWeight=300
IOWeight=300
OOMScoreAdjust=-300
Restart=always
RestartSec=30
TimeoutStartSec=8000
TimeoutStopSec=180
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=/var/lib/cpseller
UMask=0077

[Install]
WantedBy=multi-user.target
U
    write_file /etc/systemd/system/cairnport-seller-offers.service 644 <<U
[Unit]
Description=Cairnport seller: keeps the offers up
After=cairnport-seller.service
StartLimitIntervalSec=0

[Service]
User=cpseller
Group=cpseller
SupplementaryGroups=cairnport-rpc
ExecStart=/usr/bin/python3 -I $LIB/cpseller.py offers-loop
Restart=always
RestartSec=60
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
U
    [ -e $ETC/seller.json ] || echo '{"enabled": false, "size": 0, "open": 0, "total": 0}' | write_file $ETC/seller.json 644
}

start_nodes() {
    systemctl daemon-reload
    systemctl enable -q cp-vey cp-btc1 cairnport-seller-watch.timer
    systemctl restart cp-vey cp-btc1
    if [ -e /var/lib/cpnodes/.btc-ready ]; then systemctl enable -q cp-btc2; systemctl restart cp-btc2; fi
    systemctl start cairnport-seller-watch.timer
}

start_all() {
    start_nodes
    say "Waiting for the VEY node to catch up (this can take an hour on a new server)"
    $PY wait-vey
    # only now: the 5-minute check starts an enabled app, and a wallet made while the node is still behind scans for hours
    systemctl enable -q cairnport-seller cairnport-seller-offers
    say "Starting Cairnport (the first start creates its wallet, up to 10 minutes)"
    systemctl restart cairnport-seller || { journalctl -u cairnport-seller -n 20 --no-pager | cut -c1-240; die "Cairnport did not start"; }
    systemctl restart cairnport-seller-offers
}

cmd_nodes() {
    preflight; packages; updates; firewall; users; tor_setup; vey_node; bitcoin_nodes; kit_files
    touch $ETC/seller-installed
    say "Starting the VEY node and the first Bitcoin node"
    start_nodes
    sleep 20
    local u; for u in tor@default cp-vey cp-btc1; do systemctl is-active -q $u || { journalctl -u $u -n 20 --no-pager | cut -c1-240; die "$u did not start"; }; done
    say "Login"
    (cmd_lock_login) || echo "Password login stays on for now; everything else is fine."
    cmd_status
    echo "== SERVER READY. The nodes download by themselves from here; your PC can be off."
    if [ -e /run/reboot-required ] && [ ! -e $ETC/no-reboot ]; then
        echo "== The server restarts once now, to use its updates. The nodes start again by themselves."
        systemd-run -q --on-active=5 systemctl reboot
    fi
}

cmd_setup() {
    preflight; packages; firewall; users; tor_setup; vey_node; bitcoin_nodes; kit_files; daemon
    touch $ETC/seller-installed
    start_all
    $PY link-wallet
    cmd_backup
    cmd_status
    echo "== SETUP DONE. Bitcoin is still doing its first sync; nothing is on sale yet."
}

cmd_repair() { # new settings and scripts for a server that is already set up; wallet, chains and links stay as they are
    [ -e $ETC/seller-installed ] || die "this server is not set up yet"
    vey_node; bitcoin_nodes; kit_files
    say "Restarting the Bitcoin node (it first writes what it has in memory, up to 10 minutes) and the VEY node"
    start_nodes
    if [ -e $OPT/daemon/current/daemon.jar ]; then
        timeout 1800 $PY wait-vey || { journalctl -u cp-vey -n 10 --no-pager | cut -c1-240; tail -n 20 /var/lib/cpnodes/vey/node.log | cut -c1-240; cmd_status; die "the VEY node is not in sync after 30 minutes"; }
        systemctl restart cairnport-seller || { journalctl -u cairnport-seller -n 20 --no-pager | cut -c1-240; die "Cairnport did not start"; }
        systemctl restart cairnport-seller-offers
    fi
    cmd_status
    free -m
    echo "== REPAIR DONE"
}

cmd_backup() {
    # keys and app data only; onion key included, so the backup must never run while this server does
    umask 077
    $PY seed > /var/lib/cpseller/.seed.tmp; mv /var/lib/cpseller/.seed.tmp /var/lib/cpseller/VEY-wallet-words.txt
    tar -C / --warning=no-file-changed --exclude='*.log' --exclude='*.log.*' -cf /root/cairnport-seller-backup.tar var/lib/cpseller etc/cairnport || [ $? = 1 ]
    # for the login that asked, so the PC can fetch it without root
    local to=/root/cairnport-seller-backup.tar home
    if [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != root ]; then
        home="$(getent passwd "$SUDO_USER" | cut -d: -f6)"
        install -m 600 -o "$SUDO_USER" /root/cairnport-seller-backup.tar "$home/cairnport-seller-backup.tar"; shred -u /root/cairnport-seller-backup.tar; to="$home/cairnport-seller-backup.tar"
    fi
    rm -f /var/lib/cpseller/VEY-wallet-words.txt
    say "Backup written to $to. It holds the wallet's words: never paste or send it."
}

cmd_start_selling() { # like sell, then waits for the first offer and makes a new backup: the first offer makes a key that open sales need
    $PY sell "$@"
    say "Waiting for the first offer (up to 15 minutes)"
    local n
    for n in $(seq 15); do   # not faster: the app answers only 3 questions about offers per minute, and the offers loop needs them
        sleep 60
        if [ -s "$DATA/cairnport/witness-key" ] && [[ "$($PY status)" == *"  offer "* ]]; then cmd_backup; cmd_status; echo "== SELLING. Your PC can be off."; return; fi
    done
    cmd_status; die "no offer is up yet; selling stays on and keeps trying. The last lines above say what it waits for"
}

cmd_status() {
    local s; for s in tor@default cp-vey cp-btc1 cp-btc2 cairnport-seller cairnport-seller-offers cairnport-seller-watch.timer; do
        printf '%-30s %s, at boot: %s\n' "$s" "$(systemctl is-active "$s" || true)" "$(systemctl is-enabled "$s" 2>/dev/null || true)"
    done
    df -h --output=avail,pcent /var | tail -1 | awk '{print "disk free: "$1" ("$2" used)"}'
    if [ -s $NODE/api-password ]; then $PY status; else $PY nodes; echo "Cairnport app: not installed yet (second step)"; fi
}

cmd_lock_login() {
    # sudo drops SSH_CONNECTION: find the login this command came from
    local pid c="${SSH_CONNECTION:-}" p=$$
    while [ -z "$c" ] && [ "$p" -gt 1 ]; do
        c="$(tr '\0' '\n' < /proc/$p/environ | sed -n 's/^SSH_CONNECTION=//p' | head -n1)"
        p="$(awk '/^PPid:/{print $2}' /proc/$p/status)"
    done
    pid="$(awk '{print $2}' <<<"$c")"
    [ -n "$pid" ] || die "run this from an SSH login"
    # read all output before looking (grep -q would close the pipe early, which pipefail counts as a failure)
    local out; out="$(journalctl -q --no-pager -t sshd -t sshd-session -t sshd-auth --since -1day | grep -E "Accepted publickey for [^ ]+ from .* port $pid " || true)"
    [ -n "$out" ] || die "this login did not use a key; password login is left on"
    printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\n' | write_file /etc/ssh/sshd_config.d/00-cairnport.conf 644
    if ! sshd -t; then rm -f /etc/ssh/sshd_config.d/00-cairnport.conf; die "ssh settings refused, nothing changed"; fi
    systemctl reload ssh 2>/dev/null || systemctl try-restart ssh || true   # on a socket-started ssh each login reads the new settings
    out="$(sshd -T -C user=root,host=x,addr=127.0.0.1)"
    [[ "$out" == *"passwordauthentication no"* ]] || die "password login is still on"
    echo "== Login now needs the key on your PC; password login is off"
}

case "${1:-}" in
    nodes) cmd_nodes ;;
    setup) cmd_setup ;;
    status) cmd_status ;;
    repair) cmd_repair ;;
    sell) shift; $PY sell "$@" ;;
    stop) $PY stop ;;
    withdraw) shift; $PY withdraw "$@" ;;
    release) shift; $PY release "$@" ;;
    backup) cmd_backup ;;
    start-selling) shift; cmd_start_selling "$@" ;;
    link-wallet) $PY link-wallet ;;
    lock-login) cmd_lock_login ;;
    *) die "usage: cairnport-seller nodes | setup | repair | status | sell SIZE OPEN TOTAL | start-selling SIZE OPEN TOTAL | stop | withdraw ADDRESS | release SALE | backup | link-wallet | lock-login" ;;
esac
