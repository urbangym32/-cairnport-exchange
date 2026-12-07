#!/usr/bin/env python3
"""Harness (isolated testnet): after a reorganisation deeper than 100 blocks a harness wallet stops with "reorg exceeds
maximum allowed depth". Do the operator step from docs/TESTNET.md: hard rescan, store, close and reopen.
Usage: rescan_wallet.py NAME WALLET (for example: miner main). Prints only status, never keys or seeds."""
import json
import sys

import vey

name, wallet = sys.argv[1], sys.argv[2]
out = {"wallet": f"{name}/{wallet}"}
try:
    vey.use(name, wallet)
except Exception as e:  # the open itself refreshes and can throw on the deep reorg
    out["open_error"] = str(e)[:160]
try:
    vey.w(name, "refresh")
    out["refresh"] = "followed"
except vey.RpcError as e:
    if "reorg exceeds maximum allowed depth" not in str(e):
        raise
    out["refresh"] = "refused"
    vey.w(name, "rescan_blockchain", {"hard": True}, timeout=1800)
    vey.w(name, "store")
    vey.w(name, "close_wallet")
    vey._open.pop(name, None)
    vey.use(name, wallet)
out["height"] = vey.w(name, "get_height").get("height")
print(json.dumps(out))
