"""Helpers for the Tor tests' private chains (loopback only: helpers never go through 198.51.100.10)."""
import json, subprocess, time, urllib.request

_NOPROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def vey_rpc(method, params=None, port=48090):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/json_rpc",
        data=json.dumps({"jsonrpc": "2.0", "id": 0, "method": method, "params": params or {}}).encode(),
        headers={"Content-Type": "application/json"})
    r = json.load(_NOPROXY.open(req, timeout=600))
    if "error" in r:
        raise RuntimeError(f"{method}: {r['error']}")
    return r["result"]


def vey_other(path, params=None, port=48081):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/{path}", data=json.dumps(params or {}).encode(),
        headers={"Content-Type": "application/json"})
    return json.load(_NOPROXY.open(req, timeout=600))


def vey_height():
    return vey_other("get_height")["height"]


def vey_mine(n, address):
    target = vey_height() + n
    vey_other("start_mining", {"miner_address": address, "threads_count": 1, "do_background_mining": False, "ignore_battery": True})
    while vey_height() < target:
        time.sleep(0.2)
    vey_other("stop_mining")


def btc(*args):
    return subprocess.run(["docker", "exec", "cp-bitcoind", "/opt/bitcoin-28.1/bin/bitcoin-cli", "-regtest",
                           "-rpcuser=cp", "-rpcpassword=cp", "-rpcport=18443", *args],
                          capture_output=True, text=True, check=True).stdout.strip()
