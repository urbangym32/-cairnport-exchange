#!/usr/bin/env bash
# BTC -> XMR atomic swap with both XMR-variant programs in Cairnport Tor mode, run as user cptest (leak firewall
# counts every packet they send off this machine). Monero regtest (official build, offline) answers RPC on
# 198.51.100.10:58081 and is reached only as an onion; the seller is an onion service; Electrum via its onion.
# Prerequisites: private-tor.sh start, leak-firewall.sh on, chains-start.sh + onions-setup.sh (BTC, Electrum onion),
# ticker.py running (BTC blocks), Monero built in $XMR_BIN.
# Usage: swap-xmr-tor.sh setup | seller | swap [btc_amount]
set -u
T=$(cd "$(dirname "$0")" && pwd)
W=${TORTEST:-/home/claude/torswap}
X=$W/xmr
XMR_BIN=${XMR_BIN:-/home/claude/swap/xmr/monero-src/build/rel/bin}
BIN=${SWAP_BIN:-/home/claude/swap/cps-xmr/target/debug}
strip(){ sed 's/\x1b\[[0-9;]*m//g' "$1"; }
waitfor(){ local i=0; while ! strip "$1" | grep -q "$2"; do sleep 2; i=$((i+2)); [ $i -ge $3 ] && { echo "TIMEOUT waiting for $2"; return 1; }; done; echo "seen: $2"; }
xrpc(){ curl -s --noproxy '*' -X POST "http://127.0.0.1:${2:-58090}/json_rpc" -d "{\"jsonrpc\":\"2.0\",\"id\":0,\"method\":\"$1\",\"params\":${3:-{\}}}"; }
dget(){ curl -s --noproxy '*' -X POST "http://127.0.0.1:58081/json_rpc" -d "{\"jsonrpc\":\"2.0\",\"id\":0,\"method\":\"$1\",\"params\":${2:-{\}}}"; }
mine(){ dget generateblocks "{\"amount_of_blocks\":$1,\"wallet_address\":\"$(cat $X/miner-address.txt)\"}" >/dev/null; }
case "${1:-}" in
setup)
  mkdir -p "$X/node" "$X/w"
  pkill -f "monerod --regtest.*$X/node" ; pkill -f "monero-wallet-rpc.*58090"; sleep 2
  "$XMR_BIN/monerod" --regtest --keep-fakechain --offline --fixed-difficulty 1 --data-dir "$X/node" \
    --rpc-bind-ip 0.0.0.0 --confirm-external-bind --rpc-bind-port 58081 --p2p-bind-ip 127.0.0.1 --p2p-bind-port 58080 \
    --no-igd --no-zmq --non-interactive --disable-dns-checkpoints --rpc-max-connections-per-private-ip 400 \
    --rpc-max-connections-per-public-ip 400 --rpc-max-connections 800 --detach --log-file "$X/node.log"
  sleep 5
  nohup "$XMR_BIN/monero-wallet-rpc" --daemon-address 127.0.0.1:58081 --rpc-bind-ip 127.0.0.1 --rpc-bind-port 58090 \
    --allow-mismatched-daemon-version --disable-rpc-login --wallet-dir "$X/w" --log-file "$X/wrpc.log" > "$X/wrpc.out" 2>&1 &
  sleep 4
  xrpc open_wallet 58090 '{"filename":"miner","password":""}' | grep -q '"result"' || xrpc create_wallet 58090 '{"filename":"miner","password":"","language":"English"}' >/dev/null
  xrpc get_address 58090 '{"account_index":0}' | python3 -I -c "import json,sys; print(json.load(sys.stdin)['result']['address'])" > "$X/miner-address.txt"
  [ "$(dget get_block_count | python3 -I -c "import json,sys; print(json.load(sys.stdin)['result']['count'])")" -lt 200 ] && mine 200
  XO=$(python3 -I "$T/onion.py" 58081 198.51.100.10:58081); SO=$(python3 -I "$T/onion.py" 9949 127.0.0.1:9949)
  echo "$SO $XO" > "$X/onions.txt"; cat "$X/onions.txt"
  read -r _ _ EO _ < "$W/onions.txt"
  mkdir -p "$X/alice"
  sed -e "s#/home/claude/swap/e2e-xmr/alice/data#$X/alice/data#" -e "s#tcp://127.0.0.1:60401#tcp://$EO:60401#" \
      -e "s#http://127.0.0.1:58081#http://$XO:58081#" \
      -e "s#^listen = .*#listen = [\"/ip4/127.0.0.1/tcp/9949\"]\nexternal_addresses = [\"/onion3/${SO%.onion}:9949\"]#" \
      /home/claude/-cairnport-exchange/swap/e2e-xmr/alice-config.toml > "$X/alice/config.toml"
  chown -R cptest "$X/alice"; echo setup done ;;
seller)
  pkill -f "cairnport-xmr-swap-seller"; sleep 2
  cd "$X/alice"; : > asb.out
  nohup runuser -u cptest -- env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy -u ALL_PROXY HOME=/home/cptest \
    CAIRNPORT_SWAP_REGTEST=1 CAIRNPORT_XMR_WALLET_RPC=$XMR_BIN/monero-wallet-rpc RUST_BACKTRACE=1 RUST_MIN_STACK=67108864 \
    CAIRNPORT_NETWORK=tor CAIRNPORT_TOR_SOCKS=127.0.0.1:19050 \
    "$BIN/cairnport-xmr-swap-seller" --testnet --config config.toml start >> asb.out 2>&1 &
  waitfor "$X/alice/asb.out" "New listen address" 300 || { strip asb.out | tail -20; exit 1; }
  # the seller's address: open a copy of its wallet in the helper wallet-rpc (test only)
  cp "$X/alice/data/monero/wallets/asb-wallet.keys" "$X/w/seller-copy.keys"; cp "$X/alice/data/monero/wallets/asb-wallet" "$X/w/seller-copy"
  xrpc open_wallet 58090 '{"filename":"seller-copy","password":""}' >/dev/null
  A=$(xrpc get_address 58090 '{"account_index":0}' | python3 -I -c "import json,sys; print(json.load(sys.stdin)['result']['address'])")
  xrpc open_wallet 58090 '{"filename":"miner","password":""}' >/dev/null; rm -f "$X/w/seller-copy" "$X/w/seller-copy.keys"
  echo "seller XMR address $A"
  xrpc refresh 58090 >/dev/null
  xrpc transfer 58090 "{\"destinations\":[{\"address\":\"$A\",\"amount\":20000000000000}]}" | head -c 200; echo
  mine 12; echo funded ;;
swap)
  read -r SO XO < "$X/onions.txt"; read -r _ _ EO _ < "$W/onions.txt"
  PEER=$(strip "$X/alice/asb.out" | grep -oE "/p2p/12D3Koo[A-Za-z0-9]+" | head -1)
  mkdir -p "$X/bob"; chown cptest "$X/bob"
  RECV=$(xrpc create_address 58090 '{"account_index":0,"label":"tor-swap"}' | python3 -I -c "import json,sys; print(json.load(sys.stdin)['result']['address'])")
  OUT=$X/bob/swap-$(date +%H%M%S).out
  bash "$T/leak-firewall.sh" zero
  (cd "$X/bob" && runuser -u cptest -- env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy -u ALL_PROXY HOME=/home/cptest \
    CAIRNPORT_SWAP_REGTEST=1 RUST_MIN_STACK=67108864 CAIRNPORT_XMR_WALLET_RPC=$XMR_BIN/monero-wallet-rpc \
    CAIRNPORT_NETWORK=tor CAIRNPORT_TOR_SOCKS=127.0.0.1:19050 \
    "$BIN/cairnport-xmr-swap" --testnet --data-base-dir "$X/bob/data" buy-xmr \
    --seller "/onion3/${SO%.onion}:9949$PEER" --max-price 0.004 --receive-address "$RECV" \
    --electrum-rpc "tcp://$EO:60401" --monero-node-address "http://$XO:58081" > "$OUT" 2>&1 &)
  waitfor "$OUT" "internal_wallet_address" 300 || { strip "$OUT" | grep -v "^\s*at \|^ *[0-9]*: " | tail -15; exit 1; }
  DEP=$(strip "$OUT" | grep -oE "internal_wallet_address=bcrt1[a-z0-9]+" | tail -1 | cut -d= -f2)
  python3 -I -c "import sys; sys.path.insert(0,'$T'); from chainlib import btc; print(btc('-rpcwallet=miner','sendtoaddress','$DEP','${2:-0.0012}'))"
  # Monero blocks for the lock confirmations (the BTC ticker runs separately)
  ( for i in $(seq 1 120); do mine 1; sleep 10; strip "$OUT" | grep -q "Swap completed\|^Error:" && break; done ) &
  waitfor "$OUT" "Swap completed\|^Error:" 1500
  strip "$OUT" | grep -oE "Swap completed swap_id=[0-9a-f-]+ state=[a-z ]+|^Error:.*" | head -2
  echo "leaks:"; bash "$T/leak-firewall.sh" count | grep -E "APP-LEAK|CAIRNPORT-LEAK \""
  echo "out: $OUT" ;;
*) echo "usage: $0 setup|seller|swap [btc]"; exit 2 ;;
esac
