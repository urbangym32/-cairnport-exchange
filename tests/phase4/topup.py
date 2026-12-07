#!/usr/bin/env python3
"""Test funding (isolated testnet): if a Haveno node's available balance is below MIN VEY, the test miner sends it two
outputs of EACH VEY (two outputs, so a large trade has suitable inputs). Usage: topup.py NODE MIN EACH [FROM_NODE]
With FROM_NODE (another Haveno test node, e.g. alice), the funds come from that node's Haveno wallet instead of the
test miner (used when the miner wallet is unavailable, e.g. while it refreshes after the deep-reorg test)."""
import json
import sys

import hv
import vey

node, need, each = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
n = hv.Node(node)
have = int(n.balances().available_balance) / hv.ATOMIC
out = {"node": node, "available_before": have}
if have < need:
    if len(sys.argv) > 4:
        src = hv.Node(sys.argv[4])
        dest = hv.pb.XmrDestination(address=n.address(), amount=str(int(each * hv.ATOMIC)))
        tx = src.call("wallets", "CreateXmrTx", hv.pb.CreateXmrTxRequest(destinations=[dest, dest]), timeout=600).tx
        out["tx"] = src.call("wallets", "RelayXmrTxs", hv.pb.RelayXmrTxsRequest(metadatas=[tx.metadata]), timeout=600).hashes[0]
        out["from"] = sys.argv[4]
    else:
        vey.use("miner", "main")
        vey.w("miner", "refresh")
        r = vey.w("miner", "transfer", {"destinations": [{"address": n.address(), "amount": int(each * vey.ATOMIC)}] * 2, "priority": 0})
        out["tx"] = r.get("tx_hash")
    hv.mine(12)
    hv.wait(lambda: int(n.balances().available_balance) / hv.ATOMIC >= have + 2 * each - 1, "funds available", timeout=900, every=10, mine_each=1)
    out["available_after"] = int(n.balances().available_balance) / hv.ATOMIC
print(json.dumps(out))
