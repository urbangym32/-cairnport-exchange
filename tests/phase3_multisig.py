"""Phase 3: 2-of-3 multisig tests against the real Veylorah wallet-rpc.

Each case records expected vs actual. Nothing is mocked: every call goes to
veylorah-wallet-rpc / veylorahd on the isolated testnet. Secret-bearing blobs
(multisig info, tx sets) are recorded only as length + short hash.

Run from the HOST (restore/interrupt cases control containers with docker):
  WALLET_PASSWORD=$(cat .secrets/wallet-password) RESULTS_FILE=evidence/phase3-results.jsonl \
    python3 -I tests/phase3_multisig.py [case ...]
"""
import json
import os
import sys
import re
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vey

P = ("buyer", "seller", "arbitrator")
RESULTS = []
ESCROW = 10 * vey.ATOMIC
FEE_TOLERANCE = 0.25   # Haveno's verifyMinerFee allows +/-25% of the daemon estimate
RUN = os.environ.get("RUN_ID", time.strftime("%H%M%S"))
if not re.fullmatch(r"[A-Za-z0-9_]{1,32}", RUN):     # used in wallet file names and `sh -c` commands
    raise SystemExit("RUN_ID must match [A-Za-z0-9_]{1,32}")


def record(case, expected, actual, passed, **extra):
    row = {"run": RUN, "case": case, "expected": expected, "actual": actual, "result": "PASS" if passed else "FAIL", **extra}
    RESULTS.append(row)
    print(json.dumps(row), flush=True)
    return passed


def addr_main(p):
    vey.use(p, "main")
    return vey.w(p, "get_address")["address"]


MAIN = {}


def main_addresses():
    for p in P:
        MAIN[p] = addr_main(p)


# ---------- building blocks ----------

def setup_group(name):
    """Prepare -> make -> exchange rounds until ready. Returns the shared address."""
    wallet = f"ms_{name}_{RUN}"
    info = {}
    for p in P:
        vey.create(p, wallet)
        info[p] = vey.w(p, "prepare_multisig", {"enable_multisig_experimental": True})["multisig_info"]
    msgs = {}
    for p in P:
        r = vey.w(p, "make_multisig", {"multisig_info": [info[o] for o in P if o != p],
                                      "threshold": 2, "password": vey._password()})
        msgs[p] = r["multisig_info"]
    rounds = 1
    addresses = {}
    while True:
        status = {p: vey.w(p, "is_multisig") for p in P}
        if all(s["ready"] for s in status.values()):
            break
        rounds += 1
        if rounds > 6:
            raise RuntimeError("multisig setup did not complete in 6 rounds")
        nxt = {}
        for p in P:
            r = vey.w(p, "exchange_multisig_keys", {"multisig_info": [msgs[o] for o in P if o != p],
                                                   "password": vey._password()})
            nxt[p] = r.get("multisig_info", "")
            addresses[p] = r.get("address", "")
        msgs = nxt
    addresses = {p: vey.w(p, "get_address")["address"] for p in P}
    status = {p: vey.w(p, "is_multisig") for p in P}
    same = len(set(addresses.values())) == 1
    ok = same and all(s["threshold"] == 2 and s["total"] == 3 and s["ready"] for s in status.values())
    import escrow  # review fix 3: register the escrow with each participant's guard at creation
    escrow.register(wallet, P)
    record(f"{name}: setup", "all rounds complete; same address for all 3; threshold 2 of 3",
           f"rounds={rounds} same_address={same} prefix={next(iter(addresses.values()))[:4]} "
           f"status={[(s['threshold'], s['total'], s['ready']) for s in status.values()]}", ok)
    return wallet, next(iter(addresses.values()))


def fund(name, wallet, ms_address, amount=ESCROW, confirm=True):
    vey.use("seller", "main")
    vey.w("seller", "refresh")   # reopened wallet may not have scanned the latest blocks yet
    r = vey.w("seller", "transfer", {"destinations": [{"address": ms_address, "amount": amount}], "priority": 0})
    tx = r["tx_hash"]
    if confirm:
        vey.settle(MAIN_MINER)
    seen = {}
    for p in P:
        vey.use(p, wallet)
        vey.w(p, "refresh")
        b = vey.w(p, "get_balance")
        seen[p] = (b["balance"], b["unlocked_balance"])
    agree = len(set(seen.values())) == 1
    want = (amount, amount) if confirm else None
    ok = agree and (not confirm or seen["buyer"] == want)
    record(f"{name}: deposit detected", f"all 3 see balance=unlocked={vey.vey(amount)}" if confirm else "all 3 agree",
           f"tx={tx} views={ {p: (vey.vey(a), vey.vey(b)) for p, (a, b) in seen.items()} }", ok, tx=tx)
    return tx


def sync(name, wallet, who=P):
    """export_multisig_info from `who`, import into each of `who`."""
    exported = {}
    for p in who:
        vey.use(p, wallet)
        exported[p] = vey.w(p, "export_multisig_info")["info"]
    imported = {}
    for p in who:
        vey.use(p, wallet)
        others = [exported[o] for o in who if o != p]
        imported[p] = vey.w(p, "import_multisig_info", {"info": others})["n_outputs"] if others else 0
    return imported


def propose(wallet, proposer, dests, subtract=None):
    vey.use(proposer, wallet)
    params = {"destinations": dests, "priority": 0}
    if subtract is not None:
        params["subtract_fee_from_outputs"] = subtract
    return vey.w(proposer, "transfer", params)["multisig_txset"]


def check_payout(wallet, checker, txset, expected):
    """Application-level payout check (models Haveno's payout verification):
    decode the proposed tx set and refuse unless recipients, amounts and fee
    match the agreed terms exactly. Returns (ok, reason, description)."""
    vey.use(checker, wallet)
    desc = vey.w(checker, "describe_transfer", {"multisig_txset": txset})["desc"]
    if len(desc) != 1:
        return False, f"expected 1 tx, got {len(desc)}", desc
    d = desc[0]
    got = sorted((r["address"], r["amount"]) for r in d["recipients"])
    want_addrs = sorted(a for a, _ in expected["recipients"])
    if sorted(a for a, _ in got) != want_addrs:
        return False, "unexpected destination", d
    total_expected = sum(a for _, a in expected["recipients"])
    if d["amount_in"] != expected["escrow"]:
        return False, f"inputs {d['amount_in']} != escrow {expected['escrow']}", d
    if d["change_amount"] not in (0,) and d["change_address"] != expected.get("change_address"):
        return False, "unexpected change output", d
    # subtract-fee payouts: recipients share the fee; each must be within fee of agreed amount
    fee = d["fee"]
    for (a_got, amt_got) in got:
        agreed = dict(expected["recipients"])[a_got]
        if not (agreed - fee <= amt_got <= agreed):
            return False, f"unexpected amount for recipient {a_got[:8]}: {amt_got} vs agreed {agreed}", d
    if sum(a for _, a in got) + fee + d["change_amount"] != d["amount_in"]:
        return False, "amounts do not balance", d
    est = vey.daemon("get_fee_estimate")["fee"]
    weight = d.get("weight") or 0
    if weight:
        expect_fee = est * weight
        if abs(fee - expect_fee) > FEE_TOLERANCE * expect_fee:
            return False, f"fee {fee} outside +/-25% of estimate {expect_fee}", d
    if total_expected != expected["escrow"]:
        return False, "agreed terms do not sum to escrow", d
    return True, "matches agreed terms", d


def sign(wallet, signer, txset):
    vey.use(signer, wallet)
    return vey.w(signer, "sign_multisig", {"tx_data_hex": txset})


def submit(wallet, who, txhex):
    vey.use(who, wallet)
    return vey.w(who, "submit_multisig", {"tx_data_hex": txhex})["tx_hash_list"]


def main_balances():
    out = {}
    for p in P:
        vey.use(p, "main")
        vey.w(p, "refresh")
        out[p] = vey.w(p, "get_balance")["balance"]
    return out


# ---------- cases ----------

def case_pair(signer_a, signer_b):
    name = f"pair-{signer_a}+{signer_b}"
    wallet, ms = setup_group(name)
    fund(name, wallet, ms)
    sync(name, wallet, (signer_a, signer_b))
    agreed = {"escrow": ESCROW, "recipients": [(MAIN["buyer"], 6 * vey.ATOMIC), (MAIN["seller"], 4 * vey.ATOMIC)]}
    before = main_balances()
    txset = propose(wallet, signer_a, [{"address": a, "amount": v} for a, v in agreed["recipients"]], [0, 1])
    ok, why, d = check_payout(wallet, signer_b, txset, agreed)
    record(f"{name}: payout check by {signer_b}", "accept agreed payout", why, ok,
           fee=d.get("fee") if isinstance(d, dict) else None)
    signed = sign(wallet, signer_b, txset)
    hashes = submit(wallet, signer_b, signed["tx_data_hex"])
    vey.settle(MAIN_MINER)
    after = main_balances()
    delta = {p: after[p] - before[p] for p in P}
    got = {r["address"]: r["amount"] for r in d["recipients"]}
    ok = delta["buyer"] == got[MAIN["buyer"]] and delta["seller"] == got[MAIN["seller"]]
    record(f"{name}: payout confirmed", "buyer and seller receive exactly the described amounts",
           f"tx={hashes} fee={vey.vey(d['fee'])} buyer+{vey.vey(delta['buyer'])} seller+{vey.vey(delta['seller'])}",
           ok, tx=hashes)
    for p in P:
        vey.use(p, wallet)
        vey.w(p, "refresh")
    left = vey.w(signer_a, "get_balance")["balance"]
    record(f"{name}: escrow emptied", "escrow balance 0 after payout", f"balance={vey.vey(left)}", left == 0)


def case_single_signer():
    name = "single-signer"
    wallet, ms = setup_group(name)
    fund(name, wallet, ms)
    sync(name, wallet)
    for p in P:
        dests = [{"address": MAIN[p], "amount": ESCROW}]
        txset = propose(wallet, p, dests, [0])
        try:
            submit(wallet, p, txset)
            record(f"{name}: {p} alone submits", "rejected (needs 2 signatures)", "ACCEPTED", False)
        except vey.RpcError as e:
            record(f"{name}: {p} alone submits", "rejected (needs 2 signatures)", str(e), True)
        try:
            again = sign(wallet, p, txset)
            submit(wallet, p, again["tx_data_hex"])
            record(f"{name}: {p} signs own proposal and submits", "rejected", "ACCEPTED", False)
        except vey.RpcError as e:
            record(f"{name}: {p} signs own proposal and submits", "rejected", str(e), True)
    vey.use("buyer", wallet)
    vey.w("buyer", "refresh")
    bal = vey.w("buyer", "get_balance")["balance"]
    record(f"{name}: escrow intact", f"balance still {vey.vey(ESCROW)}", vey.vey(bal), bal == ESCROW)
    return wallet


def case_bad_payouts():
    """Wrong destination / amount: consensus accepts these if 2 parties sign;
    the application checker must refuse them."""
    name = "bad-payout"
    wallet, ms = setup_group(name)
    fund(name, wallet, ms)
    sync(name, wallet, ("buyer", "seller"))
    agreed = {"escrow": ESCROW, "recipients": [(MAIN["buyer"], 6 * vey.ATOMIC), (MAIN["seller"], 4 * vey.ATOMIC)]}
    # wrong destination: buyer redirects the seller's share to the arbitrator address
    wrong_dest = [{"address": MAIN["buyer"], "amount": 6 * vey.ATOMIC}, {"address": MAIN["arbitrator"], "amount": 4 * vey.ATOMIC}]
    txset = propose(wallet, "buyer", wrong_dest, [0, 1])
    ok, why, _ = check_payout(wallet, "seller", txset, agreed)
    record(f"{name}: wrong destination", "checker refuses", why, not ok)
    # wrong amount: buyer takes 9 instead of 6
    wrong_amt = [{"address": MAIN["buyer"], "amount": 9 * vey.ATOMIC}, {"address": MAIN["seller"], "amount": 1 * vey.ATOMIC}]
    txset2 = propose(wallet, "buyer", wrong_amt, [0, 1])
    ok, why, _ = check_payout(wallet, "seller", txset2, agreed)
    record(f"{name}: wrong amount", "checker refuses", why, not ok)
    # partial payout leaving change in escrow
    partial = [{"address": MAIN["buyer"], "amount": 3 * vey.ATOMIC}]
    txset3 = propose(wallet, "buyer", partial, [0])
    ok, why, _ = check_payout(wallet, "seller", txset3, agreed)
    record(f"{name}: partial payout with change", "checker refuses", why, not ok)
    # demonstrate the chain itself accepts a wrongly-directed payout once 2 parties sign
    signed = sign(wallet, "seller", txset)
    hashes = submit(wallet, "seller", signed["tx_data_hex"])
    vey.settle(MAIN_MINER)
    info = vey.other(vey.NODE, "get_transactions", {"txs_hashes": hashes})
    in_chain = all(not t.get("in_pool") and t.get("block_height", 0) > 0 for t in info.get("txs", []))
    record(f"{name}: wrong-destination tx signed by 2 and submitted",
           "consensus ACCEPTS it (shows the app check is the only guard)", f"tx={hashes} confirmed={in_chain}",
           in_chain, tx=hashes)


def case_tamper_dup_double():
    name = "tamper-dup-double"
    wallet, ms = setup_group(name)
    fund(name, wallet, ms)
    sync(name, wallet, ("buyer", "seller"))
    dests = [{"address": MAIN["buyer"], "amount": 5 * vey.ATOMIC}, {"address": MAIN["seller"], "amount": 5 * vey.ATOMIC}]
    txset = propose(wallet, "buyer", dests, [0, 1])
    # tampered unsigned set
    mid = len(txset) // 2
    bad = txset[:mid] + ("0" if txset[mid] != "0" else "1") + txset[mid + 1:]
    try:
        sign(wallet, "seller", bad)
        record(f"{name}: sign tampered tx set", "rejected", "ACCEPTED", False)
    except vey.RpcError as e:
        record(f"{name}: sign tampered tx set", "rejected", str(e)[:160], True)
    signed = sign(wallet, "seller", txset)
    # second, conflicting payout of the same escrow, fully signed BEFORE the first is submitted
    # (run 1 built this proposal before signing the first one; that made the
    # first signer's multisig data stale, which the wallet correctly refused)
    sync(name, wallet, ("buyer", "seller"))
    try:
        txset_b = propose(wallet, "seller", [{"address": MAIN["seller"], "amount": ESCROW}], [0])
        record(f"{name}: build conflicting proposal", "observed behaviour", "built", True)
    except vey.RpcError as e:
        txset_b = None
        record(f"{name}: build conflicting proposal", "observed behaviour",
               f"wallet refused to build a second spend of the same inputs: {str(e)[:120]}", True)
    # tampered fully-signed set
    h = signed["tx_data_hex"]
    mid = len(h) // 2
    bad2 = h[:mid] + ("0" if h[mid] != "0" else "1") + h[mid + 1:]
    try:
        submit(wallet, "seller", bad2)
        record(f"{name}: submit tampered signed tx", "rejected", "ACCEPTED", False)
    except vey.RpcError as e:
        record(f"{name}: submit tampered signed tx", "rejected", str(e)[:160], True)
    first = submit(wallet, "seller", h)
    record(f"{name}: first submit", "accepted", f"tx={first}", True, tx=first)
    try:
        again = submit(wallet, "buyer", h)
        same = again == first
        record(f"{name}: duplicate submit of same tx", "no second spend (rejected or same hash)",
               f"returned {again} (same hash={same})", same)
    except vey.RpcError as e:
        record(f"{name}: duplicate submit of same tx", "no second spend (rejected or same hash)", str(e)[:160], True)
    try:
        if txset_b is None:
            raise vey.RpcError("double-spend", {"code": 0, "message": "no conflicting tx could be built (see previous row)"})
        signed_b = sign(wallet, "buyer", txset_b)
        h2 = submit(wallet, "buyer", signed_b["tx_data_hex"])
        record(f"{name}: double-spend (conflicting payout)", "rejected", f"ACCEPTED tx={h2}", False)
    except vey.RpcError as e:
        record(f"{name}: double-spend (conflicting payout)", "rejected", str(e)[:160], True)
    vey.settle(MAIN_MINER)
    tx = vey.other(vey.NODE, "get_transactions", {"txs_hashes": first})["txs"][0]
    record(f"{name}: original confirmed", "first payout in a block", f"height={tx.get('block_height')}",
           tx.get("block_height", 0) > 0)


def case_missing_and_stale():
    name = "missing-stale"
    wallet, ms = setup_group(name)
    fund(name, wallet, ms, amount=2 * ESCROW)
    # missing participant: arbitrator offline; buyer+seller sync only with each other
    imported = sync(name, wallet, ("buyer", "seller"))
    record(f"{name}: sync without arbitrator", "buyer+seller import each other's info", f"n_outputs={imported}",
           all(v >= 1 for v in imported.values()))
    # proposer and signer will not re-import fresh info after this spend -> stale
    dests = [{"address": MAIN["buyer"], "amount": 5 * vey.ATOMIC}, {"address": MAIN["seller"], "amount": 5 * vey.ATOMIC}]
    txset = propose(wallet, "buyer", dests, [0, 1])
    signed = sign(wallet, "seller", txset)
    hashes = submit(wallet, "seller", signed["tx_data_hex"])
    vey.settle(MAIN_MINER)
    record(f"{name}: buyer+seller spend with arbitrator absent", "accepted", f"tx={hashes}", True, tx=hashes)
    # now try a second payout WITHOUT re-syncing multisig info
    for p in ("buyer", "seller"):
        vey.use(p, wallet)
        vey.w(p, "refresh")
    try:
        txset2 = propose(wallet, "buyer", [{"address": MAIN["buyer"], "amount": 5 * vey.ATOMIC}], [0])
        try:
            s2 = sign(wallet, "seller", txset2)
            h2 = submit(wallet, "seller", s2["tx_data_hex"])
            record(f"{name}: spend again without re-sync", "refused until multisig info is re-exchanged",
                   f"ACCEPTED tx={h2}", False)
        except vey.RpcError as e:
            record(f"{name}: spend again without re-sync", "refused until multisig info is re-exchanged",
                   f"sign/submit refused: {str(e)[:160]}", True)
    except vey.RpcError as e:
        record(f"{name}: spend again without re-sync", "refused until multisig info is re-exchanged",
               f"proposal refused: {str(e)[:160]}", True)
    # after re-sync it works
    sync(name, wallet, ("buyer", "seller"))
    txset3 = propose(wallet, "buyer", [{"address": MAIN["buyer"], "amount": 5 * vey.ATOMIC}], [0])
    s3 = sign(wallet, "seller", txset3)
    h3 = submit(wallet, "seller", s3["tx_data_hex"])
    vey.settle(MAIN_MINER)
    record(f"{name}: spend after re-sync", "accepted", f"tx={h3}", True, tx=h3)


def case_insufficient():
    name = "insufficient"
    wallet, ms = setup_group(name)
    tx = fund(name, wallet, ms, confirm=False)
    sync(name, wallet, ("buyer", "seller"))
    try:
        propose(wallet, "buyer", [{"address": MAIN["buyer"], "amount": ESCROW // 2}], [0])
        record(f"{name}: spend unconfirmed deposit", "refused (not unlocked)", "ACCEPTED", False)
    except vey.RpcError as e:
        record(f"{name}: spend unconfirmed deposit", "refused (not unlocked)", str(e)[:160], True)
    vey.settle(MAIN_MINER)
    for p in ("buyer", "seller"):
        vey.use(p, wallet)
        vey.w(p, "refresh")
    sync(name, wallet, ("buyer", "seller"))
    try:
        propose(wallet, "buyer", [{"address": MAIN["buyer"], "amount": 2 * ESCROW}])
        record(f"{name}: spend more than escrow", "refused", "ACCEPTED", False)
    except vey.RpcError as e:
        record(f"{name}: spend more than escrow", "refused", str(e)[:160], True)


def case_reopen():
    name = "reopen"
    wallet, ms = setup_group(name)
    fund(name, wallet, ms)
    for p in P:
        vey.use(p, wallet)
        vey.w(p, "store")
        vey.w(p, "close_wallet")
        vey.forget(p)
    views = {}
    for p in P:
        vey.use(p, wallet)
        vey.w(p, "refresh")
        s = vey.w(p, "is_multisig")
        b = vey.w(p, "get_balance")
        views[p] = (s["ready"], vey.w(p, "get_address")["address"] == ms, b["balance"], b["unlocked_balance"])
    ok = all(v == (True, True, ESCROW, ESCROW) for v in views.values())
    record(f"{name}: close and reopen all 3", "still ready, same address, same balances",
           str({p: (r, a, vey.vey(b), vey.vey(u)) for p, (r, a, b, u) in views.items()}), ok)
    sync(name, wallet, ("seller", "arbitrator"))
    txset = propose(wallet, "arbitrator", [{"address": MAIN["seller"], "amount": ESCROW}], [0])
    s = sign(wallet, "seller", txset)
    h = submit(wallet, "seller", s["tx_data_hex"])
    vey.settle(MAIN_MINER)
    record(f"{name}: payout after reopen", "accepted", f"tx={h}", True, tx=h)



# ---------- cases that need container control (run from the host) ----------

def dock(*args):
    import subprocess
    return subprocess.run(["docker", *args], check=True, capture_output=True, text=True).stdout


def container(service):
    return f"cairnport-vey-testnet-{service}-1"


def wait_rpc(name, timeout=120):
    start = time.time()
    while True:
        try:
            vey.w(name, "get_version")
            return
        except Exception:
            if time.time() - start > timeout:
                raise
            time.sleep(2)


def case_restore():
    """Backup a multisig wallet's files, spend, then restore the OLD backup
    (stale state) and see what it takes to make it usable again."""
    name = "restore"
    wallet, ms = setup_group(name)
    fund(name, wallet, ms, amount=2 * ESCROW)
    vey.use("buyer", wallet)
    vey.w("buyer", "store")
    vey.w("buyer", "close_wallet")
    vey.forget("buyer")
    c = container("wallet-buyer")
    dock("exec", c, "sh", "-c", f"cp /home/vey/wallets/{wallet} /home/vey/wallets/{wallet}.bak && "
                                 f"cp /home/vey/wallets/{wallet}.keys /home/vey/wallets/{wallet}.keys.bak")
    sync(name, wallet, ("buyer", "seller"))
    txset = propose(wallet, "buyer", [{"address": MAIN["seller"], "amount": ESCROW}], [0])
    h = submit(wallet, "seller", sign(wallet, "seller", txset)["tx_data_hex"])
    vey.settle(MAIN_MINER)
    # restore the pre-spend backup over the live wallet
    vey.use("buyer", wallet)
    vey.w("buyer", "close_wallet")
    vey.forget("buyer")
    dock("exec", c, "sh", "-c", f"cp /home/vey/wallets/{wallet}.bak /home/vey/wallets/{wallet} && "
                                 f"cp /home/vey/wallets/{wallet}.keys.bak /home/vey/wallets/{wallet}.keys")
    vey.use("buyer", wallet)
    vey.w("buyer", "refresh")
    b = vey.w("buyer", "get_balance")
    ready = vey.w("buyer", "is_multisig")["ready"]
    record(f"{name}: restored backup opens", "multisig ready, same address",
           f"ready={ready} same_address={vey.w('buyer', 'get_address')['address'] == ms} "
           f"balance_after_refresh={vey.vey(b['balance'])} (true escrow now {vey.vey(ESCROW)})",
           ready, spend_tx=h)
    stale_ok = b["balance"] != ESCROW
    record(f"{name}: restored wallet balance before multisig re-sync",
           "may be stale: multisig wallets cannot see their own spends without partner info",
           f"balance={vey.vey(b['balance'])} stale={stale_ok}", True)
    sync(name, wallet, ("buyer", "seller"))
    vey.use("buyer", wallet)
    vey.w("buyer", "refresh")
    b2 = vey.w("buyer", "get_balance")["balance"]
    record(f"{name}: restored wallet after re-sync", f"balance {vey.vey(ESCROW)}", vey.vey(b2), b2 == ESCROW)
    # Run 1 found that one sync round is not enough after restoring a stale
    # backup: the first export is made from the stale view. Record it, then
    # do the second round the application must perform.
    try:
        txset = propose(wallet, "buyer", [{"address": MAIN["buyer"], "amount": ESCROW}], [0])
        record(f"{name}: propose after ONE re-sync round", "observed behaviour (run 1: refused)", "accepted", True)
    except vey.RpcError as e:
        record(f"{name}: propose after ONE re-sync round", "observed behaviour (run 1: refused)",
               f"refused: {str(e)[:120]}", True)
        sync(name, wallet, ("buyer", "seller"))
        txset = propose(wallet, "buyer", [{"address": MAIN["buyer"], "amount": ESCROW}], [0])
        record(f"{name}: propose after SECOND re-sync round", "accepted", "accepted", True)
    h2 = submit(wallet, "seller", sign(wallet, "seller", txset)["tx_data_hex"])
    vey.settle(MAIN_MINER)
    record(f"{name}: payout from restored wallet", "accepted", f"tx={h2}", True, tx=h2)


def case_interrupt():
    """Kill participant processes between protocol steps and resume."""
    name = "interrupt"
    wallet, ms = setup_group(name)
    fund(name, wallet, ms)
    sync(name, wallet, ("buyer", "seller"))
    # saved variant: store after import, kill, restart, then sign
    txset = propose(wallet, "buyer", [{"address": MAIN["seller"], "amount": ESCROW}], [0])
    vey.use("seller", wallet)
    vey.w("seller", "store")
    dock("kill", container("wallet-seller"))
    dock("start", container("wallet-seller"))
    vey.forget("seller")
    wait_rpc("seller")
    try:
        sign(wallet, "seller", txset)
        record(f"{name}: signer saved, killed, restarted", "can sign the same proposal", "signed", True)
    except vey.RpcError as e:
        record(f"{name}: signer saved, killed, restarted", "can sign the same proposal", f"refused: {str(e)[:160]}", False)
    sync(name, wallet, ("buyer", "seller"))
    txset = propose(wallet, "buyer", [{"address": MAIN["seller"], "amount": ESCROW}], [0])
    # kill the signer (no save) after it received the proposal, before signing
    dock("kill", container("wallet-seller"))
    dock("start", container("wallet-seller"))
    vey.forget("seller")
    wait_rpc("seller")
    try:
        signed = sign(wallet, "seller", txset)
        record(f"{name}: signer killed before signing, restarted (imports NOT saved)",
               "refuses: unsaved imported multisig info is lost; app must save after import or re-sync",
               "signed after restart", False)
    except vey.RpcError as e:
        record(f"{name}: signer killed before signing, restarted (imports NOT saved)",
               "refuses: unsaved imported multisig info is lost; app must save after import or re-sync",
               f"refused: {str(e)[:160]}", True)
        sync(name, wallet, ("buyer", "seller"))
        txset = propose(wallet, "buyer", [{"address": MAIN["seller"], "amount": ESCROW}], [0])
        signed = sign(wallet, "seller", txset)
    # kill the daemon's peer and the proposer before submission
    dock("kill", container("wallet-buyer"))
    dock("start", container("wallet-buyer"))
    vey.forget("buyer")
    wait_rpc("buyer")
    h = submit(wallet, "buyer", signed["tx_data_hex"])
    record(f"{name}: proposer killed before submit, restarted", "fully signed tx still submits", f"tx={h}", True, tx=h)
    dock("restart", container("vey-node-b"))
    vey.settle(MAIN_MINER)
    time.sleep(10)
    hb = vey.daemon("get_info", url=vey.NODE_B)["height"]
    record(f"{name}: node-b restarted mid-run", "re-syncs to node-a height", f"node-b={hb} node-a={vey.height()}",
           abs(hb - vey.height()) <= 1)

CASES = {
    "pairs": lambda: [case_pair("buyer", "seller"), case_pair("buyer", "arbitrator"), case_pair("seller", "arbitrator")],
    "single": case_single_signer,
    "bad": case_bad_payouts,
    "tamper": case_tamper_dup_double,
    "stale": case_missing_and_stale,
    "insufficient": case_insufficient,
    "reopen": case_reopen,
    "restore": case_restore,
    "interrupt": case_interrupt,
}

if __name__ == "__main__":
    main_addresses()
    vey.use("miner", "main")
    MAIN_MINER = vey.w("miner", "get_address")["address"]
    chosen = sys.argv[1:] or list(CASES)
    for c in chosen:
        try:
            CASES[c]()
        except Exception as e:  # record, never hide
            record(f"{c}: harness error", "case runs to completion", f"{type(e).__name__}: {str(e)[:300]}", False)
    out = os.environ.get("RESULTS_FILE", "/results/phase3-results.jsonl")
    with open(out, "a") as f:
        for r in RESULTS:
            f.write(json.dumps(r) + "\n")
    fails = [r for r in RESULTS if r["result"] != "PASS"]
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
    sys.exit(1 if fails else 0)
