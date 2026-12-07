"""Fixture for the forged FCMP++ multisig set tests (review 4 M-3). Isolated QA testnet, loopback only.
Builds a fresh 2-of-3 escrow on three wallet-rpcs (ports 38490-38492), funds it from the miner wallet (38390), and
produces two complete payout sets A and B (seller proposes, buyer co-signs, seller completes; neither submitted).
Writes the wallet dir, set hexes and expected tx hashes for the cairnport_txkey_tests gtest (CAIRNPORT_FCMP_SET_DIR).
Usage: python3 forged_set_fixture.py OUT_DIR"""
import json, os, sys, time, urllib.request
OUT = sys.argv[1]
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def call(port, method, params=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/json_rpc", json.dumps({"jsonrpc": "2.0", "id": 0, "method": method, "params": params or {}}).encode(), {"Content-Type": "application/json"})
    r = json.load(NO_PROXY.open(req, timeout=600))
    if "error" in r: raise RuntimeError(f"{method}@{port}: {r['error']}")
    return r["result"]
def daemon(path, params=None):
    req = urllib.request.Request(f"http://127.0.0.1:38081/{path}", json.dumps(params or {}).encode(), {"Content-Type": "application/json"})
    return json.load(NO_PROXY.open(req, timeout=600))
def height(): return call(38081, "get_info")["height"]
def mine(n):
    h = height(); daemon("start_mining", {"miner_address": open("/home/claude/p5/miner.addr").read().strip(), "threads_count": 2, "do_background_mining": False, "ignore_battery": True})
    while height() < h + n: time.sleep(2)
    daemon("stop_mining")
M, BU, SE, AR = 38390, 38490, 38491, 38492
P = [BU, SE, AR]
tag = str(int(time.time()))
for p, n in zip(P, ["buyer", "seller", "arb"]):
    call(p, "create_wallet", {"filename": n + tag, "language": "English", "password": ""})
prep = {p: call(p, "prepare_multisig", {"enable_multisig_experimental": True})["multisig_info"] for p in P}
rnd = {p: call(p, "make_multisig", {"multisig_info": [prep[q] for q in P], "threshold": 2, "password": ""})["multisig_info"] for p in P}
addr = None
for _ in range(4):
    nxt = {}
    for p in P:
        res = call(p, "exchange_multisig_keys", {"multisig_info": [rnd[q] for q in P if q != p], "password": ""})
        nxt[p] = res.get("multisig_info", ""); addr = res.get("address") or addr
    if all(call(p, "is_multisig")["ready"] for p in P): break
    rnd = nxt
call(M, "refresh")
dep = call(M, "transfer", {"destinations": [{"address": addr, "amount": 5 * 10**12}]})
mine(12)
for p in P: call(p, "refresh")
for _ in range(2):
    info = {p: call(p, "export_multisig_info")["info"] for p in P}
    for p in P: call(p, "import_multisig_info", {"info": [info[q] for q in P if q != p]})
dest = call(M, "get_address")["address"]
sets = {}
for name, amt in (("A", 3 * 10**12), ("B", 2 * 10**12)):
    m1 = call(SE, "transfer", {"destinations": [{"address": dest, "amount": amt}], "do_not_relay": True})
    m2 = call(BU, "sign_multisig", {"tx_data_hex": m1["multisig_txset"]})
    m3 = call(SE, "sign_multisig", {"tx_data_hex": m2["tx_data_hex"]})
    sets[name] = {"hex": m3["tx_data_hex"], "tx_hash": (m3.get("tx_hash_list") or [None])[0]}
    d = call(BU, "describe_transfer", {"multisig_txset": m3["tx_data_hex"]})
    sets[name]["buyer_describe_hash"] = d["desc"][0].get("tx_hash")
for p in P: call(p, "store")
os.makedirs(OUT, exist_ok=True)
for name, v in sets.items():
    open(os.path.join(OUT, f"set{name}.hex"), "w").write(v["hex"])
json.dump({"wallet": f"buyer{tag}", "wallet_dir": "/home/claude/p5/fx/w0", "deposit": dep["tx_hash"],
           "sets": {k: {kk: vv for kk, vv in v.items() if kk != "hex"} for k, v in sets.items()}}, open(os.path.join(OUT, "fixture.json"), "w"), indent=1)
print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "hex"} for k, v in sets.items()}, indent=1))
