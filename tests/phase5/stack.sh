#!/usr/bin/env bash
# Phase 5 (FCMP++) Haveno stack on loopback, no containers: the isolated QA-height Veylorah FCMP++ node
# (127.0.0.1:38081, offline), the external rollback witness, a seed node, the arbitrator and two traders.
# Same layout as docker/haveno-stack.sh (Phase 4). Nothing here listens on a non-loopback address.
# Usage: stack.sh witness|all|start <name> <kind> <port> [api] [walletport]|stop <name>|kill <name>
set -u
REPO=$(cd "$(dirname "$0")/../.." && pwd)
DATA=${P5_DATA:-/home/claude/p5/t1/haveno}
JARS=${P5_JARS:-/home/claude/up/haveno}
NODE=${XMR_NODE:-http://127.0.0.1:38081}
SECRETS=${P5_SECRETS:-/home/claude/p5/t1/secrets}
WITNESS_OPTS="-Dcairnport.testHarness=true -Dcairnport.witnessUrl=http://127.0.0.1:48100 -Dcairnport.witnessTokenFile=$SECRETS/witness-%n.token"
mkdir -p "$DATA"
witness() {
  mkdir -p "$SECRETS" "$DATA/witness"; chmod 700 "$SECRETS"
  python3 - "$SECRETS" <<'PY'
import hashlib, json, os, secrets, sys
d = sys.argv[1]; tokens = {}
for n in ("arbitrator", "alice", "bob"):
    p = os.path.join(d, f"witness-{n}.token")
    if not os.path.exists(p):
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600); os.write(fd, secrets.token_hex(32).encode()); os.close(fd)
    tokens[n] = hashlib.sha256(open(p, "rb").read().strip()).hexdigest()
p = os.path.join(d, "node-tokens.json"); fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600); os.write(fd, json.dumps(tokens).encode()); os.close(fd)
PY
  nohup python3 -I "$REPO/tools/witness/witness.py" --dir "$DATA/witness" --bind 127.0.0.1 --port 48100 --node-tokens "$SECRETS/node-tokens.json" > "$DATA/witness.out" 2>&1 &
  echo $! > "$DATA/witness.pid"
}
start() { # name kind port apiport walletport
  local name=$1 kind=$2 port=$3 api=${4:-} wport=${5:-}
  local jar=$JARS/daemon/build/libs/daemon-all.jar main=haveno.daemon.app.HavenoDaemonMain
  [[ $kind == seed ]] && { jar=$JARS/seednode/build/libs/seednode-all.jar; main=haveno.seednode.SeedNodeMain; }
  local args=(--baseCurrencyNetwork=VEY_TESTNET --useLocalhostForP2P=true
              --nodePort=$port --appName=cairnport-VEY_TESTNET_$name --appDataDir=$DATA/$name
              --xmrNode=$NODE --ignoreLocalXmrNode=false --providers=http://127.0.0.1:8078/)  # no outside price host  # loopback node: "ignore" would drop it
  if [[ $kind != seed ]]; then
    # security pass (SEC-A4 L4): the API password is in a 0600 haveno.properties, not on the command line
    mkdir -p "$DATA/$name"; ( umask 077; printf 'apiPassword=%s\n' "${HAVENO_API_PASSWORD:-apitest}" > "$DATA/$name/haveno.properties"; chmod 600 "$DATA/$name/haveno.properties" )
    args+=(--apiPort=$api --apiBindAddress=127.0.0.1 --passwordRequired=false --useNativeXmrWallet=false
           --walletRpcBindPort=$wport)
  fi
  mkdir -p "$DATA/$name"
  echo "$(date -u +%FT%TZ) starting $name" >> "$DATA/stack.log"
  nohup java -Xmx1g -XX:-UseBASE64Intrinsics $WITNESS_OPTS ${CAIRNPORT_EXTRA_OPTS--Dcairnport.paymentSentNudgeMinutes=2} ${CAIRNPORT_JAVA_OPTS:-} -cp "$jar" $main "${args[@]}" >> "$DATA/$name.out" 2>&1 &
  echo $! > "$DATA/$name.pid"
}
spec() { case $1 in seed) echo "seed seed 2002";; arbitrator) echo "arbitrator daemon 4444 9998 38190";; alice) echo "alice daemon 5555 9999 38191";; bob) echo "bob daemon 6666 10000 38192";; esac; }
case "${1:-all}" in
  witness) witness ;;
  all) witness; sleep 2; start $(spec seed); sleep 15; for n in arbitrator alice bob; do start $(spec $n); done ;;
  start) start $(spec "$2") ;;
  stop) kill "$(cat "$DATA/$2.pid")" 2>/dev/null; true ;;
  kill) kill -9 "$(cat "$DATA/$2.pid")" 2>/dev/null; pkill -9 -f "[w]allet-dir $DATA/$2/" ; true ;;
esac
