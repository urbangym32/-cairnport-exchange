#!/bin/bash
# Buyer progress feed (CAIRNPORT_EVENTS_FILE) on one happy-path swap; seller already running with RPC.
cd /home/claude/swap/e2e; . ./lib.sh
eval "$(sed -n '6,10p' scenarios.sh)"
export CAIRNPORT_EVENTS_FILE=/home/claude/swap/e2e/bob/events1.jsonl; rm -f $CAIRNPORT_EVENTS_FILE
newbuy ev1
waitfor bob/ev1.out "Swap completed\|^Error" 900
echo "EV1 $(outcome bob/ev1.out)" > results-events.txt
