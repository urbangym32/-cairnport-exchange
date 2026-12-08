#!/bin/bash
# BTC<->XMR: scenarios S2-S5, price limit, attacks A1-A4 against the XMR variant. Summary -> results-scen.txt
cd /home/claude/swap/e2e-xmr; . ./lib.sh
R=results-final.txt
echo "run $(date -u +%FT%TZ)" > $R
asb_restart
# S1 happy path
B0=$(xmrbal bob); newbuy s1 "" 0.0012; waitfor bob/s1.out "Swap completed\|^Error:" 900; sleep 30; echo "S1 $(outcome bob/s1.out) bob_xmr $B0 -> $(xmrbal bob)" >> $R
# S2 buyer vanishes, returns after cancel
 newbuy s2; waitfor bob/s2.out "Monero lock transaction is valid\|lock transaction candidate" 300; pkill -9 -f "e2e-xmr/buyer-xmr "; S=$(sid bob/s2.out); mine 110; sleep 60; resume $S bob/s2r.out; waitfor bob/s2r.out "Swap completed" 400; echo "S2 $(outcome bob/s2r.out)" >> $R
waitfor alice/asb.out "Published Monero refund transaction swap_id=$S" 300; echo "S2-alice $(strip alice/asb.out | grep -c "Published Monero refund transaction swap_id=$S")" >> $R
# S3 buyer vanishes past punish
newbuy s3; waitfor bob/s3.out "Monero lock transaction is valid\|lock transaction candidate" 300; pkill -9 -f "e2e-xmr/buyer-xmr "; S=$(sid bob/s3.out); mine 110; sleep 45; mine 60; sleep 60; resume $S bob/s3r.out; waitfor bob/s3r.out "Swap completed" 400; echo "S3 $(outcome bob/s3r.out)" >> $R
# S4 seller crash after BTC lock
touch ticker.pause; newbuy s4; btc -rpcwallet=miner -generate 1 >/dev/null; waitfor bob/s4.out "kind=lock" 240; pkill -9 -f asb-xmr; btc -rpcwallet=miner -generate 2 >/dev/null; rm ticker.pause; asb_restart; waitfor bob/s4.out "Swap completed\|^Error:" 600; echo "S4 $(outcome bob/s4.out)" >> $R
# S5 seller offline after BTC lock
touch ticker.pause; newbuy s5; btc -rpcwallet=miner -generate 1 >/dev/null; waitfor bob/s5.out "kind=lock" 240; pkill -9 -f asb-xmr; mine 120; rm ticker.pause; waitfor bob/s5.out "Swap completed\|^Error:" 600; echo "S5 $(outcome bob/s5.out)" >> $R
# price limit: buyer must refuse a seller above --max-price
asb_restart; MAX_PRICE=0.0035 newbuy price "" 0.0012; waitfor bob/price.out "above --max-price\|Accepting the seller" 300; sleep 5; pkill -9 -f "e2e-xmr/buyer-xmr "; echo "PRICE $(strip bob/price.out | grep -oE "above --max-price|Accepting the seller's offer|Swap setup completed" | sort -u | tr '\n' ';')" >> $R
# attacks
for MODE in short_lock wrong_address wrong_txid time_lock extra_deposit; do
  export CAIRNPORT_ATTACK=$MODE CAIRNPORT_ATTACK_ADDR=$(cat alice/own-address.txt) CAIRNPORT_ATTACK_TXID=49ddfa15539ea5c625f1e7cb96df60eb9f43bd37a63f96d040e5e761388d5548
  # time_lock needs a test-only wallet-rpc: official monero-wallet-rpc refuses unlock_time transfers
  if [ $MODE = time_lock ]; then export SELLER_WALLET_RPC=/home/claude/swap/xmr/monero-attack/build/rel/bin/monero-wallet-rpc; else unset SELLER_WALLET_RPC; fi
  asb_restart $E/asb-xmr-attack; unset CAIRNPORT_ATTACK SELLER_WALLET_RPC
  newbuy a-$MODE "" 0.001
  if [ $MODE = extra_deposit ]; then
    waitfor bob/a-$MODE.out "Swap completed\|^Error:" 600; echo "A-$MODE $(outcome bob/a-$MODE.out)" >> $R
  else
    waitfor bob/a-$MODE.out "Monero lock transaction is invalid\|Monero lock transaction is valid" 300; sleep 20; mine 120
    waitfor bob/a-$MODE.out "Swap completed" 300; echo "A-$MODE $(outcome bob/a-$MODE.out) $(strip bob/a-$MODE.out | grep -c 'non-zero unlock_time') unlock-refusals; seller-attack-logs $(strip alice/asb.out | grep -c 'ATTACK TEST: locking with unlock_time')" >> $R
  fi
done
asb_restart
echo done >> $R
