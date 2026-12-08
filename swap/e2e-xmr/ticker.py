"""Advance both private test chains: 1 BTC block + 1 Monero regtest block every TICK seconds."""
import os, time, subprocess, json, urllib.request
TICK = float(os.environ.get("TICK", "20"))
MINER = open("/home/claude/swap/xmr/rt/miner-address.txt").read().strip()
def xmr(method, params):
    req = urllib.request.Request("http://127.0.0.1:58081/json_rpc", json.dumps({"jsonrpc":"2.0","id":0,"method":method,"params":params}).encode())
    return json.load(urllib.request.urlopen(req, timeout=30))["result"]
while True:
    if os.path.exists("/home/claude/swap/e2e-xmr/ticker.pause"):
        time.sleep(1); continue
    subprocess.run(["/home/claude/swap/btc/cli.sh", "-rpcwallet=miner", "-generate", "1"], capture_output=True)
    r = xmr("generateblocks", {"amount_of_blocks": 1, "wallet_address": MINER})
    print(time.strftime("%H:%M:%S"), "xmr", r["height"], flush=True)
    time.sleep(TICK)
