#!/usr/bin/env bash
# Loopback-only admin P2P test: seed node + two daemons on VEY_TESTNET, no chain node.
set -u
J=/home/claude/up/haveno; D=/tmp/live
start() { # name kind port [api]
  local name=$1 kind=$2 port=$3 api=${4:-}
  local jar=$D/jars/daemon-all.jar main=haveno.daemon.app.HavenoDaemonMain
  [[ $kind == seed ]] && { jar=$D/jars/seednode-all.jar; main=haveno.seednode.SeedNodeMain; }
  local args=(--baseCurrencyNetwork=VEY_TESTNET --useLocalhostForP2P=true --nodePort=$port
              --appName=cairnport-VEY_TESTNET_$name --appDataDir=$D/$name
              --xmrNode=http://127.0.0.1:38081 --ignoreLocalXmrNode=false --providers=http://127.0.0.1:8078/)
  mkdir -p $D/$name
  if [[ $kind != seed ]]; then
    ( umask 077; printf 'apiPassword=apitest\n' > $D/$name/haveno.properties )
    args+=(--apiPort=$api --apiBindAddress=127.0.0.1 --passwordRequired=false --useNativeXmrWallet=false)
  fi
  nohup java -Xmx1g -XX:-UseBASE64Intrinsics -Dcairnport.testHarness=true ${EXTRA:-} -cp "$jar" $main "${args[@]}" >> $D/$name.out 2>&1 &
  echo $! > $D/$name.pid
}
start "$@"
