"""Phase 3b: verify the fixes for the Phase 3 findings and test the items
Phase 3 left untested. Real veylorah-wallet-rpc / veylorahd only; no mocks.

Run from the HOST (needs docker control):
  WALLET_PASSWORD=$(cat .secrets/wallet-password) RESULTS_FILE=evidence/phase3b-results.jsonl \
    RUN_ID=b1 python3 -I tests/phase3b_fixes.py [case ...]
"""
import json
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vey
import escrow
import phase3_multisig as t

P = t.P
ESCROW = t.ESCROW
record = t.record


def miner():
    return t.MAIN_MINER


def pay(wallet, proposer, signer, who, to, amount, submitter=None):
    """Propose a full payout of `amount` to `to` (fee from the output), have
    `signer` verify against its own terms and sign, then submit."""
    dests = [{"address": to, "amount": amount}]
    txset, extra = escrow.propose(wallet, proposer, who, dests, [0])
    signed = escrow.sign(wallet, signer, who, txset, escrow.terms(amount, dests, [0]))
    return t.submit(wallet, submitter or signer, signed["tx_data_hex"]), extra


# ---------- fix 1: crash after import is now safe ----------

def case_crash_safe_import():
    name = "fix-crash-safe-import"
    wallet, ms = t.setup_group(name)
    t.fund(name, wallet, ms)
    rounds = escrow.sync(wallet, ("buyer", "seller"))
    dests = [{"address": t.MAIN["seller"], "amount": ESCROW}]
    txset, _ = escrow.propose(wallet, "buyer", ("buyer", "seller"), dests, [0])
    # same crash as the run-1 failure: kill the signer with no explicit save by the test
    t.dock("kill", t.container("wallet-seller"))
    t.dock("start", t.container("wallet-seller"))
    vey.forget("seller")
    t.wait_rpc("seller")
    vey.use("seller", wallet)       # reopen from disk: the guard now requires a fresh sync (R5)
    kept = not vey.w("seller", "get_balance").get("multisig_import_needed")
    try:
        escrow.sign(wallet, "seller", ("buyer", "seller"), txset, escrow.terms(ESCROW, dests, [0]))
        refused = "SIGNED"
    except escrow.PayoutRefused as e:
        refused = str(e)[:80]
    try:
        escrow.sync(wallet, ("buyer", "seller"))
        h, _ = pay(wallet, "buyer", "seller", ("buyer", "seller"), t.MAIN["seller"], ESCROW)
        vey.settle(miner())
        record(f"{name}: signer killed after escrow.sync(), restarted",
               "imports survived the kill; pre-crash tx set refused (R5/R7); re-sync + re-propose pays out",
               f"imports_kept={kept}; old txset: {refused}; tx={h}", kept and refused != "SIGNED", tx=h)
    except vey.RpcError as e:
        record(f"{name}: signer killed after escrow.sync(), restarted", "pays out after re-sync",
               f"imports_kept={kept}; refused: {str(e)[:160]}", False)


# ---------- fix 2: restored stale backup recovers in one call ----------

def case_restore_fixed():
    name = "fix-restore"
    wallet, ms = t.setup_group(name)
    # two separate deposits, so each payout spends one whole output (escrow
    # rule R4 refuses payouts that leave change in the escrow)
    t.fund(name, wallet, ms)
    vey.use("seller", "main")
    vey.w("seller", "refresh")
    vey.w("seller", "transfer", {"destinations": [{"address": ms, "amount": ESCROW}], "priority": 0})
    vey.settle(miner())
    vey.use("buyer", wallet)
    vey.w("buyer", "store")
    vey.w("buyer", "close_wallet")
    vey.forget("buyer")
    c = t.container("wallet-buyer")
    t.dock("exec", c, "sh", "-c", f"cp /home/vey/wallets/{wallet} /home/vey/wallets/{wallet}.bak && "
                                   f"cp /home/vey/wallets/{wallet}.keys /home/vey/wallets/{wallet}.keys.bak")
    escrow.sync(wallet, ("buyer", "seller"))
    h, _ = pay(wallet, "buyer", "seller", ("buyer", "seller"), t.MAIN["seller"], ESCROW)
    vey.settle(miner())
    vey.use("buyer", wallet)
    vey.w("buyer", "close_wallet")
    vey.forget("buyer")
    t.dock("exec", c, "sh", "-c", f"cp /home/vey/wallets/{wallet}.bak /home/vey/wallets/{wallet} && "
                                   f"cp /home/vey/wallets/{wallet}.keys.bak /home/vey/wallets/{wallet}.keys")
    escrow.mark_stale("buyer", wallet)
    vey.use("buyer", wallet)
    vey.w("buyer", "refresh")
    stale = vey.w("buyer", "get_balance")
    rounds = escrow.sync(wallet, ("buyer", "seller"))
    vey.use("buyer", wallet)
    bal = vey.w("buyer", "get_balance")["balance"]
    h2, extra = pay(wallet, "buyer", "seller", ("buyer", "seller"), t.MAIN["buyer"], ESCROW)
    vey.settle(miner())
    record(f"{name}: restore stale backup, escrow.sync(), propose, pay out",
           "balance correct and payout succeeds with no manual extra rounds",
           f"stale_balance={vey.vey(stale['balance'])} import_needed_before={stale.get('multisig_import_needed')} "
           f"sync_rounds={rounds} balance_after={vey.vey(bal)} propose_retries={extra} tx={h2}",
           bal == ESCROW, tx=h2, earlier_spend=h)


# ---------- untested 1: daemon-level double-spend rejection ----------

def case_daemon_double_spend():
    """Two transactions spending the same output, built with do_not_relay so the
    wallet does not mark it spent, then pushed straight to the daemons."""
    name = "daemon-double-spend"
    vey.use("arbitrator", "main")
    vey.w("arbitrator", "refresh")
    outs = [o for o in vey.w("arbitrator", "incoming_transfers", {"transfer_type": "available"})["transfers"]
            if o.get("unlocked")]
    o = max(outs, key=lambda x: x["amount"])
    vey.w("arbitrator", "freeze", {"key_image": o["key_image"]})
    others = [x["key_image"] for x in outs if x["key_image"] != o["key_image"]]
    # build both from ONLY that output: thaw it, freeze the rest
    vey.w("arbitrator", "thaw", {"key_image": o["key_image"]})
    for ki in others:
        vey.w("arbitrator", "freeze", {"key_image": ki})
    try:
        a = vey.w("arbitrator", "transfer", {"destinations": [{"address": t.MAIN["buyer"], "amount": vey.ATOMIC}],
                                             "do_not_relay": True, "get_tx_hex": True})
        b = vey.w("arbitrator", "transfer", {"destinations": [{"address": t.MAIN["seller"], "amount": vey.ATOMIC}],
                                             "do_not_relay": True, "get_tx_hex": True})
    finally:
        for ki in others:
            vey.w("arbitrator", "thaw", {"key_image": ki})
    record(f"{name}: two txs spend the same output", "both built", f"A={a['tx_hash'][:16]} B={b['tx_hash'][:16]}",
           a["tx_hash"] != b["tx_hash"])
    ra = vey.other(vey.NODE, "send_raw_transaction", {"tx_as_hex": a["tx_blob"], "do_not_relay": False})
    record(f"{name}: node-a accepts A", "accepted", f"status={ra.get('status')} reason={ra.get('reason')}",
           ra.get("status") == "OK")
    rb = vey.other(vey.NODE, "send_raw_transaction", {"tx_as_hex": b["tx_blob"], "do_not_relay": False})
    record(f"{name}: node-a gets B while A is in its pool", "rejected as double spend",
           f"status={rb.get('status')} double_spend={rb.get('double_spend')} reason={rb.get('reason')}",
           rb.get("status") != "OK" and rb.get("double_spend"))
    vey.settle(miner())
    rb2 = vey.other(vey.NODE_B, "send_raw_transaction", {"tx_as_hex": b["tx_blob"], "do_not_relay": False})
    record(f"{name}: node-b gets B after A is mined", "rejected as double spend",
           f"status={rb2.get('status')} double_spend={rb2.get('double_spend')} reason={rb2.get('reason')}",
           rb2.get("status") != "OK" and rb2.get("double_spend"))
    txs = vey.other(vey.NODE, "get_transactions", {"txs_hashes": [a["tx_hash"], b["tx_hash"]]})
    found = {x["tx_hash"]: x.get("block_height") for x in txs.get("txs", [])}
    record(f"{name}: chain state", "A confirmed, B absent", f"A_height={found.get(a['tx_hash'])} "
           f"B_known={b['tx_hash'] in found} missed={txs.get('missed_tx', [])[:1]}",
           bool(found.get(a["tx_hash"])) and b["tx_hash"] not in found)
    vey.w("arbitrator", "rescan_spent")


def case_multisig_daemon_double_spend():
    """Conflicting multisig payouts, each fully signed by a different pair,
    submitted to different nodes during a network partition."""
    name = "multisig-daemon-double-spend"
    wallet, ms = t.setup_group(name)
    t.fund(name, wallet, ms)
    escrow.sync(wallet, P)
    try:
        ta, _ = escrow.propose(wallet, "buyer", P, [{"address": t.MAIN["buyer"], "amount": ESCROW}], [0])
        tb, _ = escrow.propose(wallet, "arbitrator", P, [{"address": t.MAIN["seller"], "amount": ESCROW}], [0])
        sa = t.sign(wallet, "seller", ta)          # raw wallet call: observe the wallet's own guard
        sb = t.sign(wallet, "seller", tb)
        record(f"{name}: one signer co-signs two conflicting payouts", "observed", "both signed", True)
    except vey.RpcError as e:
        record(f"{name}: one signer co-signs two conflicting payouts", "observed",
               f"wallet refused: {str(e)[:160]} (multisig nonces prevent preparing both)", True)
        return
    partition(True)
    try:
        ha = t.submit(wallet, "seller", sa["tx_data_hex"])
        hb_err = None
        try:
            hb = t.submit(wallet, "arbitrator", sb["tx_data_hex"])
        except vey.RpcError as e:
            hb, hb_err = None, str(e)
        record(f"{name}: second conflicting payout", "rejected", f"A={ha} B={hb} err={hb_err}", hb is None)
    finally:
        partition(False)
    vey.settle(miner())


# ---------- untested 2: restore a multisig wallet from its seed ----------

def case_seed_restore():
    name = "seed-restore"
    wallet, ms = t.setup_group(name)
    t.fund(name, wallet, ms)
    escrow.sync(wallet, ("buyer", "seller"))
    vey.use("buyer", wallet)
    seed = vey.w("buyer", "query_key", {"key_type": "mnemonic"})["key"]   # held in memory only, never logged
    h0 = vey.w("buyer", "get_height")["height"]
    restored = f"{wallet}_from_seed"
    vey.w("buyer", "close_wallet")
    vey.forget("buyer")
    try:
        vey.w("buyer", "restore_deterministic_wallet", {"filename": restored, "seed": seed, "password": vey._password(),
                                                        "restore_height": 0, "enable_multisig_experimental": True,
                                                        "autosave_current": False})
    finally:
        seed = None
    vey._open["buyer"] = restored
    vey.w("buyer", "refresh")
    info = vey.w("buyer", "is_multisig")
    addr = vey.w("buyer", "get_address")["address"]
    bal = vey.w("buyer", "get_balance")
    record(f"{name}: restore from multisig seed only", "multisig 2/3 ready, same escrow address",
           f"ready={info.get('ready')} threshold={info.get('threshold')}/{info.get('total')} same_address={addr == ms} "
           f"balance={vey.vey(bal['balance'])} unlocked={vey.vey(bal['unlocked_balance'])} "
           f"import_needed={bal.get('multisig_import_needed')}", info.get("ready") and addr == ms)
    # can the seed-restored wallet spend WITHOUT partner info?
    try:
        vey.w("buyer", "transfer", {"destinations": [{"address": t.MAIN["buyer"], "amount": ESCROW}],
                                    "subtract_fee_from_outputs": [0]})
        record(f"{name}: spend with seed alone (no partner info)", "refused", "ACCEPTED", False)
    except vey.RpcError as e:
        record(f"{name}: spend with seed alone (no partner info)", "refused", str(e)[:160], True)
    # re-sync with the seller using the restored wallet as the buyer's wallet
    exported_b = vey.w("buyer", "export_multisig_info")["info"]
    vey.use("seller", wallet)
    exported_s = vey.w("seller", "export_multisig_info")["info"]
    vey.w("seller", "import_multisig_info", {"info": [exported_b]})
    vey.w("seller", "store")
    vey.use("buyer", restored)
    vey.w("buyer", "import_multisig_info", {"info": [exported_s]})
    vey.w("buyer", "store")
    for p, wname in (("buyer", restored), ("seller", wallet)):
        vey.use(p, wname)
        vey.w(p, "refresh")
        vey.w(p, "rescan_spent")
    vey.use("buyer", restored)
    bal2 = vey.w("buyer", "get_balance")
    record(f"{name}: after one sync with seller", f"balance {vey.vey(ESCROW)}",
           f"balance={vey.vey(bal2['balance'])} import_needed={bal2.get('multisig_import_needed')}",
           bal2["balance"] == ESCROW)
    try:
        txset = vey.w("buyer", "transfer", {"destinations": [{"address": t.MAIN["buyer"], "amount": ESCROW}],
                                            "subtract_fee_from_outputs": [0]})["multisig_txset"]
        vey.use("seller", wallet)
        signed = vey.w("seller", "sign_multisig", {"tx_data_hex": txset})
        h = vey.w("seller", "submit_multisig", {"tx_data_hex": signed["tx_data_hex"]})["tx_hash_list"]
        vey.settle(miner())
        record(f"{name}: payout using seed-restored wallet + seller", "accepted", f"tx={h}", True, tx=h)
    except vey.RpcError as e:
        record(f"{name}: payout using seed-restored wallet + seller", "accepted", f"refused: {str(e)[:160]}", False)
    record(f"{name}: what the seed does NOT restore", "documented",
           "trade contract, peer identities, payment details, chat, dispute state and partner multisig info live "
           "outside the wallet seed (Haveno keeps them in its data directory)", True)


# ---------- untested 3: chain reorganisation ----------

def partition(on):
    """Ban each node on the other (RPC set_bans). Banning drops the connection
    and blocks reconnection until unbanned. Both stay on the isolated network."""
    for url, peer in ((vey.NODE, "172.31.250.11"), (vey.NODE_B, "172.31.250.10")):
        r = vey.daemon("set_bans", {"bans": [{"host": peer, "ban": on, "seconds": 3600}]}, url=url)
        assert r.get("status") == "OK", r
    if on:
        for _ in range(30):
            if not vey.daemon("get_connections").get("connections"):
                return
            time.sleep(1)
        raise RuntimeError("nodes still connected after ban")
    else:
        # reconnect: node-a's exclusive peer is node-b; wait for a connection
        for _ in range(120):
            if vey.daemon("get_connections").get("connections"):
                return
            time.sleep(1)
        raise RuntimeError("nodes did not reconnect after unban")


def mine_on(url, n, address):
    vey.other(url, "stop_mining")   # a run killed mid-mine can leave the miner on
    start = vey.daemon("get_info", url=url)["height"]
    r = vey.other(url, "start_mining", {"miner_address": address, "threads_count": 2,
                                        "do_background_mining": False, "ignore_battery": True})
    assert r.get("status") == "OK", r
    try:
        while vey.daemon("get_info", url=url)["height"] < start + n:
            time.sleep(1)
    finally:
        vey.other(url, "stop_mining")
    return vey.daemon("get_info", url=url)["height"]


def tx_height(h, url=vey.NODE):
    r = vey.other(url, "get_transactions", {"txs_hashes": [h]}).get("txs", [])
    if not r:
        return "unknown"
    return "pool" if r[0].get("in_pool") else r[0].get("block_height")


def case_reorg():
    name = "reorg"
    wallet, ms = t.setup_group(name)
    vey.use("seller", "main")
    pre = vey.height()
    # --- deposit reorg ---
    partition(True)
    try:
        r = vey.w("seller", "transfer", {"destinations": [{"address": ms, "amount": ESCROW}], "priority": 0})
        dep = r["tx_hash"]
        for _ in range(60):  # Dandelion++: wait until node-a has it and can mine it (stem fails over to fluff)
            mine_on(vey.NODE, 1, miner())
            if isinstance(tx_height(dep), int):
                break
        mine_on(vey.NODE, 2, miner())
        ha, conf_a = vey.height(), tx_height(dep)
        for p in P:
            vey.use(p, wallet)
            vey.w(p, "refresh")
        seen_before = vey.w("buyer", "get_balance")["balance"]
        hb = mine_on(vey.NODE_B, (ha - pre) + 5, miner())
    finally:
        partition(False)
    for _ in range(60):
        if vey.height() >= hb and vey.daemon("get_info")["top_block_hash"] == vey.daemon("get_info", url=vey.NODE_B)["top_block_hash"]:
            break
        time.sleep(1)
    after = tx_height(dep)
    for p in P:
        vey.use(p, wallet)
        vey.w(p, "refresh")
    views = {p: (vey.use(p, wallet), vey.w(p, "get_balance"))[1] for p in P}
    record(f"{name}: deposit block orphaned", "node-a switches to node-b's longer chain; deposit back in pool",
           f"deposit mined at {conf_a} on node-a (h={ha}); node-b mined to {hb}; after reconnect top_equal="
           f"{vey.daemon('get_info')['top_block_hash'] == vey.daemon('get_info', url=vey.NODE_B)['top_block_hash']} "
           f"deposit_now={after}", after == "pool" or (isinstance(after, int) and after > ha - 2))
    record(f"{name}: wallets after deposit reorg", "no wallet treats the orphaned deposit as unlocked",
           f"before_reorg_balance={vey.vey(seen_before)} after={ {p: (vey.vey(v['balance']), vey.vey(v['unlocked_balance'])) for p, v in views.items()} }",
           all(v["unlocked_balance"] == 0 for v in views.values()))
    vey.settle(miner())
    final = {p: (vey.use(p, wallet), vey.w(p, "refresh"), vey.w(p, "get_balance"))[2] for p in P}
    record(f"{name}: deposit re-mined", "all 3 see full unlocked escrow",
           f"deposit_height={tx_height(dep)} views={ {p: vey.vey(v['unlocked_balance']) for p, v in final.items()} }",
           all(v["unlocked_balance"] == ESCROW for v in final.values()), tx=dep)
    # --- payout reorg ---
    escrow.sync(wallet, ("buyer", "seller"))
    dests = [{"address": t.MAIN["seller"], "amount": ESCROW}]
    txset, _ = escrow.propose(wallet, "buyer", ("buyer", "seller"), dests, [0])
    signed = escrow.sign(wallet, "seller", ("buyer", "seller"), txset, escrow.terms(ESCROW, dests, [0]))
    pre = vey.height()
    partition(True)
    try:
        pay = t.submit(wallet, "seller", signed["tx_data_hex"])[0]
        for _ in range(60):
            mine_on(vey.NODE, 1, miner())
            if isinstance(tx_height(pay), int):
                break
        mine_on(vey.NODE, 2, miner())
        ha, conf_a = vey.height(), tx_height(pay)
        hb = mine_on(vey.NODE_B, (ha - pre) + 5, miner())
    finally:
        partition(False)
    for _ in range(60):
        if vey.daemon("get_info")["top_block_hash"] == vey.daemon("get_info", url=vey.NODE_B)["top_block_hash"]:
            break
        time.sleep(1)
    after = tx_height(pay)
    record(f"{name}: payout block orphaned", "payout returns to pool, not lost",
           f"payout mined at {conf_a} (h={ha}); node-b to {hb}; payout_now={after}",
           after == "pool" or (isinstance(after, int) and after > conf_a), tx=pay)
    vey.settle(miner())
    final_h = tx_height(pay)
    for p in P:
        vey.use(p, wallet)
        vey.w(p, "refresh")
    left = vey.w("buyer", "get_balance")["balance"]
    record(f"{name}: payout re-mined after reorg", "payout confirmed once; escrow empty",
           f"payout_height={final_h} escrow_balance={vey.vey(left)}", isinstance(final_h, int) and left == 0, tx=pay)


CASES = {
    "crash": case_crash_safe_import,
    "restore": case_restore_fixed,
    "dspend": case_daemon_double_spend,
    "msdspend": case_multisig_daemon_double_spend,
    "seed": case_seed_restore,
    "reorg": case_reorg,
}

if __name__ == "__main__":
    t.main_addresses()
    vey.use("miner", "main")
    t.MAIN_MINER = vey.w("miner", "get_address")["address"]
    for c in sys.argv[1:] or list(CASES):
        try:
            CASES[c]()
        except Exception as e:
            record(f"{c}: harness error", "case runs to completion", f"{type(e).__name__}: {str(e)[:300]}", False)
    with open(os.environ.get("RESULTS_FILE", "evidence/phase3b-results.jsonl"), "a") as f:
        for r in t.RESULTS:
            f.write(json.dumps(r) + "\n")
    fails = [r for r in t.RESULTS if r["result"] != "PASS"]
    print(f"\n{len(t.RESULTS) - len(fails)}/{len(t.RESULTS)} checks passed")
    sys.exit(1 if fails else 0)
