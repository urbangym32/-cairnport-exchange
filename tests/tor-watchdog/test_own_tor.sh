#!/usr/bin/env bash
# cairnport-own-tor.sh with stand-ins for systemctl, tor-instance-create and the watchdog's onion test, on a unit file
# written by the arbitrator kit itself. In a private mount namespace (needs root); nothing is installed.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ "${1:-}" = inside ] || exec unshare -m "$PWD/tests/tor-watchdog/test_own_tor.sh" inside
T="$(mktemp -d)"; mkdir -p /etc/tor /etc/cairnport "$T/bin" "$T/units"
for d in /etc/tor /etc/cairnport /usr/local/lib; do mount -t tmpfs none $d; done
mkdir -p /etc/tor/instances /usr/local/lib/cairnport
stub() { printf '#!/bin/bash\nT=%s\n%s\n' "$T" "$2" > "$T/bin/$1"; chmod +x "$T/bin/$1"; }
stub systemctl 'echo "$*" >> $T/calls; [ "$1" != is-active ]'
stub tor-instance-create 'mkdir -p /etc/tor/instances/$1'
stub ss ':'
export PATH=$T/bin:$PATH CAIRNPORT_TEST_WAIT=0 CAIRNPORT_TEST_PAUSE=0 CAIRNPORT_TEST_UNITS=$T/units
echo "# cparb
def tor_works(n): return open('$T/works').read().strip() == '1'" > /usr/local/lib/cairnport/cairnport-tor-watchdog.py
write() { # the kit's own write_unit, into the test folder
    (OPT=/opt/cairnport CPCTL=x; eval "$(sed -n '/^write_unit()/,/^}/p' deploy/arbitrators/cairnport-box.sh | sed "s|/etc/systemd/system|$T/units|")"
     write_unit "$1" "$1" "/home/$1/app dir" 9991 9981 2g --no-create); }
fail() { echo "FAIL: $*"; cat "$T/calls" "$T/out"; exit 1; }
S=deploy/tor-watchdog/cairnport-own-tor.sh; U=$T/units/cairnport-arb1.service
write arb1; write market; echo "ExecStart=nginx" > "$T/units/cairnport-web.service"; cp -r "$T/units" "$T/before"

echo 0 > "$T/works"; : > "$T/calls"; ! bash $S move > "$T/out" 2>&1 || fail "moved to a Tor that does not work"
diff -r "$T/before" "$T/units" || fail "units changed although the new Tor does not work"
! grep -q try-restart "$T/calls" || fail "services restarted although nothing moved"
[ "$(tail -1 "$T/calls")" = "start cairnport-tor-watchdog.timer" ] || fail "watchdog left off"
echo "OK nothing moves when the new Tor does not work"

echo 1 > "$T/works"; bash $S move > "$T/out" 2>&1 || fail move
[ "$(grep -c try-restart "$T/calls")" = 2 ] || fail "restarts"
cp -r "$T/units" "$T/moved"; write arb1; write market
for u in arb1 market; do diff <(tr ' ' '\n' < "$T/moved/cairnport-$u.service" | sort) <(tr ' ' '\n' < "$T/units/cairnport-$u.service" | sort) || fail "the kit would write a different unit after the move"; done
echo "OK moved, and the kit now writes the same units"
bash $S back > "$T/out" 2>&1 || fail back
for u in arb1 market; do diff <(tr ' ' '\n' < "$T/before/cairnport-$u.service" | sort) <(tr ' ' '\n' < "$T/units/cairnport-$u.service" | sort) || fail "not back to the first state"; done
echo "ALL OK"
