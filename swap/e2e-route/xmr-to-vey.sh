#!/bin/bash
# Guided two-step route XMR -> BTC -> VEY on the private test chains.
# Leg 1: the USER sells XMR for BTC (user runs a temporary XMR swap seller; a Cairnport
#        liquidity bot is the BTC payer). The seller's BTC redeem goes straight to...
# Leg 2: ...the deposit address of the user's VEY buyer, which then buys VEY from a
#        Cairnport VEY seller. The user never holds BTC in an outside wallet.
cd /home/claude/swap/e2e-route; . ../e2e/lib.sh
R=results.txt; echo "run $(date -u +%FT%TZ)" >> $R
XW(){ curl -s http://127.0.0.1:58090/json_rpc -d "{\"jsonrpc\":\"2.0\",\"id\":0,\"method\":\"$1\",\"params\":$2}"; }
xbal(){ XW open_wallet "{\"filename\":\"$1\"}" >/dev/null; XW refresh '{}' >/dev/null; XW get_balance '{}' | python3 -c "import json,sys;print(json.load(sys.stdin)['result']['balance']/1e12)"; }
PW=$(cat user-xmr-seller/rpc-password.txt)
U(){ curl -s -m 60 -H "Authorization: Bearer $PW" -H 'content-type: application/json' -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$1\",\"params\":$2}" http://127.0.0.1:9965; }
export CAIRNPORT_SWAP_REGTEST=1 RUST_MIN_STACK=67108864
XRPC=/home/claude/swap/xmr/monero-src/build/rel/bin/monero-wallet-rpc
VRPC=/home/claude/swap/vey-src/build/qa/bin/veylorah-wallet-rpc

# 0. the user's XMR seller (in the app this runs in the background, managed for the user)
pkill -9 -f e2e-route/user-xmr-seller.bin; sleep 2
(cd user-xmr-seller && CAIRNPORT_XMR_WALLET_RPC=$XRPC nohup ../user-xmr-seller.bin --testnet --config config.toml start \
   --rpc-bind-host 127.0.0.1 --rpc-bind-port 9965 --rpc-auth-file $PWD/rpc-auth.txt >> seller.out 2>&1 &)
sleep 50
UADDR=$(U monero_address '[]' | python3 -c "import json,sys;print(json.load(sys.stdin)['result']['address'])")
UPEER=$(U peer_id '[]' | python3 -c "import json,sys;print(json.load(sys.stdin)['result']['peer_id'])")
UBAL=$(U monero_balance '[]' | python3 -c "import json,sys;print(json.load(sys.stdin)['result']['balance'])")
if [ "$UBAL" = "0" ]; then   # test setup: give the user 0.5 XMR, wait until spendable
  XW open_wallet '{"filename":"miner"}' >/dev/null; XW refresh '{}' >/dev/null
  XW transfer "{\"destinations\":[{\"amount\":500000000000,\"address\":\"$UADDR\"}]}" >/dev/null
  sleep 260
fi
echo "user seller peer=$UPEER xmr_balance=$(U monero_balance '[]')" >> $R

# 1. leg 2 first: the user's VEY buyer, waiting for its BTC deposit
mkdir -p user-vey-buyer
(cd user-vey-buyer && CAIRNPORT_VEY_WALLET_RPC=$VRPC nohup /home/claude/swap/e2e/buyer-vey --testnet --data-base-dir $PWD/data buy-vey \
   --seller /ip4/127.0.0.1/tcp/9939/p2p/12D3KooWCvQ33UG4uAcfdzUdBeyXhRudC918X4DWNgs3upfsFZZL --max-price 0.0001 \
   --receive-address $(cat /home/claude/swap/e2e/bob/vey-address.txt) --electrum-rpc tcp://127.0.0.1:60401 \
   --monero-node-address http://127.0.0.1:48081 > leg2.out 2>&1 &)
waitfor user-vey-buyer/leg2.out "internal_wallet_address" 120 || exit 1
DEP=$(bob_deposit_addr user-vey-buyer/leg2.out)
# 2. leg 1's BTC goes straight to leg 2's deposit address
echo "redeem->deposit $(U set_external_bitcoin_redeem_address "[\"$DEP\"]") $DEP" >> $R

# 3. the Cairnport liquidity bot buys the user's XMR with BTC
XW open_wallet '{"filename":"bot"}' >/dev/null 2>&1 || true
XW create_wallet '{"filename":"bot","language":"English"}' >/dev/null 2>&1; XW open_wallet '{"filename":"bot"}' >/dev/null
BOTX=$(XW get_address '{}' | python3 -c "import json,sys;print(json.load(sys.stdin)['result']['address'])")
mkdir -p bot
(cd bot && CAIRNPORT_XMR_WALLET_RPC=$XRPC nohup /home/claude/swap/e2e-xmr/buyer-xmr --testnet --data-base-dir $PWD/data buy-xmr \
   --seller /ip4/127.0.0.1/tcp/9959/p2p/$UPEER --max-price 0.004 --receive-address $BOTX \
   --electrum-rpc tcp://127.0.0.1:60401 --monero-node-address http://127.0.0.1:58081 > leg1.out 2>&1 &)
waitfor bot/leg1.out "internal_wallet_address" 120 || exit 1
btc -rpcwallet=miner sendtoaddress $(bob_deposit_addr bot/leg1.out) 0.0012 >/dev/null

waitfor bot/leg1.out "Swap completed\|^Error:" 1200
echo "LEG1 $(strip bot/leg1.out | grep -oE 'Swap completed.*state=[a-z ]+' | tail -1)" >> $R
waitfor user-vey-buyer/leg2.out "Swap completed\|^Error:" 1500
echo "LEG2 $(strip user-vey-buyer/leg2.out | grep -oE 'Swap completed.*state=[a-z ]+' | tail -1)" >> $R
echo "user xmr after: $(U monero_balance '[]')" >> $R
echo done >> $R
