#!/usr/bin/env bash
# Brings the whole crypto payments test network back after the machine restarted: VEY nodes, Bitcoin (2 nodes),
# Monero (2 nodes, regtest chain is lost: wallets rescanned and refunded), Monero wallets with login, the test price
# feed, then the Haveno nodes. P5_JARS picks the Haveno build.
set -u
cd "$(dirname "$0")"
export P5_DATA=${P5_DATA:-/home/claude/crypto1/haveno} P5_SECRETS=${P5_SECRETS:-/home/claude/crypto1/secrets/witness}
bash stack2.sh stop >/dev/null 2>&1
pkill -f "/home/claude/crypto1/haveno/.*/monero-wallet-rpc"
pgrep -f "veylorahd.*38081" >/dev/null || bash vey-nodes.sh
pgrep -f bitcoind >/dev/null || { bash chains.sh start; sleep 10; bash chains.sh btc2; }
bash chains.sh xmr2; sleep 5
bash chains.sh xmrwallets; sleep 25
python3 -I -c "
import sys,os;sys.path.insert(0,os.getcwd())
import paychains
for w in ('alice','bob','bobview','bobview2','arbcheck'):
    try: paychains.xmrw(w,'rescan_blockchain')
    except Exception as e: print(w,e)
h=paychains.xmrd('get_info')['height']
print('monero height',h)
"
python3 -I stage3.py fund
pgrep -f fakeprices.py >/dev/null || (nohup python3 -I fakeprices.py "${PRICES_FILE:-/home/claude/crypto1/prices.json}" > /home/claude/crypto1/fakeprices.log 2>&1 &)
bash stack2.sh start
echo restarted
