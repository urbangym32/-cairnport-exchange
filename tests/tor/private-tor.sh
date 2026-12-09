#!/usr/bin/env bash
# A private Tor network on this machine for Cairnport's Tor tests: 3 directory authorities (also exits),
# 3 relays and one client (SOCKS 19050, control 19051, cookie auth). Nothing contacts the real Tor network.
# All tor processes run as the debian-tor user, so tests/tor/leak-firewall.sh can tell Tor's own traffic
# from the app's. Exits may connect to this machine's addresses (the "remote" test servers bind to
# 198.51.100.10, a TEST-NET-2 address added to lo).
# Usage: private-tor.sh start|stop|status   (TORNET=/home/claude/tornet by default)
set -euo pipefail
T=${TORNET:-/home/claude/tornet}
TOR=${TOR_BIN:-/usr/sbin/tor}
RUN="runuser -u debian-tor --"
case ${1:-start} in
stop) pkill -u debian-tor -x tor || true; exit 0 ;;
status) for d in "$T"/*/; do n=$(basename "$d"); printf '%s ' "$n"; tail -1 "$d/notice.log" 2>/dev/null | cut -c1-140; done; exit 0 ;;
start) ;;
*) echo "usage: $0 start|stop|status" >&2; exit 2 ;;
esac
pkill -u debian-tor -x tor || true
rm -rf "$T"; mkdir -p "$T"
AUTHS="a1 a2 a3"; RELAYS="r1 r2 r3"
port=5000
declare -A ORP DIRP
for n in $AUTHS $RELAYS; do port=$((port+1)); ORP[$n]=$port; DIRP[$n]=$((port+2000)); mkdir -p "$T/$n"; done
mkdir -p "$T/client"
chown -R debian-tor:debian-tor "$T"; chmod 700 "$T"/*

# authority keys and fingerprints
dirauth=""
for n in $AUTHS; do
  d=$T/$n
  mkdir -p "$d/keys"
  (cd "$d/keys" && echo cairnport-test | tor-gencert --create-identity-key -m 12 -a 127.0.0.1:${DIRP[$n]} \
      -i authority_identity_key -s authority_signing_key -c authority_certificate --passphrase-fd 0 >/dev/null 2>&1)
  v3=$(grep fingerprint "$d/keys/authority_certificate" | awk '{print $2}')
  chown -R debian-tor:debian-tor "$d"
  fp=$($RUN $TOR --list-fingerprint --DataDirectory "$d" --ORPort ${ORP[$n]} --Nickname $n --Address 127.0.0.1 2>/dev/null | tail -1 | awk '{print $2 $3 $4 $5 $6 $7 $8 $9 $10 $11}')
  dirauth+="DirAuthority $n orport=${ORP[$n]} no-v2 v3ident=$v3 127.0.0.1:${DIRP[$n]} $fp"$'\n'
done

common() { # $1 = node name
cat <<CONF
TestingTorNetwork 1
DataDirectory $T/$1
RunAsDaemon 1
PidFile $T/$1/pid
Nickname $1
ShutdownWaitLength 0
Log notice file $T/$1/notice.log
SafeLogging 0
DisableDebuggerAttachment 0
ProtocolWarnings 1
${dirauth}
TestingDirAuthVoteExit *
TestingDirAuthVoteHSDir *
TestingDirAuthVoteGuard *
TestingMinExitFlagThreshold 0
TestingV3AuthInitialVotingInterval 20
TestingV3AuthInitialVoteDelay 4
TestingV3AuthInitialDistDelay 4
V3AuthVotingInterval 20
V3AuthVoteDelay 4
V3AuthDistDelay 4
PathsNeededToBuildCircuits 0.25
ClientUseIPv6 0
CONF
}
relay() { # $1 node
cat <<CONF
Address 127.0.0.1
ORPort 127.0.0.1:${ORP[$1]}
DirPort 127.0.0.1:${DIRP[$1]}
SocksPort 0
AssumeReachable 1
ExitRelay 1
ExitPolicy accept *:*
ExitPolicyRejectPrivate 0
ExitPolicyRejectLocalInterfaces 0
ContactInfo cairnport-test
CONF
}
for n in $AUTHS; do
  { common $n; relay $n; echo "AuthoritativeDirectory 1"; echo "V3AuthoritativeDirectory 1"; } > "$T/$n/torrc"
done
for n in $RELAYS; do { common $n; relay $n; } > "$T/$n/torrc"; done
{ common client; cat <<CONF
SocksPort 127.0.0.1:19050 IsolateSOCKSAuth
ControlPort 127.0.0.1:19051
CookieAuthentication 1
CookieAuthFileGroupReadable 1
DataDirectoryGroupReadable 1
CONF
} > "$T/client/torrc"
chown -R debian-tor:debian-tor "$T"
for n in $AUTHS $RELAYS client; do $RUN $TOR -f "$T/$n/torrc" --quiet; done
echo "waiting for the client to bootstrap (consensus takes ~1-2 min)..."
for i in $(seq 1 90); do
  if grep -q "Bootstrapped 100%" "$T/client/notice.log" 2>/dev/null; then echo "private Tor network up: SOCKS 127.0.0.1:19050, control 127.0.0.1:19051, cookie $T/client/control_auth_cookie"; exit 0; fi
  sleep 5
done
echo "client did not bootstrap; see $T/*/notice.log" >&2; exit 1
