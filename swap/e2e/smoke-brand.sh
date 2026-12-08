#!/bin/bash
# After the Cairnport rename: one happy-path swap with the renamed binaries + new protocol IDs.
cd /home/claude/swap/e2e; . ./lib.sh
eval "$(sed -n '5,10p' scenarios.sh)"
pkill -9 -f "asb-normal|asb-attack"; sleep 3
cp ../cps/target/debug/cairnport-swap-seller asb-normal
asb_restart
newbuy brand1
waitfor bob/brand1.out "Swap completed\|^Error" 900
echo "BRAND1 $(outcome bob/brand1.out)" > results-brand.txt
strip alice/asb.out | grep -oE 'cairnport-swap/[0-9.]+ \(cairnport-vey-btc-testnet\)' | head -1 >> results-brand.txt
