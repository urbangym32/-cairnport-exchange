#!/usr/bin/env bash
# Cairnport rollback witness for VEY mainnet (1.0.4): an onion service every Cairnport app and arbitrator joins by
# itself (tools/witness/witness.py --open-enrolment). Run on a server that is not the arbitrators' box.
#
#   sudo bash deploy/witness/cairnport-witness.sh install       set up (again); prints the witness onion address
#   sudo bash deploy/witness/cairnport-witness.sh status        services, enrolled nodes, records, onion answer
#   sudo bash deploy/witness/cairnport-witness.sh backup-keys   the onion key and the records in one file to take off the server
#   sudo bash deploy/witness/cairnport-witness.sh remove        stop and disable (keeps keys and records)
#
# Uses only its own pieces: user cpwitness, Tor instance tor@cpwitness, service cairnport-witness, data in
# /var/lib/cairnport-witness. VEY's Tor (tor@default), other Tor instances and other services are not touched.
# The witness listens on 127.0.0.1 only, makes no outgoing connection (systemd IPAddressDeny), and is reached
# only through its onion. If its onion key is lost, the address built into the app is dead: back it up.
set -Eeuo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
UNIT_FILE=/etc/systemd/system/cairnport-witness.service
# The local port: the one the installed service uses, else 46190 (outside every VEY port range: the public VEY testnet node holds 48190 on .82). Install moves to the next free port (46191-46199)
# if another program already holds it, and leaves that program alone.
PORT=""
[ -f "$UNIT_FILE" ] && PORT="$(sed -n 's/.* --port \([0-9][0-9]*\) .*/\1/p' "$UNIT_FILE" | head -1)" || true
PORT="${PORT:-46190}"
DATA=/var/lib/cairnport-witness
OPT=/opt/cairnport-witness
HS=/var/lib/tor-instances/cpwitness/witness

say() { printf '\n[witness] %s\n' "$*"; }
die() { printf '\n[witness] ERROR: %s\n' "$*" >&2; exit 1; }
# any command that fails unexpectedly says where, instead of a silent exit
trap 'rc=$?; printf "\n[witness] ERROR: step failed (line %s, exit %s): %s\n" "$LINENO" "$rc" "$BASH_COMMAND" >&2' ERR
listening() { [ -n "$(ss -ltnH "sport = :$1" 2>/dev/null || true)" ]; }
[ "$(id -u)" = 0 ] || die "run this with sudo"

cmd_install() {
    command -v python3 >/dev/null || die "python3 is missing"
    if ! command -v tor-instance-create >/dev/null; then
        say "Installing Tor from Ubuntu (no upgrade of anything else)"
        DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1 apt-get install -y --no-upgrade tor >/dev/null
    fi
    # a leftover witness of our own (from an earlier try) is stopped, never anything else
    systemctl stop cairnport-witness 2>/dev/null || true
    pkill -f "^/usr/bin/python3 -I $OPT/witness.py " 2>/dev/null || true
    sleep 1
    local p free=""
    for p in "$PORT" $(seq 46190 46199); do
        listening "$p" || { free=$p; break; }
    done
    [ -n "$free" ] || die "ports 46190-46199 are all in use by other programs; nothing was changed"
    if [ "$free" != "$PORT" ]; then
        local holder
        holder="$(ss -ltnpH "sport = :$PORT" 2>/dev/null | grep -o 'users:(("[^"]*"' | head -1 | cut -d'"' -f2 || true)"
        say "Port $PORT is used by another program (${holder:-unknown}); it is left alone and the witness uses $free"
    fi
    PORT=$free
    id cpwitness >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin cpwitness
    install -d -m 0700 -o cpwitness -g cpwitness "$DATA" "$DATA/records"
    install -d -m 0755 "$OPT"
    install -m 0644 "$REPO/tools/witness/witness.py" "$OPT/witness.py"
    cat > "$UNIT_FILE" <<UNIT
[Unit]
Description=Cairnport rollback witness (VEY mainnet)
After=network.target

[Service]
User=cpwitness
Group=cpwitness
ExecStart=/usr/bin/python3 -I $OPT/witness.py --dir $DATA/records --bind 127.0.0.1 --port $PORT --open-enrolment $DATA/enrolled.jsonl --proxy-protocol --max-connections 256 --max-per-client 4
Restart=always
RestartSec=5
UMask=0077
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ReadWritePaths=$DATA
IPAddressDeny=any
IPAddressAllow=localhost
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
MemoryMax=512M
TasksMax=1024

[Install]
WantedBy=multi-user.target
UNIT
    [ -d /etc/tor/instances/cpwitness ] || tor-instance-create cpwitness
    cat > /etc/tor/instances/cpwitness/torrc.new <<TORRC
## Cairnport witness onion (deploy/witness/cairnport-witness.sh). Onion service only: no SOCKS port.
SocksPort 0
ClientUseIPv6 0
HiddenServiceDir $HS
HiddenServicePort 80 127.0.0.1:$PORT
# the witness limits connections per Tor circuit (it reads the circuit from this PROXY line)
HiddenServiceExportCircuitID haproxy
HiddenServicePoWDefensesEnabled 1
HiddenServicePoWQueueRate 25
HiddenServicePoWQueueBurst 100
HiddenServiceEnableIntroDoSDefense 1
HiddenServiceMaxStreams 8
HiddenServiceMaxStreamsCloseCircuit 1
AvoidDiskWrites 1
HiddenServiceStatistics 0
TORRC
    systemctl daemon-reload
    systemctl enable --now cairnport-witness >/dev/null 2>&1
    systemctl restart cairnport-witness
    if ! cmp -s /etc/tor/instances/cpwitness/torrc.new /etc/tor/instances/cpwitness/torrc; then
        mv /etc/tor/instances/cpwitness/torrc.new /etc/tor/instances/cpwitness/torrc
        systemctl enable tor@cpwitness >/dev/null 2>&1
        systemctl restart tor@cpwitness
    else
        rm -f /etc/tor/instances/cpwitness/torrc.new
        systemctl enable --now tor@cpwitness >/dev/null 2>&1
    fi
    for i in $(seq 60); do [ -s "$HS/hostname" ] && break; sleep 2; done
    [ -s "$HS/hostname" ] || die "Tor did not create the onion (journalctl -u tor@cpwitness)"
    for i in $(seq 20); do local_check && break; sleep 1; done
    local_check || die "the witness does not answer on 127.0.0.1:$PORT (journalctl -u cairnport-witness)"
    say "Witness running. Send this line to be built into the app:"
    echo "WITNESS: http://$(cat "$HS/hostname")/"
    say "Next: sudo bash $0 backup-keys, and keep that file off this server."
}

local_check() { # an unknown enrolment path answers 404 from the witness itself (sent with a PROXY line, as Tor does)
    python3 -I - "$PORT" 2>/dev/null <<'PY'
import socket, sys
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])), 5)
s.sendall(b"PROXY TCP6 fc00:dead:beef:4dad::0:1 ::1 1 80\r\nPOST /v2/none HTTP/1.1\r\nHost: x\r\nContent-Length: 0\r\n\r\n")
s.settimeout(5)
sys.exit(0 if b" 404 " in s.recv(40)[:20] else 1)
PY
}

cmd_status() {
    for s in tor@cpwitness cairnport-witness; do printf '%-20s %s\n' "$s" "$(systemctl is-active "$s" || true)"; done
    [ -s "$HS/hostname" ] && echo "WITNESS: http://$(cat "$HS/hostname")/"
    echo "enrolled nodes: $(grep -c . "$DATA/enrolled.jsonl" 2>/dev/null || echo 0)"
    echo "records: $(find "$DATA/records" -name '*.json' 2>/dev/null | wc -l)"
    echo "disk free: $(df -h --output=avail "$DATA" | tail -1 | tr -d ' ')"
    local_check && echo "local answer: ok" || echo "local answer: FAILED"
    if [ -s "$HS/hostname" ] && listening 9050; then
        echo "over its onion: $(curl -s -o /dev/null -w '%{http_code}' -m 90 --socks5-hostname 127.0.0.1:9050 -X POST "http://$(cat "$HS/hostname")/v2/none" || true) (404 = ok; a new onion can take a few minutes)"
    fi
}

cmd_backup_keys() {
    # Only the onion key and the enrolment list. NOT the trade records: putting old records back would roll the witness
    # back, which is the very thing it exists to catch (review M1). Lost records make the affected trades ask for recovery.
    local out
    out="/root/cairnport-witness-key-$(date +%Y%m%d-%H%M%S).tar"
    [ -d "$HS" ] || die "no witness onion key here yet; run install first"
    local parts=("${HS#/}")
    [ -f "$DATA/enrolled.jsonl" ] && parts+=("${DATA#/}/enrolled.jsonl")   # absent until the first app joins
    (umask 077; tar -C / -cf "$out" "${parts[@]}")
    say "Backup written: $out (onion key + enrolment list, no trade records). Copy it off this server, then delete it here."
}

cmd_remove() {
    systemctl disable --now cairnport-witness tor@cpwitness 2>/dev/null || true
    say "Stopped. Keys in $HS and records in $DATA are kept."
}

case "${1:-}" in
    install) cmd_install ;;
    status) cmd_status ;;
    backup-keys) cmd_backup_keys ;;
    remove) cmd_remove ;;
    *) sed -n 2,14p "$0"; exit 1 ;;
esac
