#!/bin/bash
# Re-runs scenarios 2-5 and attacks A1-A4 against the current binaries. Summary -> results-r2.txt
cd /home/claude/swap/e2e; . ./lib.sh
R=results-r2.txt
asb_restart(){ pkill -9 -f "asb-normal|asb-attack"; sleep 3; (ASB_BIN=${1:-$E/asb-normal} nohup ./alice/run.sh >/dev/null 2>&1 &); sleep 45; }
newbuy(){ OUT=bob/$1.out; (cd bob && nohup ./run.sh $2 > $1.out 2>&1 &); waitfor $OUT "internal_wallet_address" 120 >/dev/null; btc -rpcwallet=miner sendtoaddress $(bob_deposit_addr $OUT) ${3:-0.0012} >/dev/null; }
sid(){ strip $1 | grep -oE "Starting new swap swap_id=[0-9a-f-]+" | head -1 | cut -d= -f2; }
mine(){ for i in $(seq 1 $(( $1 / 10 ))); do btc -rpcwallet=miner -generate 10 >/dev/null; sleep 4; done; }
resume(){ (nohup bob/resume.sh $1 > $2 2>&1 &); }
outcome(){ strip $1 | grep -oE "state=btc is refunded|state=xmr is redeemed|Swap completed after resuming swap_id=[0-9a-f-]+ state=[a-z ]+|You have been punished|cooperatively redeem|Monero lock transaction is invalid" | sort -u | tr '\n' ';'; }
echo "run-attacks $(date -u +%FT%TZ)" >> $R
# price limit: buyer must refuse a seller above --max-price
asb_restart; (cd bob && MAX_PRICE=0.00009 nohup ./run.sh > price.out 2>&1 &); waitfor bob/price.out "above --max-price\|Accepting" 300; sleep 5; pkill -9 -f "debug/cairnport-swap "; echo "PRICE $(strip bob/price.out | grep -oE "above --max-price|Accepting the seller's offer|Swap setup completed" | sort -u | tr '\n' ';')" >> $R
# attacks
for MODE in short_lock wrong_address wrong_txid extra_deposit; do
  export CAIRNPORT_ATTACK=$MODE CAIRNPORT_ATTACK_ADDR=$(cat alice/own-address.txt) CAIRNPORT_ATTACK_TXID=49ddfa15539ea5c625f1e7cb96df60eb9f43bd37a63f96d040e5e761388d5548
  asb_restart $E/asb-attack; unset CAIRNPORT_ATTACK
  newbuy a-$MODE "" 0.001
  if [ $MODE = extra_deposit ]; then
    waitfor bob/a-$MODE.out "Swap completed\|^Error" 600; echo "A-$MODE $(outcome bob/a-$MODE.out)" >> $R
  else
    waitfor bob/a-$MODE.out "Monero lock transaction is invalid\|Monero lock transaction is valid" 300; sleep 20; mine 120
    waitfor bob/a-$MODE.out "Swap completed" 300; echo "A-$MODE $(outcome bob/a-$MODE.out)" >> $R
  fi
done
asb_restart
echo done >> $R
