#!/usr/bin/env bash
# Leak catcher for Cairnport's Tor tests. Every TCP/UDP packet that a process other than Tor (user
# debian-tor) sends to anything but 127.0.0.0/8 is logged and counted in chain CAIRNPORT_LEAK. The test
# "remote" servers sit on 198.51.100.10, so an app that skips Tor shows up here; Tor's exits reach them
# as debian-tor and pass. Docker's own bridge traffic (172.16/12) is excluded.
# The apps under test run as user cptest; for that user every packet to anything but 127.0.0.0/8 counts
# (CAIRNPORT-APP-LEAK), whatever its destination or port.
# Usage: leak-firewall.sh on [reject]|count|zero|off
set -euo pipefail
C=CAIRNPORT_LEAK
TORUID=$(id -u debian-tor)
case ${1:-count} in
on)
  iptables -N $C 2>/dev/null || iptables -F $C
  iptables -D OUTPUT -j $C 2>/dev/null || true
  iptables -I OUTPUT 1 -j $C
  iptables -A $C -m owner --uid-owner "$TORUID" -j RETURN
  iptables -A $C -d 127.0.0.0/8 -j RETURN
  # the app under test runs as user cptest: ANY packet it sends off this machine is a leak (Tor sends for it)
  if id -u cptest >/dev/null 2>&1; then
    iptables -A $C -m owner --uid-owner "$(id -u cptest)" -j LOG --log-prefix "CAIRNPORT-APP-LEAK " --log-uid
    if [ "${2:-}" = reject ]; then iptables -A $C -m owner --uid-owner "$(id -u cptest)" -j REJECT; fi
  fi
  iptables -A $C -d 172.16.0.0/12 -j RETURN
  # replies of the local test servers (their source is 198.51.100.10); a new outgoing connection is still caught by its SYN
  iptables -A $C -m conntrack --ctstate ESTABLISHED,RELATED -s 198.51.100.10 -j RETURN
  iptables -A $C -p udp --dport 53 -j LOG --log-prefix "CAIRNPORT-LEAK-DNS " --log-uid
  iptables -A $C -p tcp --dport 53 -j LOG --log-prefix "CAIRNPORT-LEAK-DNS " --log-uid
  iptables -A $C -d 198.51.100.0/24 -j LOG --log-prefix "CAIRNPORT-LEAK " --log-uid
  if [ "${2:-}" = reject ]; then iptables -A $C -d 198.51.100.0/24 -j REJECT; fi
  iptables -A $C -p udp --dport 53 -j RETURN
  echo "leak firewall on" ;;
count)
  iptables -L $C -v -n -x | awk '/LOG/ {print $1" packets "$0}' | sed 's/ \+/ /g' ;;
zero)
  iptables -Z $C ;;
off)
  iptables -D OUTPUT -j $C 2>/dev/null || true
  iptables -F $C 2>/dev/null || true
  iptables -X $C 2>/dev/null || true
  echo "leak firewall off" ;;
esac
