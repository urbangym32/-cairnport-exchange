"""Minimal JSON-RPC helpers for the isolated Veylorah testnet (stdlib only).

Secrets rule: wallet passwords come from the WALLET_PASSWORD environment
variable (generated per run by scripts/testnet.sh and never written to Git or
logs). Seeds, keys and multisig blobs are never printed; only their lengths
and hashes appear in results.
"""
import hashlib
import json
import os
import time
import urllib.request

NODE = "http://172.31.250.10:48081"
NODE_B = "http://172.31.250.11:48081"
WALLETS = {
    "buyer": "http://172.31.250.21:48090",
    "seller": "http://172.31.250.22:48090",
    "arbitrator": "http://172.31.250.23:48090",
    "miner": "http://172.31.250.24:48090",
}
ATOMIC = 10 ** 12
PASSWORD = os.environ.get("WALLET_PASSWORD", "")


def _password():
    if not PASSWORD:
        raise SystemExit("WALLET_PASSWORD is not set; refusing to create or open wallets without a password")
    return PASSWORD


class RpcError(Exception):
    def __init__(self, method, error):
        self.method = method
        self.error = error
        super().__init__(f"{method}: {error.get('code')} {error.get('message')}")


def _post(url, payload, timeout=600):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    # The test network has no proxy and no route out; never use one.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def call(url, method, params=None, timeout=600):
    out = _post(url + "/json_rpc", {"jsonrpc": "2.0", "id": "0", "method": method,
                                    "params": params or {}}, timeout)
    if "error" in out:
        raise RpcError(method, out["error"])
    return out["result"]


def other(url, path, params=None, timeout=600):
    return _post(url + "/" + path, params or {}, timeout)


def daemon(method, params=None, url=NODE):
    return call(url, method, params)


def w(name, method, params=None, timeout=600):
    return call(WALLETS[name], method, params, timeout)


_open = {}
ON_OPEN = []          # callbacks(name, wallet) run after a wallet is opened from disk


def use(name, wallet):
    """Open `wallet` on participant `name`'s wallet-rpc if it is not already open."""
    if _open.get(name) == wallet:
        return
    try:
        w(name, "close_wallet")
    except RpcError:
        pass
    w(name, "open_wallet", {"filename": wallet, "password": _password()})
    _open[name] = wallet
    for cb in ON_OPEN:
        cb(name, wallet)


def create(name, wallet):
    try:
        w(name, "close_wallet")
    except RpcError:
        pass
    w(name, "create_wallet", {"filename": wallet, "password": _password(), "language": "English"})
    _open[name] = wallet


def forget(name):
    _open.pop(name, None)


def height():
    return daemon("get_info")["height"]


def wait_height(target, timeout=1800):
    start = time.time()
    while height() < target:
        if time.time() - start > timeout:
            raise TimeoutError(f"height {height()} < {target}")
        time.sleep(2)


def mine_blocks(n, address, threads=2):
    """Mine n blocks on node A to `address`, then stop mining."""
    target = height() + n
    other(NODE, "stop_mining")      # a run killed mid-mine can leave the miner on ("Already mining")
    r = other(NODE, "start_mining", {"miner_address": address, "threads_count": threads,
                                     "do_background_mining": False, "ignore_battery": True})
    if r.get("status") != "OK":
        raise RuntimeError(f"start_mining: {r}")
    try:
        wait_height(target)
    finally:
        other(NODE, "stop_mining")
    return height()


def fingerprint(blob):
    """Non-reversible reference for a secret-bearing blob: length + short hash."""
    return f"len={len(blob)} sha256={hashlib.sha256(blob.encode()).hexdigest()[:12]}"


def vey(atomic):
    return f"{atomic / ATOMIC:.12f}"


def pool_size(url):
    return len(other(url, "get_transaction_pool").get("transactions", []) or [])


def settle(miner_address, confirmations=11, timeout=900):
    """Mine until both nodes' pools (including Dandelion++ stem txs, visible on
    unrestricted RPC) are empty, then mine `confirmations` more blocks.
    Run 2 showed that a fixed 11-block mine can finish before a stem-phase
    transaction is fluffed and mined."""
    start = time.time()
    while pool_size(NODE) or pool_size(NODE_B):
        if time.time() - start > timeout:
            raise TimeoutError("transactions never left the pool")
        mine_blocks(1, miner_address)
        time.sleep(1)
    return mine_blocks(confirmations, miner_address)
