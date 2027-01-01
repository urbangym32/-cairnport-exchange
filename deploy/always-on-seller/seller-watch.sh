#!/bin/bash
# Every 5 minutes: (1) once Bitcoin node 1 has finished its first sync, copy its chain to node 2 and start that;
# (2) restart Tor (and with it the app) when the seller's own onion has not answered for 4 checks, at most once an hour.
set -Eeuo pipefail
D=/var/lib/cpnodes
cli() { curl -fsS -m 60 -u "cairnport:$(cat /etc/cairnport/btc-rpc-password)" -H 'content-type: application/json' -d "{\"method\":\"$2\",\"params\":[]}" "http://127.0.0.1:$1/"; }

if [ ! -e $D/.btc-ready ]; then
    if [ ! -e $D/btc1/.synced ] && cli 8332 getblockchaininfo 2>/dev/null | python3 -I -c 'import json,sys; r=json.load(sys.stdin)["result"]; sys.exit(not(not r["initialblockdownload"] and r["blocks"]==r["headers"] and r["blocks"]>0))' 2>/dev/null; then touch $D/btc1/.synced; fi
    if [ -e $D/btc1/.synced ]; then
        echo "Bitcoin node 1 is synced: copying its chain to node 2"
        systemctl stop cp-btc1 cp-btc2
        echo 'EXTRA=' > $D/btc1.env
        sub=$(sed -n 's/^chain=//p' $D/btc1/bitcoin.conf); [ "$sub" = main ] && sub=.
        install -d -m 700 -o cpnodes -g cpnodes "$D/btc2/$sub"
        ok=1; for x in blocks chainstate; do rsync -a --delete "$D/btc1/$sub/$x/" "$D/btc2/$sub/$x/" || ok=0; done
        systemctl start cp-btc1
        [ $ok = 1 ] || { echo "copy failed, trying again in 5 minutes"; exit 1; }
        systemctl enable -q cp-btc2; systemctl start cp-btc2
        touch $D/.btc-ready
        echo "Both Bitcoin nodes run"
    fi
fi

# a stopped Tor stops the app with it; bring both back
if systemctl is-enabled -q cairnport-seller && [ "$(systemctl is-active cairnport-seller)" = inactive ]; then systemctl start tor@default cairnport-seller; fi

H=$(grep -oE '[a-z2-7]{56}\.onion' /var/lib/cpseller/app/cairnport-arbitrator-identity-VEY_MAINNET.txt 2>/dev/null | head -n1 || true)   # the app writes its own address there
[ -n "$H" ] && systemctl is-active -q cairnport-seller || exit 0
started=$(date -d "$(systemctl show -p ActiveEnterTimestamp --value cairnport-seller)" +%s)
[ $(( $(date +%s) - started )) -gt 900 ] || exit 0
S=/run/cairnport-seller-onion-fails
if python3 -I /usr/local/lib/cairnport/cpseller.py onion-check "$H" 9990; then rm -f $S; exit 0; fi
n=$(( $(cat $S 2>/dev/null || echo 0) + 1 )); echo $n > $S
last=$(stat -c %Y /run/cairnport-seller-onion-restart 2>/dev/null || echo 0)
if [ $n -ge 4 ] && [ $(( $(date +%s) - last )) -gt 3600 ]; then
    echo "own onion unreachable for $n checks: restarting Tor and the app"
    touch /run/cairnport-seller-onion-restart; rm -f $S
    systemctl restart tor@default   # restarts the app too (PartOf)
    systemctl start cairnport-seller
fi
