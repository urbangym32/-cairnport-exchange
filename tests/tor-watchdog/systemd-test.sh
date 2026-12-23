#!/usr/bin/env bash
# The installed watchdog under a real systemd, with a fake Tor (no Tor, no network). For a throwaway machine (CI):
# it installs units named tor@default and cairnport-arb1.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ "${CI:-}" = true ] || { echo "only for a throwaway CI machine"; exit 1; }
U=/etc/systemd/system; T=/run/fake-tor; W=cairnport-tor-watchdog
fail() { echo "FAIL: $*"; systemctl status --no-pager tor@default cairnport-arb1 || true; journalctl -u $W --no-pager | tail -40; exit 1; }
pid() { systemctl show -p MainPID --value "$1"; }

install -D -m 0644 tests/tor-watchdog/fake_tor.py /usr/local/lib/fake-tor/fake_tor.py
mkdir -p $T /run/tor; head -c 32 /dev/urandom > /run/tor/control.authcookie
cat > $U/tor@.service <<EOT
[Service]
ExecStart=/usr/bin/python3 -I /usr/local/lib/fake-tor/fake_tor.py 9050 9051 $T/stuck
EOT
cat > $U/cairnport-arb1.service <<'EOT'
[Service]
ExecStart=/bin/sh -c 'exec sleep infinity' -- --torControlPort=9051
EOT
systemctl daemon-reload
systemctl start tor@default; sleep 12; systemctl start cairnport-arb1

deploy/tor-watchdog/cairnport-tor-watchdog.sh install | tee /tmp/install.txt
grep -q 'tor@default: WORKS' /tmp/install.txt || fail "check does not see the fake Tor"
systemctl is-active -q $W.timer || fail "timer not active"
systemctl list-timers --no-pager $W.timer
systemctl stop $W.timer      # rounds by hand from here, with short waits and a local stand-in for "online"
sed -i 's/^GRACE = .*/GRACE = 0/; s/^STALE_MARGIN = .*/STALE_MARGIN = 0/; s/^WAIT_HEALTHY, WAIT_STEP = .*/WAIT_HEALTHY, WAIT_STEP = 20, 1/' \
    /usr/local/lib/cairnport/$W.py
sed -i '/^def log/i AUTHORITIES = [("127.0.0.1", 9051)]\n' /usr/local/lib/cairnport/$W.py
round() { systemctl reset-failed $W.service 2>/dev/null || true; systemctl start $W.service || fail "round failed"; }  # reset: rounds this close hit the start limit

tor1=$(pid tor@default); arb1=$(pid cairnport-arb1)
round
[ "$(pid tor@default)" = "$tor1" ] || fail "restarted a working Tor"
echo "$tor1" > $T/stuck
round; round
[ "$(pid tor@default)" = "$tor1" ] || fail "restarted too early"
round; sleep 2
[ "$(pid tor@default)" != "$tor1" ] || fail "did not restart the stuck Tor"
[ "$(pid cairnport-arb1)" != "$arb1" ] || fail "did not restart the service that used it"
ls /var/lib/$W/report-default-* >/dev/null || fail "no report"
echo "OK: stuck Tor and its service were restarted"

arb2=$(pid cairnport-arb1); systemctl restart tor@default; sleep 1; round; sleep 2
[ "$(pid cairnport-arb1)" != "$arb2" ] || fail "service kept its dead onion after Tor was restarted by someone else"
echo "OK: service restarted after someone else restarted Tor"

tor3=$(pid tor@default); echo all > $T/stuck; round; round; round; round
[ "$(pid tor@default)" = "$tor3" ] || fail "restarted again within the first hour"
echo "OK: no second restart within the back-off"

# a spoiled circuit history is cleared while Tor is stopped, by the timer's own service (its sandbox must allow it)
mkdir -p /var/lib/tor
printf 'Guard in=default\nTotalBuildTimes 1000\nCircuitBuildAbandonedCount 1000\n' > /var/lib/tor/state
echo '{"default": {"fails": 2, "last_fail": '"$(date +%s)"', "last_ok": 1}}' > /var/lib/$W/state.json
tor4=$(pid tor@default); echo all > $T/stuck; systemctl reset-failed $W.service 2>/dev/null || true
systemctl start --no-block $W.service; for _ in $(seq 40); do [ "$(pid tor@default)" = "$tor4" ] || [ "$(pid tor@default)" = 0 ] || break; sleep 1; done
rm $T/stuck; sleep 5
[ "$(cat /var/lib/tor/state)" = "Guard in=default" ] || fail "spoiled circuit history not cleared"
echo "OK: spoiled circuit history cleared, guards kept"

# a price node: Requires= stops it with its Tor, and a Tor that comes back does not start it
mkdir -p /etc/tor/instances/cpprice /run/fake-price $U/tor@cpprice.service.d
sed 's|^HiddenServiceDir.*|HiddenServiceDir /run/fake-price|' deploy/servers/files/torrc.cpprice > /etc/tor/instances/cpprice/torrc
echo p.onion > /run/fake-price/hostname
printf '[Service]\nExecStart=\nExecStart=/usr/bin/python3 -I /usr/local/lib/fake-tor/fake_tor.py 9170 9172 /nowhere 9171\n' > $U/tor@cpprice.service.d/t.conf
printf '[Unit]\nRequires=tor@cpprice.service\n[Service]\nExecStart=/bin/sleep infinity\n[Install]\nWantedBy=multi-user.target\n' > $U/cairnport-price.service
systemctl daemon-reload; systemctl enable --now cairnport-price; sleep 1
systemctl stop tor@cpprice; systemctl start tor@cpprice; sleep 1
! systemctl is-active -q cairnport-price || fail "systemd behaves differently: the price node came back by itself"
round; sleep 1
systemctl is-active -q cairnport-price || fail "did not start the price node that was stopped with its Tor"
systemctl stop cairnport-price; round; sleep 1
! systemctl is-active -q cairnport-price || fail "started a price node that a person had stopped"
echo "OK: price node stopped with its Tor was started; one stopped by a person was not"
deploy/tor-watchdog/cairnport-tor-watchdog.sh status
deploy/tor-watchdog/cairnport-tor-watchdog.sh remove
[ ! -e $U/$W.timer ] || fail "remove left the timer"
echo "ALL OK"
