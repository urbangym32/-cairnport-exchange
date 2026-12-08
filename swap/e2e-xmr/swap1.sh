#!/bin/bash
# First BTC -> XMR swap on Monero regtest + Bitcoin regtest.
cd /home/claude/swap/e2e-xmr; . ./lib.sh
R=results.txt; echo "run $(date -u +%FT%TZ)" >> $R
B0=$(xmrbal bob)
newbuy x1 "" 0.0012
waitfor bob/x1.out "Swap completed\|^Error:" 900
sleep 30
echo "X1 happy $(outcome bob/x1.out) bob_xmr_before=$B0 after=$(xmrbal bob)" >> $R
