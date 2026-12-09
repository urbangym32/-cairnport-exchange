#!/usr/bin/env bash
# Cairnport exchange nodes (seed, arbitrator, alice, bob) in Tor mode on the private Tor network, run as user
# cptest so the leak firewall counts every packet they send off this machine. They use the external Tor
# (control port 19051, cookie auth) for their onion services and SOCKS, and the VEY node only through its
# onion address. Nothing listens on a non-loopback address.
# Usage: haveno-tor.sh start-seed | start <name> | stop <name> | stopall | seed-onion
set -u
W=${TORTEST:-/home/claude/torswap}/haveno
JARS=${HAVENO_JARS:-/home/claude/torswap/haveno/jars}
TORNET=${TORNET:-/home/claude/tornet}
read -r _SO _VO _EO VO < "${TORTEST:-/home/claude/torswap}/onions.txt"
WALLET_RPC=${VEY_WALLET_RPC:-/home/claude/vey/src/build/qa/bin/veylorah-wallet-rpc}
mkdir -p "$W"; chown cptest "$W"
spec() { case $1 in seed) echo "seed 2002";; arbitrator) echo "daemon 4444 9998 38190";; alice) echo "daemon 5555 9999 38191";; bob) echo "daemon 6666 10000 38192";; carol) echo "daemon 7777 10001 38193";; esac; }
seed_onion() { cat "$W/seed.onion" 2>/dev/null; }
start() {
  local name=$1; set -- $(spec "$name"); local kind=$1 port=$2 api=${3:-} wport=${4:-}
  local jar=$JARS/daemon-all.jar main=haveno.daemon.app.HavenoDaemonMain
  [[ $kind == seed ]] && { jar=$JARS/seednode-all.jar; main=haveno.seednode.SeedNodeMain; }
  local dir=$W/$name
  mkdir -p "$dir"
  # the VEY wallet-rpc, where Haveno looks for it (it is not bundled in this build)
  [[ $kind == daemon ]] && { cp --update=none "$WALLET_RPC" "$dir/monero-wallet-rpc"; chmod 755 "$dir/monero-wallet-rpc"; }
  local args=(--baseCurrencyNetwork=VEY_TESTNET --nodePort=$port --appName=cairnport-VEY_TESTNET_$name --appDataDir=$dir
              --torControlPort=19051 --torControlCookieFile=$TORNET/client/control_auth_cookie --torControlUseSafeCookieAuth
              --xmrNode=${XMR_NODE:-http://$VO:48089} --ignoreLocalXmrNode=true ${CAIRNPORT_NETWORK_ARG:-})
  [[ -n "$(seed_onion)" ]] && args+=(--seedNodes=$(seed_onion):2002)
  if [[ $kind == daemon ]]; then
    ( umask 077; printf 'apiPassword=%s\n' "${HAVENO_API_PASSWORD:-apitest}" > "$dir/haveno.properties" )
    args+=(--apiPort=$api --apiBindAddress=127.0.0.1 --passwordRequired=false --useNativeXmrWallet=false --walletRpcBindPort=$wport)
  fi
  chown -R cptest "$dir"
  echo "$(date -u +%FT%TZ) starting $name" >> "$W/stack.log"
  # no proxy settings from this container's environment: the app must find its own way (Tor)
  runuser -u cptest -- env -u JAVA_TOOL_OPTIONS -u HTTPS_PROXY -u HTTP_PROXY -u https_proxy -u http_proxy -u ALL_PROXY -u NO_PROXY -u no_proxy \
    HOME=/home/cptest java -Xmx1g -Dcairnport.testHarness=true ${CAIRNPORT_JAVA_OPTS:-} -cp "$jar" $main "${args[@]}" >> "$W/$name.out" 2>&1 &
  echo $! > "$W/$name.pid"
}
case "${1:-}" in
  start-seed) rm -f "$W/seed.onion"; start seed
    for i in $(seq 1 90); do
      h=$(grep -ohE "[a-z2-7]{56}\.onion:2002" "$W/seed.out" 2>/dev/null | head -1)
      [ -n "$h" ] && { echo "${h%:2002}" > "$W/seed.onion"; echo "seed onion ${h%:2002}"; exit 0; }
      sleep 4; done; echo "seed onion not found"; exit 1 ;;
  start) start "$2" ;;
  stop) pkill -f "appName=cairnport-VEY_TESTNET_$2 " ; true ;;
  stopall) pkill -u cptest -f "appName=cairnport-VEY_TESTNET_" ; true ;;
  seed-onion) seed_onion ;;
  *) echo "usage: $0 start-seed|start <name>|stop <name>|stopall|seed-onion"; exit 2 ;;
esac
