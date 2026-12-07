"""Mine N blocks to the miner wallet (isolated testnet only). Usage: mine.py N"""
import sys
sys.path.insert(0, "/tests")
import vey
vey.use("miner", "main")
addr = vey.w("miner", "get_address")["address"]
vey.mine_blocks(int(sys.argv[1]), addr)
print("height", vey.height())
