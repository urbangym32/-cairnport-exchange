"""Advance both private test chains: 1 BTC block + 1 VEY block every TICK seconds."""
import sys, os, time, subprocess
sys.path.insert(0, "/home/claude/swap/poc")
from rpc import other
TICK = float(os.environ.get("TICK", "20"))
VEY_MINER = open("/home/claude/swap/e2e/vey-miner-address.txt").read().strip()
def h(): return other(48081, "get_height")["height"]
while True:
    if os.path.exists("/home/claude/swap/e2e/ticker.pause"):
        time.sleep(1); continue
    subprocess.run(["/home/claude/swap/btc/cli.sh", "-rpcwallet=miner", "-generate", "1"], capture_output=True)
    t = h() + 1
    other(48081, "start_mining", {"miner_address": VEY_MINER, "threads_count": 1, "do_background_mining": False, "ignore_battery": True})
    while h() < t: time.sleep(0.2)
    other(48081, "stop_mining")
    print(time.strftime("%H:%M:%S"), "vey", h(), flush=True)
    time.sleep(TICK)
