# helpers for e2e scenarios
E=/home/claude/swap/e2e
btc(){ /home/claude/swap/btc/cli.sh "$@"; }
strip(){ sed 's/\x1b\[[0-9;]*m//g' "$1"; }
bobmsgs(){ strip "$1" | grep -E "Z +(INFO|WARN|ERROR)" | grep -oE "[a-z_/-]+\.rs:[0-9]+: .*" | grep -v "fee rate\|Falling\|mempool" ; }
waitfor(){ # file pattern timeout
  local i=0; while ! strip "$1" | grep -q "$2"; do sleep 2; i=$((i+2)); [ $i -ge $3 ] && { echo "TIMEOUT waiting for $2"; return 1; }; done; echo "seen: $2"; }
bob_deposit_addr(){ strip "$1" | grep -oE "internal_wallet_address=bcrt1[a-z0-9]+" | tail -1 | cut -d= -f2; }
