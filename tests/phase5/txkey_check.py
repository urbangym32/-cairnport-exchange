"""Phase 5 wallet fix check: FCMP++ (Carrot) sender tx keys (isolated QA testnet, loopback only).

The sender pays a fresh receiver wallet with 1 destination (2 outputs, shared D_e) and with 2 destinations
(3 outputs, one D_e per output, one of them a subaddress). check_tx_key must report exactly what the receiver
wallet sees for the genuine keys, in both key-list forms wallets print, and must never report more than that
for forged, swapped, borrowed or miscounted keys. Legacy-style tx proofs must be refused with a clear message.
Usage: python3 txkey_check.py SENDER_PORT RECEIVER_PORT OUT_JSON
"""
import json, os, sys, time, urllib.request

S, R, OUT = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(port, method, params=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/json_rpc",
                                 json.dumps({"jsonrpc": "2.0", "id": 0, "method": method, "params": params or {}}).encode(),
                                 {"Content-Type": "application/json"})
    r = json.load(NO_PROXY.open(req, timeout=600))
    if "error" in r:
        raise RuntimeError(r["error"].get("message"))
    return r["result"]


def daemon(path, params=None):
    req = urllib.request.Request(f"http://127.0.0.1:38081/{path}", json.dumps(params or {}).encode(), {"Content-Type": "application/json"})
    return json.load(NO_PROXY.open(req, timeout=600))


def height():
    return call(38081, "get_info")["height"]


MINER = open("/home/claude/p5/miner.addr").read().strip()


def mine(n):
    h = height()
    daemon("start_mining", {"miner_address": MINER, "threads_count": 2, "do_background_mining": False, "ignore_battery": True})
    while height() < h + n:
        time.sleep(1)
    daemon("stop_mining")


def rand_key():
    b = bytearray(os.urandom(32))
    b[31] &= 0x0f  # below the group order
    return b.hex()


def check(txid, key, address):
    try:
        r = call(S, "check_tx_key", {"txid": txid, "tx_key": key, "address": address})
        return {"received": r["received"]}
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:160]}


results, failures = [], []


def record(name, got, expect_received=None, max_received=None, expect_error=None):
    ok = True
    if expect_received is not None:
        ok = got.get("received") == expect_received
    if max_received is not None:
        ok = "error" in got or got.get("received", 0) <= max_received
    if expect_error is not None:
        ok = expect_error in got.get("error", "")
    results.append({"case": name, "result": got, "pass": ok})
    if not ok:
        failures.append(name)
    print(("PASS " if ok else "FAIL ") + name, got)


call(S, "open_wallet", {"filename": "miner", "password": ""})
call(S, "refresh")
tag = str(int(time.time()))
call(R, "create_wallet", {"filename": "recv" + tag, "language": "English", "password": ""})
r_main = call(R, "get_address")["address"]
r_sub = call(R, "create_address", {"account_index": 0})["address"]
other = call(S, "get_address")["address"]  # an address that got no external payment

A1, A2, A3 = 1_000_000_000_000, 1_500_000_000_000, 700_000_000_000
t1 = call(S, "transfer", {"destinations": [{"address": r_main, "amount": A1}], "get_tx_key": True})
t2 = call(S, "transfer", {"destinations": [{"address": r_main, "amount": A2}, {"address": r_sub, "amount": A3}], "get_tx_key": True})
mine(3)
call(S, "refresh")
call(R, "refresh")

seen = {}
for t in call(R, "get_transfers", {"in": True})["in"]:
    seen.setdefault(t["txid"], {}).setdefault(t["subaddr_index"]["minor"], 0)
    seen[t["txid"]][t["subaddr_index"]["minor"]] += t["amount"]
tx1, tx2 = t1["tx_hash"], t2["tx_hash"]
info = {"tx1": tx1, "tx2": tx2, "receiver_sees": seen,
        "tx1_key_len": len(t1["tx_key"]) // 64, "tx2_key_len": len(t2["tx_key"]) // 64}
for txid in (tx1, tx2):
    tx = json.loads(daemon("get_transactions", {"txs_hashes": [txid], "decode_as_json": True})["txs"][0]["as_json"])
    info[txid] = {"rct_type": tx["rct_signatures"]["type"], "outputs": len(tx["vout"]),
                  "carrot": all("carrot_v1" in o["target"] for o in tx["vout"])}
print(json.dumps(info, indent=1))

k1 = t1["tx_key"]
k2_transfer = t2["tx_key"]
k2_stored = call(S, "get_tx_key", {"txid": tx2})["tx_key"]
k1_stored = call(S, "get_tx_key", {"txid": tx1})["tx_key"]
keys2 = [k2_transfer[i:i + 64] for i in range(0, len(k2_transfer), 64)]

# genuine keys
record("tx1 shared D_e, transfer key, main address", check(tx1, k1, r_main), expect_received=A1)
record("tx1 shared D_e, stored key (get_tx_key)", check(tx1, k1_stored, r_main), expect_received=A1)
record("tx2 per-output D_e, transfer key list, main address", check(tx2, k2_transfer, r_main), expect_received=A2)
record("tx2 per-output D_e, transfer key list, subaddress", check(tx2, k2_transfer, r_sub), expect_received=A3)
record("tx2 stored key list (null first, get_tx_key)", check(tx2, k2_stored, r_main), expect_received=A2)
record("tx2 stored key list, subaddress", check(tx2, k2_stored, r_sub), expect_received=A3)
record("tx1 address that got nothing", check(tx1, k1, other), expect_received=0)
record("tx2 address that got nothing", check(tx2, k2_transfer, other), expect_received=0)
record("receiver wallet agrees: tx1", {"received": sum(seen.get(tx1, {}).values())}, expect_received=A1)
record("receiver wallet agrees: tx2 main", {"received": seen.get(tx2, {}).get(0, 0)}, expect_received=A2)
record("receiver wallet agrees: tx2 subaddress", {"received": seen.get(tx2, {}).get(1, 0)}, expect_received=A3)

# forged / wrong keys: must never report a payment that is not there
record("tx1 random key", check(tx1, rand_key(), r_main), max_received=0)
record("tx2 random keys", check(tx2, "".join(rand_key() for _ in keys2), r_main), max_received=0)
record("tx2 keys rotated between outputs", check(tx2, "".join(keys2[1:] + keys2[:1]), r_main), max_received=0)
record("tx2 keys reversed", check(tx2, "".join(reversed(keys2)), r_sub), max_received=0)
record("tx1 key used on tx2 (one key for 3 outputs)", check(tx2, k1, r_main),
       expect_error="one per output")
record("tx2 keys used on tx1 (3 keys for a shared D_e)", check(tx1, k2_transfer, r_main),
       expect_error="exactly one tx key")
record("tx2 one key missing", check(tx2, "".join(keys2[:-1]), r_main), expect_error="one per output")
record("tx2 extra key", check(tx2, k2_transfer + rand_key(), r_main), expect_error="one per output")
record("tx2 non-null first key plus all keys", check(tx2, rand_key() + k2_transfer, r_main), expect_error="one per output")
for i in range(len(keys2)):
    forged = list(keys2)
    forged[i] = rand_key()
    record(f"tx2 key {i} replaced by a random key (main)", check(tx2, "".join(forged), r_main), max_received=A2)
    record(f"tx2 key {i} replaced by a random key (sub)", check(tx2, "".join(forged), r_sub), max_received=A3)
record("tx1 zero key", check(tx1, "00" * 32, r_main), max_received=0)

# opt-in provable self-payment (Haveno's offer reserve pays the maker's own subaddress)
own_sub = call(S, "create_address", {"account_index": 0})
own = own_sub["address"]
A4, A5 = 2_000_000_000_000, 100_000_000_000
t_plain = call(S, "transfer", {"destinations": [{"address": own, "amount": A4}, {"address": r_main, "amount": A5}], "get_tx_key": True})
t_prov = call(S, "transfer", {"destinations": [{"address": own, "amount": A4}, {"address": r_main, "amount": A5}], "get_tx_key": True,
                              "provable_self_payments": True})
mine(3)
call(S, "refresh")
record("self-payment without the option: own subaddress not provable", check(t_plain["tx_hash"], t_plain["tx_key"], own), expect_received=0)
record("self-payment with the option: own subaddress provable", check(t_prov["tx_hash"], t_prov["tx_key"], own), expect_received=A4)
record("self-payment with the option: external payee still provable", check(t_prov["tx_hash"], t_prov["tx_key"], r_main), expect_received=A5)
mine_in = [t for t in call(S, "incoming_transfers", {"transfer_type": "all", "subaddr_indices": [own_sub["address_index"]]}).get("transfers", [])
           if t["tx_hash"] == t_prov["tx_hash"]]
record("sender wallet owns its provable self-payment (spendable output, key image known)",
       {"received": sum(t["amount"] for t in mine_in if t.get("key_image"))}, expect_received=A4)
t_after = call(S, "transfer", {"destinations": [{"address": own, "amount": A4}, {"address": r_main, "amount": A5}], "get_tx_key": True})
mine(3)
record("option is per call: a plain transfer made after the provable one is a self-send again",
       check(t_after["tx_hash"], t_after["tx_key"], own), expect_received=0)

# legacy-style proofs are refused, not signed
for name, method, params in [
        ("get_tx_proof refused for FCMP++ tx", "get_tx_proof", {"txid": tx2, "address": r_main}),
        ("get_tx_proof refused for shared-D_e FCMP++ tx", "get_tx_proof", {"txid": tx1, "address": r_main}),
        ("check_tx_proof refused for FCMP++ tx", "check_tx_proof",
         {"txid": tx2, "address": r_main, "signature": "OutProofV2" + "1" * 132})]:
    try:
        got = {"result": call(S, method, params)}
    except Exception as e:  # noqa: BLE001
        got = {"error": str(e)[:160]}
    record(name, got, expect_error="not supported for FCMP++")

json.dump({"info": info, "results": results, "failures": failures}, open(OUT, "w"), indent=1)
print("FAILURES:", failures if failures else "none")
sys.exit(1 if failures else 0)
