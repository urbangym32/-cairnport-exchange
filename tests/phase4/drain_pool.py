#!/usr/bin/env python3
"""Harness: mine on node A until both pools are empty (or 60 blocks), so the next test starts without a backlog."""
import chain
import vey
for i in range(60):
    n = [len(vey.other(u, "get_transaction_pool", {}).get("transactions", []) or []) for u in (vey.NODE, vey.NODE_B)]
    print("pool sizes", n, flush=True)
    if max(n) == 0:
        break
    chain.mine_on(vey.NODE, 1)
