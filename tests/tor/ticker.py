"""Advance both private test chains for the Tor tests: 1 BTC block + 1 VEY block every TICK seconds (loopback only)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chainlib import btc, vey_mine
W = os.environ.get("TORTEST", "/home/claude/torswap")
TICK = float(os.environ.get("TICK", "20"))
MINER = open(f"{W}/vey-miner.txt").read().strip()
while True:
    if not os.path.exists(f"{W}/ticker.pause"):
        btc("-rpcwallet=miner", "-generate", "1")
        vey_mine(1, MINER)
    time.sleep(TICK)
