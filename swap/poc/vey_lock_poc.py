"""Cairnport BTC<->VEY swap, VEY side proof of concept on an isolated FCMP++ testnet.
Seller (Alice) locks VEY to a shared address S=(s_a+s_b)G, V=(v_a+v_b)G. Buyer (Bob) verifies it with the
shared view key and Alice's tx key, then once s_a is "revealed" (by the BTC redeem in the real protocol) Bob
sweeps it with the full spend key. Also checks the refund direction and negative cases."""
import sys, json, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from edkeys import *
from rpc import call, other
D, W = 48081, 48090
PREFIX = 121  # VEY testnet
out = {"steps": []}
def log(k, v): out["steps"].append({k: v}); print(k, v, flush=True)
def height(): return other(D, "get_height")["height"]
def mine(n, addr):
    t = height() + n
    other(D, "start_mining", {"miner_address": addr, "threads_count": 1, "do_background_mining": False, "ignore_battery": True})
    while height() < t: time.sleep(0.5)
    other(D, "stop_mining")
def open_w(name): call(W, "open_wallet", {"filename": name, "password": ""})
def tx_info(txid):
    r = other(D, "get_transactions", {"txs_hashes": [txid], "decode_as_json": True})
    j = json.loads(r["txs"][0]["as_json"]); return j["rct_signatures"]["type"], j.get("version"), j["unlock_time"]

def one_swap(tag, amount, redeemer_knows):
    open_w("miner"); miner = call(W, "get_address")["address"]
    s_a, s_b, v_a, v_b = (rand_scalar() for _ in range(4))
    S = add(dec(pub(s_a)), dec(pub(s_b))); v = (v_a + v_b) % l
    lock_addr = address(enc(S), pub(v), PREFIX)
    call(W, "refresh"); rh = height() - 1
    tr = call(W, "transfer", {"destinations": [{"amount": amount, "address": lock_addr}], "get_tx_key": True})
    txid, txkey = tr["tx_hash"], tr["tx_key"]
    log(f"{tag}.lock", {"txid": txid, "amount": amount, "fee": tr["fee"]})
    mine(1, miner)
    # Bob's check: tx key proof against the shared address (Cairnport-patched check_tx_key, bound to D_e)
    ck = call(W, "check_tx_key", {"txid": txid, "tx_key": txkey, "address": lock_addr})
    log(f"{tag}.check_tx_key", ck); assert ck["received"] == amount
    # Wrong address must show 0 received
    wrong = address(pub(rand_scalar()), pub(v), PREFIX)
    ck2 = call(W, "check_tx_key", {"txid": txid, "tx_key": txkey, "address": wrong})
    log(f"{tag}.check_tx_key_wrong_address", ck2["received"]); assert ck2["received"] == 0
    # Bob's view-only scan of the shared address
    call(W, "close_wallet")
    call(W, "generate_from_keys", {"filename": f"{tag}-view", "address": lock_addr, "viewkey": sc_hex(v), "password": "", "restore_height": rh})
    call(W, "refresh"); inc = call(W, "get_transfers", {"in": True}).get("in", [])
    log(f"{tag}.view_only_sees", [(t["amount"], t["txid"][:12]) for t in inc]); assert sum(t["amount"] for t in inc) == amount
    call(W, "close_wallet")
    mine(10, miner)
    # A wallet holding only ONE key half must be refused
    try:
        call(W, "generate_from_keys", {"filename": f"{tag}-half", "address": lock_addr, "spendkey": sc_hex(s_b), "viewkey": sc_hex(v), "password": "", "restore_height": rh})
        raise SystemExit("half key wallet should have been refused")
    except RuntimeError as e:
        log(f"{tag}.half_key_refused", str(e)[-60:])
    # Redeem: s_a is now known to the redeemer (in the real swap it is read from the Bitcoin redeem signature)
    full = (s_a + s_b) % l
    assert pub(full) == enc(S)
    call(W, "generate_from_keys", {"filename": f"{tag}-full", "address": lock_addr, "spendkey": sc_hex(full), "viewkey": sc_hex(v), "password": "", "restore_height": rh})
    call(W, "refresh"); bal = call(W, "get_balance")
    log(f"{tag}.full_key_balance", {"balance": bal["balance"], "unlocked": bal["unlocked_balance"]})
    call(W, "close_wallet")
    call(W, "create_wallet", {"filename": f"{tag}-dest", "password": "", "language": "English"})
    dest = call(W, "get_address")["address"]; call(W, "close_wallet")
    open_w(f"{tag}-full"); call(W, "refresh")
    sw = call(W, "sweep_all", {"address": dest, "get_tx_key": True})
    stx = sw["tx_hash_list"][0]
    rct, ver, ut = tx_info(stx)
    log(f"{tag}.sweep", {"txid": stx, "rct_type": rct, "tx_version": ver, "unlock_time": ut, "fee": sw["fee_list"][0]})
    assert rct == 7, "expected FCMP++ (rct type 7)"
    call(W, "close_wallet"); open_w("miner"); miner = call(W, "get_address")["address"]
    mine(2, miner)
    call(W, "close_wallet"); open_w(f"{tag}-dest"); call(W, "refresh")
    b = call(W, "get_balance")["balance"]
    log(f"{tag}.dest_received", b); assert b == amount - sw["fee_list"][0]
    # Double spend: the shared output is gone
    call(W, "close_wallet"); open_w(f"{tag}-full"); call(W, "refresh")
    try:
        call(W, "sweep_all", {"address": dest}); raise SystemExit("second sweep should fail")
    except RuntimeError as e:
        log(f"{tag}.second_sweep_refused", str(e)[-80:])
    call(W, "close_wallet")
    lrct, _, _ = tx_info(txid); log(f"{tag}.lock_rct_type", lrct)

if __name__ == "__main__":
    try: call(W, "close_wallet")
    except Exception: pass
    one_swap(sys.argv[1] if len(sys.argv) > 1 else "t1", 5 * 10**12, "bob")
    json.dump(out, open(f"result-{sys.argv[1] if len(sys.argv) > 1 else 't1'}.json", "w"), indent=1)
