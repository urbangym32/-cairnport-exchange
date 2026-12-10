#!/usr/bin/env bash
# Runs the Phase 4 Haveno stack in ONE container, because Haveno's localhost P2P mode
# (no Tor) needs every node on the same loopback: seed node 2002, arbitrator 4444/API 9998,
# buyer ("alice") 5555/API 9999, seller ("bob") 6666/API 10000.
# Each node can be stopped/started individually (crash tests): see /opt/haveno/node.sh.
set -u
# no core dumps: a dump holds the JVM heap with the account password and unlocked keys (review R4 I-1); run the
# container with --cap-drop ALL --security-opt no-new-privileges:true --ulimit core=0 (compose.testnet.yml does)
ulimit -c 0
DATA=/home/vey/haveno
NODE=${XMR_NODE:-http://172.31.250.10:48081}
start() { # name kind port apiport walletport
  local name=$1 kind=$2 port=$3 api=${4:-} wport=${5:-}
  local jar=/opt/haveno/daemon.jar main=haveno.daemon.app.HavenoDaemonMain
  [[ $kind == seed ]] && { jar=/opt/haveno/seednode.jar; main=haveno.seednode.SeedNodeMain; }
  local args=(--baseCurrencyNetwork=VEY_TESTNET --useLocalhostForP2P=true
              --nodePort=$port --appName=cairnport-VEY_TESTNET_$name --appDataDir=$DATA/$name
              --xmrNode=$NODE --ignoreLocalXmrNode=true)
  if [[ $kind != seed ]]; then
    # security pass (SEC-A4 L4): the API password is in a 0600 haveno.properties, not on the command line
    mkdir -p $DATA/$name; ( umask 077; printf 'apiPassword=%s\n' "${HAVENO_API_PASSWORD:-apitest}" > $DATA/$name/haveno.properties; chmod 600 $DATA/$name/haveno.properties )
    args+=(--apiPort=$api --apiBindAddress=0.0.0.0 --passwordRequired=false --useNativeXmrWallet=false
           --walletRpcBindPort=$wport)
  fi
  mkdir -p $DATA/$name
  echo "$(date -u +%FT%TZ) starting $name" >> $DATA/stack.log
  # -XX:-UseBASE64Intrinsics: CVE-2026-114938 (JDK Base64 decoder overflow on peer data); the image also sets it in
  # JAVA_TOOL_OPTIONS, this keeps it when that is overridden
  # -XX:+DisableAttachMechanism: no process may attach to the JVM (second sweep EP-7). The testnet mines in bursts and has
  # no operator Monero nodes, so the chain guard, the own-peer check and the watch-key wait are off here (second sweep
  # N-1, N-4, P-5); they are on everywhere else. These three switches are test-harness settings: the node may only
  # honour them together with -Dcairnport.testHarness=true (looseningAllowed()), never on their own, so a "support"
  # message asking users to add them changes nothing (review R4 I-1). Do not pass them without testHarness.
  # CAIRNPORT_JAVA_OPTS: test-only overrides of the Cairnport guard settings (e.g. -Dcairnport.maxPayoutFee=...)
  nohup java -Xmx1g -XX:-UseBASE64Intrinsics -XX:+DisableAttachMechanism -Dcairnport.testHarness=true -Dcairnport.chainGuard=false -Dcairnport.xmrRequireOwnPeers=false -Dcairnport.watchKeyCoolingHours=0 ${CAIRNPORT_JAVA_OPTS:-} -cp $jar $main "${args[@]}" > $DATA/$name.out 2>&1 &
  echo $! > $DATA/$name.pid
}
case "${1:-all}" in
  all)
    start seed seed 2002; sleep 15
    start arbitrator daemon 4444 9998 38090
    start alice daemon 5555 9999 38091
    start bob daemon 6666 10000 38092
    while sleep 3600; do :; done ;;
  start) shift; start "$@" ;;
esac
