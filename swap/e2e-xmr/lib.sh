# helpers for e2e scenarios
E=/home/claude/swap/e2e-xmr
btc(){ /home/claude/swap/btc/cli.sh "$@"; }
strip(){ sed 's/\x1b\[[0-9;]*m//g' "$1"; }
bobmsgs(){ strip "$1" | grep -E "Z +(INFO|WARN|ERROR)" | grep -oE "[a-z_/-]+\.rs:[0-9]+: .*" | grep -v "fee rate\|Falling\|mempool" ; }
waitfor(){ # file pattern timeout
  local i=0; while ! strip "$1" | grep -q "$2"; do sleep 2; i=$((i+2)); [ $i -ge $3 ] && { echo "TIMEOUT waiting for $2"; return 1; }; done; echo "seen: $2"; }
bob_deposit_addr(){ strip "$1" | grep -oE "internal_wallet_address=bcrt1[a-z0-9]+" | tail -1 | cut -d= -f2; }
asb_restart(){ pkill -9 -f "asb-xmr"; sleep 3; (ASB_BIN=${1:-$E/asb-xmr} nohup ./alice/run-rpc.sh >/dev/null 2>&1 &); sleep 45; }
newbuy(){ OUT=bob/$1.out; (cd bob && nohup ./run.sh $2 > $1.out 2>&1 &); waitfor $OUT "internal_wallet_address" 120 >/dev/null; btc -rpcwallet=miner sendtoaddress $(bob_deposit_addr $OUT) ${3:-0.0012} >/dev/null; }
sid(){ strip $1 | grep -oE "Starting new swap swap_id=[0-9a-f-]+" | head -1 | cut -d= -f2; }
mine(){ for i in $(seq 1 $(( $1 / 10 ))); do btc -rpcwallet=miner -generate 10 >/dev/null; sleep 4; done; }
resume(){ (nohup bob/resume.sh $1 > $2 2>&1 &); }
outcome(){ strip $1 | grep -oE "state=btc is refunded|state=xmr is redeemed|Swap completed after resuming swap_id=[0-9a-f-]+ state=[a-z ]+|You have been punished|cooperatively redeem|Monero lock transaction is invalid" | sort -u | tr '\n' ';'; }
xmrbal(){ curl -s http://127.0.0.1:58090/json_rpc -d '{"jsonrpc":"2.0","id":0,"method":"open_wallet","params":{"filename":"'$1'"}}' >/dev/null; curl -s http://127.0.0.1:58090/json_rpc -d '{"jsonrpc":"2.0","id":0,"method":"refresh"}' >/dev/null; curl -s http://127.0.0.1:58090/json_rpc -d '{"jsonrpc":"2.0","id":0,"method":"get_balance"}' | python3 -c "import json,sys;print(json.load(sys.stdin)['result']['balance']/1e12)"; }
