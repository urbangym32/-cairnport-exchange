#!/usr/bin/env bash
# Stage 2/3 stack: restart the Haveno nodes with the payment watcher on. Alice (buyer) checks her own Bitcoin wallet
# "alice" and Monero wallet (58091) for payments she sent; Bob (seller) watches his view-only Monero wallets (58093 on
# monerod 1, 58094 on monerod 2); the arbitrator checks Monero tx keys with its own wallet (58095).
# Usage: stack2.sh restart|stop|start
set -u
REPO=$(cd "$(dirname "$0")/../.." && pwd)
export P5_DATA=${P5_DATA:-/home/claude/crypto1/haveno} P5_SECRETS=${P5_SECRETS:-/home/claude/crypto1/secrets/witness} P5_JARS=${P5_JARS:-/home/claude/up/haveno}
S=$REPO/tests/phase5/stack.sh
C="-Dcairnport.btcRpc=http://127.0.0.1:18443,http://127.0.0.1:18453 -Dcairnport.btcRpcUser=cairnport -Dcairnport.btcRpcPasswordFile=${CHAINS_SECRETS:-/home/claude/crypto1/secrets}/btc-rpc.pw -Dcairnport.paymentWatchIntervalSeconds=5 -Dcairnport.xmrRpcUser=cairnport -Dcairnport.xmrRpcPasswordFile=${CHAINS_SECRETS:-/home/claude/crypto1/secrets}/xmr-rpc.pw"
case ${1:-restart} in
stop) for n in alice bob arbitrator seed; do bash $S stop $n; done; pkill -f witness.py; sleep 20 ;;
start)
  bash $S witness; sleep 2
  CAIRNPORT_JAVA_OPTS="$C" bash $S start seed seed 2002; sleep 15
  CAIRNPORT_JAVA_OPTS="$C -Dcairnport.xmrCheckRpc=http://127.0.0.1:58095 -Dcairnport.xmrCheckDaemon=http://127.0.0.1:58081" bash $S start arbitrator daemon 4444 9998 38190
  CAIRNPORT_JAVA_OPTS="$C -Dcairnport.marketApiPort=18999 -Dcairnport.xmrWatchRpc=http://127.0.0.1:58093,http://127.0.0.1:58094 -Dcairnport.xmrWatchDaemon=http://127.0.0.1:58081,http://127.0.0.1:58181" bash $S start bob daemon 6666 10000 38192
  CAIRNPORT_JAVA_OPTS="$C -Dcairnport.btcBuyerWallet=alice -Dcairnport.xmrBuyerWalletRpc=http://127.0.0.1:58091" bash $S start alice daemon 5555 9999 38191 ;;
restart) "$0" stop; "$0" start ;;
esac
