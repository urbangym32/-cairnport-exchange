#!/usr/bin/env bash
# BTC -> VEY atomic swap with both programs in Cairnport Tor mode, run as user cptest so the leak firewall
# counts every packet they send off this machine. The seller is reached as an onion service; the buyer and
# seller reach Electrum and the VEY node through their onion addresses. Prerequisites: private-tor.sh start,
# leak-firewall.sh on, chains-start.sh, the seller running (torswap/alice/run.sh) and funded.
# Usage: swap-tor.sh [btc_amount]
set -u
T=$(cd "$(dirname "$0")" && pwd)
W=${TORTEST:-/home/claude/torswap}
BIN=${SWAP_BIN:-/home/claude/swap/cps/target/debug}
read -r SO VO EO _VR < "$W/onions.txt"
strip(){ sed 's/\x1b\[[0-9;]*m//g' "$1"; }
waitfor(){ local i=0; while ! strip "$1" | grep -q "$2"; do sleep 2; i=$((i+2)); [ $i -ge $3 ] && { echo "TIMEOUT waiting for $2"; return 1; }; done; echo "seen: $2"; }
PEER=$(strip "$W/alice/asb.out" | grep -oE "/p2p/12D3Koo[A-Za-z0-9]+" | head -1)
[ -n "$PEER" ] || { echo "seller peer id not found"; exit 1; }
mkdir -p "$W/bob"; chown cptest "$W/bob"
RECV=$(python3 -I -c "import sys; sys.path.insert(0,'$T'); from chainlib import vey_rpc; print(vey_rpc('create_address',{'account_index':0,'label':'tor-swap'})['address'])")
echo "$RECV" > "$W/bob/vey-address.txt"
OUT=$W/bob/swap-$(date +%H%M%S).out
bash "$T/leak-firewall.sh" zero
(cd "$W/bob" && runuser -u cptest -- env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy -u ALL_PROXY -u NO_PROXY -u no_proxy \
  HOME=/home/cptest CAIRNPORT_SWAP_REGTEST=1 RUST_MIN_STACK=67108864 \
  CAIRNPORT_VEY_WALLET_RPC=/home/claude/vey/src/build/qa/bin/veylorah-wallet-rpc \
  CAIRNPORT_NETWORK=tor CAIRNPORT_TOR_SOCKS=127.0.0.1:19050 \
  "$BIN/cairnport-swap" --testnet --data-base-dir "$W/bob/data" buy-vey \
  --seller "/onion3/${SO%.onion}:9939$PEER" --max-price 0.0001 --receive-address "$RECV" \
  --electrum-rpc "tcp://$EO:60401" --monero-node-address "http://$VO:48081" > "$OUT" 2>&1 &)
waitfor "$OUT" "internal_wallet_address" 300 || { tail -20 "$OUT"; exit 1; }
DEP=$(strip "$OUT" | grep -oE "internal_wallet_address=bcrt1[a-z0-9]+" | tail -1 | cut -d= -f2)
python3 -I -c "import sys; sys.path.insert(0,'$T'); from chainlib import btc; print(btc('-rpcwallet=miner','sendtoaddress','$DEP','${1:-0.0012}'))"
waitfor "$OUT" "Swap completed\|^Error:" 1500
strip "$OUT" | grep -E "Swap completed|Error:" | tail -2
echo "leaks:"; bash "$T/leak-firewall.sh" count | grep -E "APP-LEAK|CAIRNPORT-LEAK \""
echo "out: $OUT"
