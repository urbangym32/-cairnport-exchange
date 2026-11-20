#!/usr/bin/env python3
"""Harness repair (isolated testnet): re-sync the spent flags of the traders' main Haveno wallets with the chain.

Why: the s16 reorg runs leave a recovery spend in the pools that conflicts with a late deposit mined on the new chain.
When such a pool transaction is flushed, wallet2 drops it as failed and marks its inputs unspent again, although the
deposit spent them on chain. Haveno then picks such an output for a reserve tx and the arbitrator's daemon refuses it
as a double spend (s16 fee0030c runs). This stops the node, opens its main wallet with a private wallet-rpc flagged
--trusted-daemon (the isolated testnet daemon), runs rescan_spent, stores, and starts the node again. A copy of the
wallet is kept in wallet/backup-fixspent-<time>. Nothing prints keys, seeds or passwords.

usage: fix_spent_flags.py alice [bob ...]
"""
import json
import sys
import time

import hv

PORTS = {"alice": 38191, "bob": 38192}


def rpc(port, method, params=None, timeout=900):
    body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method, "params": params or {}})
    out = hv.hexec(f"curl -s -m {timeout} http://127.0.0.1:{port}/json_rpc -H 'Content-Type: application/json' -d '{body}'")
    d = json.loads(out)
    if "error" in d:
        raise RuntimeError(f"{method}: {d['error'].get('message')}")
    return d["result"]


def fix(node):
    port = PORTS[node]
    wdir = f"/home/vey/haveno/{node}/vey_testnet/wallet"
    hv.node_cmd("stop", node)
    try:  # wait for the node to exit (a wallet still open makes open_wallet fail)
        hv.wait(lambda: not hv.hexec(f"pgrep -f '[a]ppDataDir=/home/vey/haveno/{node} ' || true").strip(), f"{node} stopped", timeout=600, every=3)
    except TimeoutError:
        pass
    hv.node_cmd("kill", node)
    time.sleep(3)
    stamp = time.strftime("%H%M%S")
    hv.hexec(f"mkdir -p {wdir}/backup-fixspent-{stamp} && cp {wdir}/haveno_XMR {wdir}/haveno_XMR.keys {wdir}/backup-fixspent-{stamp}/")
    hv.hexec(f"nohup /home/vey/haveno/{node}/monero-wallet-rpc --testnet --rpc-bind-ip 127.0.0.1 --rpc-bind-port {port} "
             f"--disable-rpc-login --wallet-dir {wdir} --daemon-address http://172.31.250.10:48081 --trusted-daemon --non-interactive "
             f"--log-file /tmp/fixspent-{node}.log >/dev/null 2>&1 &")
    for _ in range(60):
        try:
            rpc(port, "get_version", timeout=5)
            break
        except Exception:
            time.sleep(2)
    rpc(port, "open_wallet", {"filename": "haveno_XMR", "password": "password"})
    rpc(port, "refresh", timeout=1800)
    before = rpc(port, "get_balance")
    n_before = len(rpc(port, "incoming_transfers", {"transfer_type": "available"}).get("transfers", []))
    rpc(port, "rescan_spent", timeout=1800)
    after = rpc(port, "get_balance")
    n_after = len(rpc(port, "incoming_transfers", {"transfer_type": "available"}).get("transfers", []))
    rpc(port, "store")
    rpc(port, "close_wallet")
    hv.hexec(f"pkill -f '[r]pc-bind-port {port} ' || true")
    time.sleep(3)
    res = {"node": node, "backup": f"backup-fixspent-{stamp}", "balance_before": before["balance"], "balance_after": after["balance"],
           "available_outputs_before": n_before, "available_outputs_after": n_after}
    hv.log("harness", f"main wallet spent flags re-synced with the chain ({node})", True, res,
           note="harness repair after flushed conflicting pool txs left outputs wrongly marked unspent (see fix_spent_flags.py)")
    hv.node_cmd("start", node)
    hv.Node(node).ready(timeout=900)
    return res


if __name__ == "__main__":
    for n in sys.argv[1:]:
        print(json.dumps(fix(n)), flush=True)
