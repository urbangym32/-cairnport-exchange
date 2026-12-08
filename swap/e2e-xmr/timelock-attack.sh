#!/bin/bash
# Real time_lock attack: the seller's lock carries unlock_time 3000000 (test-only wallet-rpc). Buyer must refuse and refund.
cd /home/claude/swap/e2e-xmr; . ./lib.sh
R=results-timelock.txt; echo "run $(date -u +%FT%TZ)" > $R
export CAIRNPORT_ATTACK=time_lock SELLER_WALLET_RPC=/home/claude/swap/xmr/monero-attack/wallet-rpc-timelock.sh
asb_restart $E/asb-xmr-attack; unset CAIRNPORT_ATTACK SELLER_WALLET_RPC
newbuy tl "" 0.001
waitfor bob/tl.out "Monero lock transaction is invalid\|Monero lock transaction is valid" 400
echo "verdict: $(strip bob/tl.out | grep -oE 'Monero lock transaction is (in)?valid' | sort -u | tr '\n' ';') refusals: $(strip bob/tl.out | grep -c 'lacks the expected unlocked output\|non-zero unlock_time')" >> $R
LOCK=$(strip alice/asb.out | grep -A40 "ATTACK TEST: locking with unlock_time" | grep -oE "txid=[0-9a-f]{64}" | tail -1 | cut -d= -f2); echo "seller lock tx $LOCK" >> $R
sleep 20; mine 120
waitfor bob/tl.out "Swap completed" 400; echo "outcome: $(outcome bob/tl.out)" >> $R
asb_restart
echo done >> $R
