#!/usr/bin/env bash
# Cairnport Tor watchdog. Run as root on the arbitrator, seed and price servers (the same file for all; it finds
# out by itself which Tor to watch):
#
#   sudo ./cairnport-tor-watchdog.sh install   install or update it, start its timer, show what works now
#   sudo ./cairnport-tor-watchdog.sh status    what works now, the last messages, saved reports
#   sudo ./cairnport-tor-watchdog.sh load      count for a minute which onion uses which circuits (changes nothing)
#   sudo ./cairnport-tor-watchdog.sh repair    restart now each Cairnport Tor that does not work (up to 10 minutes each)
#   sudo ./cairnport-tor-watchdog.sh remove    stop and remove it (reports are kept)
set -euo pipefail
umask 022
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB=/usr/local/lib/cairnport
PY=$LIB/cairnport-tor-watchdog.py
UNITS=/etc/systemd/system

say() { printf '\n[cairnport] %s\n' "$*"; }
die() { printf '\n[cairnport] ERROR: %s\n' "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "run this as root (sudo)"

case "${1:-}" in
    install)
        command -v python3 >/dev/null || die "python3 is missing (apt-get install python3)"
        # an earlier, simpler price-node watchdog, if someone set it up: two would restart the same Tor
        if [ -e $UNITS/cairnport-price-watchdog.timer ]; then
            systemctl disable --now cairnport-price-watchdog.timer
            say "Turned off the older cairnport-price-watchdog; this one replaces it"
        fi
        install -d -m 0755 $LIB
        install -m 0644 "$HERE/cairnport-tor-watchdog.py" $PY
        install -m 0644 "$HERE/cairnport-tor-watchdog.service" "$HERE/cairnport-tor-watchdog.timer" $UNITS/
        systemctl daemon-reload
        systemctl enable -q cairnport-tor-watchdog.timer
        systemctl restart cairnport-tor-watchdog.timer
        say "Watchdog installed. What works now (up to 5 minutes):"
        python3 -I $PY check
        printf 'Timer: %s\n' "$(systemctl is-active cairnport-tor-watchdog.timer)" ;;
    status)
        [ -e $PY ] || die "not installed; run: $0 install"
        printf 'Timer: %s\n' "$(systemctl is-active cairnport-tor-watchdog.timer || true)"
        python3 -I $PY check
        echo "Last messages:"
        journalctl -u cairnport-tor-watchdog -n 15 --no-pager -o short-iso || true
        ls -1 /var/lib/cairnport-tor-watchdog/report-* 2>/dev/null || echo "No reports: it has not restarted Tor." ;;
    repair)
        [ -e /usr/local/lib/cairnport/cairnport-tor-watchdog.py ] || install -d -m 0700 /var/lib/cairnport-tor-watchdog
        on=0; systemctl is-active -q cairnport-tor-watchdog.timer && on=1
        [ $on = 0 ] || { systemctl stop cairnport-tor-watchdog.timer; trap 'systemctl start cairnport-tor-watchdog.timer' EXIT; }
        python3 -I "$HERE/cairnport-tor-watchdog.py" repair
        ;;
    load) python3 -I "$HERE/cairnport-tor-watchdog.py" load ;;
    remove)
        systemctl disable --now cairnport-tor-watchdog.timer 2>/dev/null || true
        rm -f $UNITS/cairnport-tor-watchdog.service $UNITS/cairnport-tor-watchdog.timer $PY
        systemctl daemon-reload
        say "Watchdog removed. Reports stay in /var/lib/cairnport-tor-watchdog" ;;
    *) die "usage: $0 install | status | repair | load | remove" ;;
esac
