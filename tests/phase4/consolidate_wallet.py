#!/usr/bin/env python3
"""Harness step (isolated testnet): consolidate a trader's main Haveno wallet into a few large outputs.

Why: s10c (480 VEY) was refused in the 0033 full suite because the maker's wallet held ~100 small outputs, so its
deposit needed 49 kB and a fee above the 0.05 VEY cap. The cap is kept; this gives the wallet suitable inputs.
Stops the node, opens its main wallet with a private wallet-rpc, sweeps everything to its own primary address
split into a few outputs, waits for them to unlock, and starts the node again. Nothing prints keys or seeds.

usage: consolidate_wallet.py bob [outputs]
"""
import json
import sys
import time

import hv
from fix_spent_flags import PORTS, rpc


def consolidate(node, outputs=4):
    port = PORTS[node]
    wdir = f"/home/vey/haveno/{node}/vey_testnet/wallet"
    hv.node_cmd("stop", node)
    try:  # wait for the node to exit (a wallet still open makes open_wallet fail)
        hv.wait(lambda: not hv.hexec(f"pgrep -f '[a]ppDataDir=/home/vey/haveno/{node} ' || true").strip(), f"{node} stopped", timeout=600, every=3)
    except TimeoutError:
        pass
    hv.node_cmd("kill", node)
    time.sleep(3)
    hv.hexec(f"nohup /home/vey/haveno/{node}/monero-wallet-rpc --testnet --rpc-bind-ip 127.0.0.1 --rpc-bind-port {port} "
             f"--disable-rpc-login --wallet-dir {wdir} --daemon-address http://172.31.250.10:48081 --trusted-daemon --non-interactive "
             f"--log-file /tmp/consolidate-{node}.log >/dev/null 2>&1 &")
    for _ in range(60):
        try:
            rpc(port, "get_version", timeout=5)
            break
        except Exception:
            time.sleep(2)
    rpc(port, "open_wallet", {"filename": "haveno_XMR", "password": "password"})
    rpc(port, "refresh", timeout=1800)
    n_before = len(rpc(port, "incoming_transfers", {"transfer_type": "available"}).get("transfers", []))
    addr = rpc(port, "get_address")["address"]
    r = rpc(port, "sweep_all", {"address": addr, "account_index": 0, "subaddr_indices_all": True, "outputs": outputs, "priority": 1}, timeout=1800)  # Haveno spreads funds over subaddresses
    txs = r.get("tx_hash_list", [])
    hv.mine(12)
    for _ in range(60):
        rpc(port, "refresh", timeout=600)
        bal = rpc(port, "get_balance")
        if bal["unlocked_balance"] >= bal["balance"] * 0.99:
            break
        hv.mine(2)
        time.sleep(5)
    n_after = len(rpc(port, "incoming_transfers", {"transfer_type": "available"}).get("transfers", []))
    rpc(port, "store")
    rpc(port, "close_wallet")
    hv.hexec(f"pkill -f '[r]pc-bind-port {port} ' || true")
    time.sleep(3)
    res = {"node": node, "available_outputs_before": n_before, "available_outputs_after": n_after, "sweep_txs": len(txs),
           "balance": bal["balance"] / hv.ATOMIC, "fees": sum(r.get("fee_list", [])) / hv.ATOMIC}
    hv.log("harness", f"main wallet consolidated into large outputs ({node})", n_after < n_before, res,
           note="s10c: suitable inputs for a large trade under the unchanged 0.05 VEY fee cap")
    hv.node_cmd("start", node)
    hv.Node(node).ready(timeout=900)
    return res


if __name__ == "__main__":
    print(json.dumps(consolidate(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 4)), flush=True)
