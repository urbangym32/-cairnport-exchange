#!/bin/bash
# Live price change: persisted across restart, buyer with old max refused, buyer with new max completes.
cd /home/claude/swap/e2e; . ./lib.sh
eval "$(sed -n '6,10p' scenarios.sh)"
PW=$(cat alice/rpc-password.txt)
r(){ curl -s -m 30 -H "Authorization: Bearer $PW" -H 'content-type: application/json' -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$1\",\"params\":$2}" http://127.0.0.1:9945; echo; }
R=results-price.txt; : > $R
pkill -9 -f asb-normal; sleep 3; (nohup ./alice/run-rpc.sh >/dev/null 2>&1 &); sleep 50
echo "after restart: $(r get_fixed_price '[]')" >> $R
# old max price 0.0001 < new 0.00012 -> must refuse
MAX_PRICE=0.0001 newbuy lowmax "" 0.0012
waitfor bob/lowmax.out "above --max-price\|Accepting the seller" 300; sleep 5; pkill -9 -f "debug/cairnport-swap "
echo "LOWMAX $(strip bob/lowmax.out | grep -oE "above --max-price|Accepting the seller's offer|Swap setup completed" | sort -u | tr '\n' ';')" >> $R
MAX_PRICE=0.00013 newbuy newmax "" 0.0012
waitfor bob/newmax.out "Swap completed\|^Error" 900
echo "NEWMAX $(outcome bob/newmax.out) $(strip bob/newmax.out | grep -oE 'rate=[0-9.]+ BTC' | tail -1)" >> $R
H=$(printf 'b%.0s' $(seq 64)); echo "reset: $(r set_fixed_price "[10000,\"$H\",2]")" >> $R
echo done >> $R
