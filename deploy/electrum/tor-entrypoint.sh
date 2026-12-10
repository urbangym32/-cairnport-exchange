#!/bin/sh
# Runs Tor and the full vanguards add-on together (second sweep N-8): this onion is long-lived and
# high-value, which is what guard-discovery attacks need, and Tor's built-in vanguards-lite is not
# enough for it. If either process stops, the container stops and Docker restarts both.
set -eu
tor -f /etc/tor/torrc &
tor_pid=$!
# wait for Tor's control cookie before vanguards connects
i=0
while [ ! -s /var/lib/tor/control_auth_cookie ]; do
  i=$((i + 1))
  if [ "$i" -gt 120 ] || ! kill -0 "$tor_pid" 2>/dev/null; then echo "Tor did not start" >&2; exit 1; fi
  sleep 1
done
vanguards --control_ip 127.0.0.1 --control_port 9051 --state /var/lib/tor/vanguards.state &
vanguards_pid=$!
while kill -0 "$tor_pid" 2>/dev/null && kill -0 "$vanguards_pid" 2>/dev/null; do sleep 5; done
echo "Tor or vanguards stopped; stopping the container" >&2
kill "$tor_pid" "$vanguards_pid" 2>/dev/null || true
exit 1
