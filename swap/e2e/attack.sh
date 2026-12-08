#!/bin/bash
# usage: attack.sh MODE  -> runs one swap against a cheating seller and checks the buyer is safe
MODE=$1; cd /home/claude/swap/e2e; . ./lib.sh
pkill -9 -f "asb-normal|asb-attack|debug/cairnport-swap-seller"; sleep 2
export CAIRNPORT_ATTACK=$MODE CAIRNPORT_ATTACK_ADDR=$(cat alice/own-address.txt) CAIRNPORT_ATTACK_TXID=49ddfa15539ea5c625f1e7cb96df60eb9f43bd37a63f96d040e5e761388d5548
ASB_BIN=$E/asb-attack nohup ./alice/run.sh >/dev/null 2>&1 &
sleep 40
OUT=bob/attack-$MODE.out
(cd bob && nohup ./run.sh > attack-$MODE.out 2>&1 &)
waitfor $OUT "internal_wallet_address" 120 || exit 1
btc -rpcwallet=miner sendtoaddress $(bob_deposit_addr $OUT) 0.001 >/dev/null
waitfor $OUT "kind=lock" 240 || exit 1
# give the seller time to lock and the buyer time to judge it
waitfor $OUT "Monero lock transaction is invalid\|Monero lock transaction is valid" 300
sleep 20
for i in $(seq 1 12); do btc -rpcwallet=miner -generate 10 >/dev/null; sleep 4; done
waitfor $OUT "state=btc is refunded\|Swap completed" 300
strip $OUT | grep -oE "Monero lock transaction is (in)?valid|Sent encrypted signature|kind=cancel|kind=full btc refund|state=btc is refunded|xmr is redeemed|Swap completed[^=]*" | sort | uniq -c
