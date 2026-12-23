#!/usr/bin/env bash
# Decisions of cairnport-tor-update.sh with stand-ins for apt, dpkg, systemctl, gpg and the watchdog: nothing is
# downloaded or installed. Its folders are temporary ones, in a private mount namespace (needs root).
set -euo pipefail
cd "$(dirname "$0")/../.."
[ "${1:-}" = inside ] || exec unshare -m "$PWD/tests/tor-watchdog/test_update.sh" inside
T="$(mktemp -d)"; S=$PWD/deploy/tor-watchdog/cairnport-tor-update.sh
mkdir -p /etc/tor
for d in /etc/apt /etc/tor /var/lib/cairnport-tor-update /usr/share/keyrings /usr/local/lib; do mkdir -p $d; mount -t tmpfs none $d; done
echo "SocksPort 9050" > /etc/tor/torrc
mkdir -p /etc/apt/{sources.list.d,preferences.d,apt.conf.d} /usr/local/lib/cairnport "$T/bin"
stub() { printf '#!/bin/bash\nT=%s\n%s\n' "$T" "$2" > "$T/bin/$1"; chmod +x "$T/bin/$1"; }
stub dpkg-query '[ "${@: -1}" = tor ] && cat $T/version'
stub dpkg 'case "$1" in --print-architecture) echo amd64;; --compare-versions) exec /usr/bin/dpkg "$@";; *) echo "dpkg $*" >> $T/calls; echo 0.4.9.11-0ubuntu0 > $T/version;; esac'
stub apt-get 'echo "apt-get $*" >> $T/calls
case " $* " in *" download "*) touch tor_old.deb;; *" -s "*) cat $T/plan;; *--download-only*) ;; *" install "*) echo 0.4.9.18-1 > $T/version;; esac'
stub apt-cache 'echo "  Candidate: $(cat $T/candidate)"'
stub curl 'touch "$3"'
stub gpg 'case "$1" in --show-keys) echo "fpr:::::::::$(cat $T/fpr):";; *) touch "$5";; esac'
stub systemctl 'echo "systemctl $*" >> $T/calls; [ "$1" != list-units ] || echo "tor@default.service loaded active"'
export PATH=$T/bin:$PATH CAIRNPORT_TEST_WAIT=0
cat > /usr/local/lib/cairnport/cairnport-tor-watchdog.py <<EOT
import subprocess, sys
if sys.argv[1] == "restart-tor":
    sys.exit(subprocess.call(["systemctl", "restart", "tor@" + sys.argv[2]]))
new = open("$T/version").read().startswith("0.4.9.18")
print("tor@default: " + ("NOT WORKING" if new and open("$T/broken").read().strip() == "1" else "WORKS"))
EOT
reset() { echo 0.4.9.11-0ubuntu0 > "$T/version"; echo 0.4.9.18-1 > "$T/candidate"; echo A3C4F0F979CAA22CDBA8F512EE8CBC9E886DDD89 > "$T/fpr"
          echo "Inst tor [old] (new)" > "$T/plan"; echo 0 > "$T/broken"; : > "$T/calls"; }
fail() { echo "FAIL: $*"; cat "$T/calls" "$T/out"; exit 1; }
called() { grep -q -- "$1" "$T/calls"; }
run() { bash "$S" "$@" > "$T/out" 2>&1; }
no_repo() { [ ! -e /etc/apt/sources.list.d/cairnport-tor.sources ] && [ ! -e /etc/apt/preferences.d/cairnport-tor ] && [ ! -e /etc/apt/apt.conf.d/52cairnport-tor ]; }
untouched() { [ "$(cat "$T/version")" = 0.4.9.11-0ubuntu0 ] && no_repo && ! called "restart tor@"; }

reset; run update || fail "good update"
{ grep -q 0.4.9.18 "$T/version" && called "restart tor@default" && called "start cairnport-tor-watchdog.service" && [ -e /etc/apt/apt.conf.d/52cairnport-tor ]; } || fail "good update"
[ "$(tail -n1 "$T/calls")" = "systemctl start cairnport-tor-watchdog.timer" ] || fail "timer not started again"
run rollback || fail rollback
{ grep -q 0.4.9.11 "$T/version" && no_repo; } || fail rollback
echo "OK update and rollback"
reset; echo 1 > "$T/broken"; ! run update || fail "broken Tor reported as fine"
{ grep -q 0.4.9.11 "$T/version" && no_repo && called "start cairnport-tor-watchdog.service"; } || fail "no automatic way back"
echo "OK a Tor that does not work is undone"
reset; echo "Inst libc6 [a] (b)" >> "$T/plan"; ! run update || fail "other packages"; untouched || fail "other packages"
reset; echo 0000 > "$T/fpr"; ! run update || fail "wrong key"; untouched || fail "wrong key"
reset; echo 0.4.9.11-1 > "$T/candidate"; ! run update || fail "old candidate"; untouched || fail "old candidate"
echo "OK nothing changes on a wrong key, an old version or other packages"
reset; echo 0.4.9.18-1 > "$T/version"; run update || fail current; ! called "apt-get" || fail current
echo "ALL OK"
