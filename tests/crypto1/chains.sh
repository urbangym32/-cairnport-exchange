#!/usr/bin/env bash
# Crypto payments stage 1: the two payment chains for the isolated test network, loopback only, offline.
#   Bitcoin Core v29.0 regtest  (RPC 127.0.0.1:18443, wallets alice and bob; P2P 127.0.0.1:18444)
#   second Bitcoin node for stage 2 (RPC 127.0.0.1:18453, connects only to the first; an independent view of the chain)
#   Monero v0.18.5.5 regtest, offline, fixed difficulty 1 (monerod RPC 127.0.0.1:58081, wallet-rpc alice 58091, bob 58092)
#   Wallets run as in Monero's own functional tests: mainnet prefixes, --allow-mismatched-daemon-version (regtest forks at height 1).
# Monero's own monero-wallet-rpc lives in its build directory, never next to VEY's binary of the same name.
#   stage 3: monerod 1 peers only with monerod 2 (P2P 58080 <-> 58180, RPC 58081 / 58181), view-only wallets for the
#   seller on each (58093 on node 1, 58094 on node 2) and a check wallet for the arbitrator (58095)
# Usage: chains.sh start|stop|btc2|btc1restart|xmr2
set -euo pipefail
BTC=${BTC_BIN:-/home/claude/chains/bitcoin/build/bin}
XMR=${XMR_BIN:-/home/claude/chains/monero/build/bin}
D=${CHAINS_DATA:-/home/claude/crypto1/chains}
SECRETS=${CHAINS_SECRETS:-/home/claude/crypto1/secrets}
case ${1:-start} in
start)
  mkdir -p "$D/btc" "$D/xmr" "$SECRETS"; chmod 700 "$SECRETS"
  [[ -f $SECRETS/btc-rpc.pw ]] || (umask 077; head -c 24 /dev/urandom | base64 | tr -d '/+=' > "$SECRETS/btc-rpc.pw")
  [[ -f $SECRETS/xmr-rpc.pw ]] || (umask 077; head -c 24 /dev/urandom | base64 | tr -d '/+=' > "$SECRETS/xmr-rpc.pw")
  "$BTC/bitcoind" -regtest -daemon -datadir="$D/btc" -rpcbind=127.0.0.1 -rpcallowip=127.0.0.1 \
     -listen=1 -bind=127.0.0.1:18444 -dnsseed=0 -fixedseeds=0 -rpcuser=cairnport -rpcpassword="$(cat "$SECRETS/btc-rpc.pw")" -fallbackfee=0.0002 -txindex=1
  "$XMR/monerod" --regtest --offline --fixed-difficulty 1 --detach --non-interactive --no-igd --no-zmq \
     --data-dir "$D/xmr/node" --p2p-bind-ip 127.0.0.1 --p2p-bind-port 58080 --rpc-bind-ip 127.0.0.1 --rpc-bind-port 58081 \
     --log-file "$D/xmr/node.log" --rpc-max-connections-per-private-ip 200 --rpc-max-connections 400
  sleep 8
  for w in alice bob bobshop; do
    port=$([[ $w == alice ]] && echo 58091 || echo 58092)
    mkdir -p "$D/xmr/$w"
    nohup "$XMR/monero-wallet-rpc" --allow-mismatched-daemon-version --daemon-address 127.0.0.1:58081 --trusted-daemon --rpc-bind-ip 127.0.0.1 \
      --rpc-bind-port $port --rpc-login "cairnport:$(cat "$SECRETS/xmr-rpc.pw")" --wallet-dir "$D/xmr/$w" --log-file "$D/xmr/$w.log" > "$D/xmr/$w.out" 2>&1 &
    echo $! > "$D/xmr/$w.pid"
  done
  echo started;;
btc1restart)
  "$BTC/bitcoin-cli" -regtest -datadir="$D/btc" -rpcuser=cairnport -rpcpassword="$(cat "$SECRETS/btc-rpc.pw")" stop || true; sleep 8
  "$BTC/bitcoind" -regtest -daemon -datadir="$D/btc" -rpcbind=127.0.0.1 -rpcallowip=127.0.0.1 \
     -listen=1 -bind=127.0.0.1:18444 -dnsseed=0 -fixedseeds=0 -rpcuser=cairnport -rpcpassword="$(cat "$SECRETS/btc-rpc.pw")" -fallbackfee=0.0002 -txindex=1
  sleep 5; for w in alice bob bobshop; do "$BTC/bitcoin-cli" -regtest -datadir="$D/btc" -rpcuser=cairnport -rpcpassword="$(cat "$SECRETS/btc-rpc.pw")" loadwallet $w >/dev/null 2>&1 || true; done
  echo restarted;;
btc2)
  mkdir -p "$D/btc2"
  "$BTC/bitcoind" -regtest -daemon -datadir="$D/btc2" -rpcbind=127.0.0.1 -rpcallowip=127.0.0.1 -rpcport=18453 -port=18454 \
     -listen=0 -connect=127.0.0.1:18444 -dnsseed=0 -fixedseeds=0 -rpcuser=cairnport -rpcpassword="$(cat "$SECRETS/btc-rpc.pw")"
  echo started btc2;;
xmrwallets)  # stage 3: restart every Monero wallet RPC with the login
  [[ -f $SECRETS/xmr-rpc.pw ]] || (umask 077; head -c 24 /dev/urandom | base64 | tr -d '/+=' > "$SECRETS/xmr-rpc.pw")
  for spec in alice:58091:58081 bob:58092:58081 bobview:58093:58081 bobview2:58094:58181 arbcheck:58095:58081; do
    IFS=: read -r w port dport <<< "$spec"
    pkill -f "rpc-bind-port $port" || true; sleep 2
    mkdir -p "$D/xmr/$w"
    if [[ -f $D/xmr/$w/$w.keys ]]; then open=(--wallet-file "$D/xmr/$w/$w" --password ""); else open=(--wallet-dir "$D/xmr/$w"); fi
    nohup "$XMR/monero-wallet-rpc" --allow-mismatched-daemon-version --daemon-address 127.0.0.1:$dport --untrusted-daemon --rpc-bind-ip 127.0.0.1 \
      --rpc-bind-port $port --rpc-login "cairnport:$(cat "$SECRETS/xmr-rpc.pw")" "${open[@]}" \
      --log-file "$D/xmr/$w.log" > "$D/xmr/$w.out" 2>&1 &
    echo $! > "$D/xmr/$w.pid"
  done
  echo restarted wallets;;
xmr2)
  pkill -f "monerod --regtest" || true; sleep 8
  "$XMR/monerod" --regtest --fixed-difficulty 1 --detach --non-interactive --no-igd --no-zmq --hide-my-port \
     --data-dir "$D/xmr/node" --p2p-bind-ip 127.0.0.1 --p2p-bind-port 58080 --rpc-bind-ip 127.0.0.1 --rpc-bind-port 58081 \
     --add-exclusive-node 127.0.0.1:58180 --log-file "$D/xmr/node.log" --rpc-max-connections-per-private-ip 200 --rpc-max-connections 400
  mkdir -p "$D/xmr/node2"
  "$XMR/monerod" --regtest --fixed-difficulty 1 --detach --non-interactive --no-igd --no-zmq --hide-my-port \
     --data-dir "$D/xmr/node2" --p2p-bind-ip 127.0.0.1 --p2p-bind-port 58180 --rpc-bind-ip 127.0.0.1 --rpc-bind-port 58181 \
     --add-exclusive-node 127.0.0.1:58080 --log-file "$D/xmr/node2.log" --rpc-max-connections-per-private-ip 200 --rpc-max-connections 400
  sleep 8
  for spec in bobview:58093:58081 bobview2:58094:58181 arbcheck:58095:58081; do
    IFS=: read -r w port dport <<< "$spec"
    pgrep -f "rpc-bind-port $port" >/dev/null && continue
    mkdir -p "$D/xmr/$w"
    nohup "$XMR/monero-wallet-rpc" --allow-mismatched-daemon-version --daemon-address 127.0.0.1:$dport --untrusted-daemon --rpc-bind-ip 127.0.0.1 \
      --rpc-bind-port $port --rpc-login "cairnport:$(cat "$SECRETS/xmr-rpc.pw")" --wallet-dir "$D/xmr/$w" --log-file "$D/xmr/$w.log" > "$D/xmr/$w.out" 2>&1 &
    echo $! > "$D/xmr/$w.pid"
  done
  echo started xmr2;;
stop)
  "$BTC/bitcoin-cli" -regtest -datadir="$D/btc" -rpcuser=cairnport -rpcpassword="$(cat "$SECRETS/btc-rpc.pw")" stop || true
  "$BTC/bitcoin-cli" -regtest -datadir="$D/btc2" -rpcport=18453 -rpcuser=cairnport -rpcpassword="$(cat "$SECRETS/btc-rpc.pw")" stop 2>/dev/null || true
  for w in alice bob bobview bobview2 arbcheck; do kill "$(cat "$D/xmr/$w.pid")" 2>/dev/null || true; done
  pkill -f "monerod --regtest" || true;;
esac
