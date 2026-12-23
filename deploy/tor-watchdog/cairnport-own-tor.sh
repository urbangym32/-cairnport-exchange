#!/usr/bin/env bash
# Arbitrator server: gives the exchange services (arbitrators, admin nodes, market data) a Tor of their own, apart from
# the one the Bitcoin and Monero nodes use. Their onion addresses stay the same. Needs the watchdog. Run as root:
#
#   sudo ./cairnport-own-tor.sh move   start tor@cparb, wait until it works, only then move the services to it
#   sudo ./cairnport-own-tor.sh back   move the services back to the system Tor and stop tor@cparb
set -euo pipefail
umask 022
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WD=cairnport-tor-watchdog
PY=/usr/local/lib/cairnport/$WD.py
UNITS=${CAIRNPORT_TEST_UNITS:-/etc/systemd/system}
MARK=/etc/cairnport/own-tor
WAIT=${CAIRNPORT_TEST_WAIT:-900}

say() { printf '\n[cairnport] %s\n' "$*"; }
die() { printf '\n[cairnport] ERROR: %s\n' "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "run this as root (sudo)"
grep -q cparb $PY 2>/dev/null || die "install this version of the watchdog first: ./cairnport-tor-watchdog.sh install"

works() { # works INSTANCE
    python3 -I - $PY "$1" <<'PY'
import importlib.util, sys
s = importlib.util.spec_from_file_location("wd", sys.argv[1]); wd = importlib.util.module_from_spec(s); s.loader.exec_module(wd)
sys.exit(0 if wd.tor_works(sys.argv[2]) else 1)
PY
}

wait_works() {
    local end=$((SECONDS + WAIT))
    say "Waiting for tor@$1 to reach onions (up to $((WAIT / 60)) minutes)"
    until works "$1"; do
        [ $SECONDS -lt $end ] || return 1
        sleep 15
    done
    echo "tor@$1 works"
}

using() { grep -lE -- "--torControlPort=$1( |\$)" "$UNITS"/cairnport-*.service 2>/dev/null || true; } # units on that control port

switch() { # switch FROM-PORT FROM-COOKIE FROM-GROUP FROM-TOR TO-PORT TO-COOKIE TO-GROUP TO-TOR
    local f u
    for f in $(using "$1"); do
        sed -i -e "s|--torControlPort=$1|--torControlPort=$5|" -e "s|$2|$6|" -e "/^SupplementaryGroups=/s|$3|$7|" \
            -e "/^After=/s| tor@$4.service||" -e "/^After=/s|\$| tor@$8.service|" "$f"
    done
    systemctl daemon-reload
    for f in $(using "$5"); do
        u="$(basename "$f")"
        echo "restarting $u"
        systemctl try-restart --no-block "$u"
        sleep "${CAIRNPORT_TEST_PAUSE:-20}"   # not all Java starts at once
    done
}
SYSTEM=(9051 /run/tor/control.authcookie debian-tor default)
OWN=(9191 /run/tor-instances/cparb/control.authcookie _tor-cparb cparb)

cmd_move() {
    [ -n "$(using 9051)" ] || die "no Cairnport service uses the system Tor here (already moved?)"
    local p
    if ! systemctl is-active -q tor@cparb; then
        for p in 9190 9191; do [ -z "$(ss -Hltn "sport = :$p")" ] || die "port $p is already used"; done
    fi
    say "Starting tor@cparb"
    [ -d /etc/tor/instances/cparb ] || tor-instance-create cparb
    install -m 0644 "$HERE/torrc.cparb" /etc/tor/instances/cparb/torrc
    systemctl enable -q tor@cparb
    systemctl restart tor@cparb
    if ! wait_works cparb; then
        systemctl disable -q --now tor@cparb
        die "tor@cparb does not reach onions either, so nothing was moved. The problem is not the shared Tor."
    fi
    say "Moving the services to it"
    install -d -m 0755 /etc/cairnport; touch $MARK
    switch "${SYSTEM[@]}" "${OWN[@]}"
    say "Moved. They need about 5 to 10 minutes to be reachable; then run: sudo ./cairnport-tor-watchdog.sh status"
}

cmd_back() {
    [ -n "$(using 9191)" ] || die "no Cairnport service uses tor@cparb"
    wait_works default || say "WARNING: the system Tor does not work now; going back anyway"
    rm -f $MARK
    switch "${OWN[@]}" "${SYSTEM[@]}"
    systemctl disable -q --now tor@cparb
    say "The services use the system Tor again"
}

pause_watchdog() { # it would restart the same services at the same time
    systemctl stop $WD.timer
    trap 'systemctl start $WD.timer' EXIT
}

case "${1:-}" in
    move) pause_watchdog; cmd_move ;;
    back) pause_watchdog; cmd_back ;;
    *) die "usage: $0 move | back" ;;
esac
