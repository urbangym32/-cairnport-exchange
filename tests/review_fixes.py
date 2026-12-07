"""Regression tests for the independent review of PR 1 (b880922), fixes 2, 3, 4 and 6 (Python escrow
helpers). Real veylorah-wallet-rpc / veylorahd on the isolated testnet; no mocks.

  switch      fix 2: sync wallet W, switch the signer's wallet-rpc to another wallet and back, then
              sign W without another sync -> must be refused (PR 1 code signed it)
  propose     fix 6: a proposal (which signs with the proposer's nonces) needs a fresh sync too
  guardgone   fix 3: deleted guard entry / deleted guard file for an existing escrow -> sync, propose
              and sign refused (RecoveryRequired); operator recovery only when the escrow is unspent
  corrupt     fix 3: corrupted guard file -> refused, not treated as empty
  rollback    fix 3: wallet AND guard restored together from an old backup. Not detectable locally;
              shows what the chain check still catches (payout already broadcast) and what it cannot
              (signed, never broadcast)
  copy        fix 3: a second copy of the escrow wallet under another name -> refused
  deepreorg   fix 1: deep reorganisation that DETACHES at least 300 previously accepted blocks. Records
              the common ancestor, old tip and new tip, counts detached blocks block by block, then
              verifies deposit and trade-state recovery (watch paused, re-mined, final, payout)
  savecrash   fix 4: kill the process at each guard save stage; the file must load as the old or the
              new state, never empty or corrupt

Run from the HOST:
  WALLET_PASSWORD=$(cat .secrets/wallet-password) RESULTS_FILE=evidence/review-fixes/results.jsonl \
    RUN_ID=r1 python3 -I tests/review_fixes.py [case ...]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vey  # noqa: E402
import escrow  # noqa: E402
import phase3_multisig as t  # noqa: E402
from phase3b_fixes import miner  # noqa: E402
from phase3c_remaining import wallet_file_op  # noqa: E402

P = t.P
SMALL = t.ESCROW // 5
BS = ("buyer", "seller")
record = t.record
HERE = os.path.dirname(os.path.abspath(__file__))


def refused(fn):
    try:
        fn()
        return None
    except (escrow.PayoutRefused, vey.RpcError) as e:
        return f"{type(e).__name__}: {str(e)[:200]}"


def load_pr1_escrow():
    import importlib.util
    src = subprocess.run(["git", "show", "b880922:tests/escrow.py"], capture_output=True, text=True, check=True,
                         cwd=os.path.join(HERE, "..")).stdout
    d = tempfile.mkdtemp()
    path = os.path.join(d, "escrow_pr1.py")
    open(path, "w").write(src)
    spec = importlib.util.spec_from_file_location("escrow_pr1", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.GUARD = mod.SignGuard(escrow.GUARD.path)   # same guard file (run r2 used a temp path: test bug, kept as FAIL)
    return mod


def setup(name, fund=True):
    wallet, ms = t.setup_group(name)
    if fund:
        t.fund(name, wallet, ms, amount=SMALL)
    return wallet, ms


def dests():
    return [{"address": t.MAIN["seller"], "amount": SMALL}]


def case_switch():
    """Fix 2."""
    name = "fix2-switch-away-and-back"
    wallet, ms = setup(name)
    d = dests()
    escrow.sync(wallet, BS)
    txset, _ = escrow.propose(wallet, "buyer", BS, d, [0])
    # the seller is fresh from the sync; switch its wallet-rpc away and back without syncing
    fresh_before = escrow.GUARD.fresh("seller", wallet)
    vey.use("seller", "main")             # switch away (closes W)
    err = refused(lambda: escrow.sign(wallet, "seller", BS, txset, escrow.terms(SMALL, d, [0])))
    record(f"{name}: sign after switching away and back, no new sync", "refused (wallet reopened: stale)",
           f"fresh_before_switch={fresh_before}; result={err or 'SIGNED'}", fresh_before and err is not None and "R5" in err)
    # control: run PR 1's own sign() (git show b880922:tests/escrow.py) through the same sequence
    # on a separate escrow, so the signature it makes does not block the rest of this case (R5b)
    pr1 = load_pr1_escrow()
    cw, _ = setup(name + "-pr1-control")
    escrow.sync(cw, BS)
    txset_c, _ = escrow.propose(cw, "buyer", BS, d, [0])
    vey.use("seller", "main")             # switch away; PR 1 checks freshness before reopening the escrow wallet
    try:
        pr1.sign(cw, "seller", BS, txset_c, pr1.terms(SMALL, d, [0]))
        res = "SIGNED (defect reproduced: signed from a wallet reopened after the freshness check)"
        ok = True
    except Exception as e:
        res, ok = f"{type(e).__name__}: {str(e)[:160]}", False
    record(f"{name}: control, PR 1 sign() on the same sequence", "PR 1 signs (the defect)", res, ok,
           note="evidence of the defect in b880922; the new sign() refuses the same sequence (row above)")
    # the correct path still works: sync, propose fresh, sign
    escrow.sync(wallet, BS)
    txset, _ = escrow.propose(wallet, "buyer", BS, d, [0])
    signed = escrow.sign(wallet, "seller", BS, txset, escrow.terms(SMALL, d, [0]))
    h = t.submit(wallet, "seller", signed["tx_data_hex"])
    vey.settle(miner())
    record(f"{name}: sign after a fresh sync, payout", "CONFIRMED", f"tx={h} state={escrow.payout_state(h[0])[0]}",
           escrow.payout_state(h[0])[0] == escrow.CONFIRMED, tx=h)


def case_propose():
    """Fix 6 (Python): creating a proposal needs fresh nonces."""
    name = "fix6-proposal-needs-fresh"
    wallet, ms = setup(name)
    escrow.sync(wallet, BS)
    vey.use("buyer", "main")
    err = refused(lambda: escrow.propose(wallet, "buyer", BS, dests(), [0], max_retries=0))
    record(f"{name}: propose after reopen without sync", "refused (stale)", err or "PROPOSED", err is not None)
    txset, extra = escrow.propose(wallet, "buyer", BS, dests(), [0], max_retries=2)
    record(f"{name}: propose with retry runs a sync round first", "proposal created after 1 extra round",
           f"extra_rounds={extra}", extra >= 1)
    err = refused(lambda: escrow.propose(wallet, "buyer", BS, dests(), [0], max_retries=0))
    record(f"{name}: second proposal right after the first, no sync", "refused (proposer used its nonces)",
           err or "PROPOSED", err is not None)


def case_guardgone():
    """Fix 3: deleted guard entry, deleted guard file."""
    name = "fix3-guard-missing"
    wallet, ms = setup(name)
    escrow.sync(wallet, BS)
    st = escrow.GUARD._load()
    saved = json.loads(json.dumps(st))
    st.pop(f"seller|{wallet}", None)
    st.get("_escrows", {}).pop(f"seller|{ms}", None)
    escrow.GUARD._save(st)
    err_sync = refused(lambda: escrow.sync(wallet, BS))
    record(f"{name}: entry deleted: fresh sync", "refused (RecoveryRequired), not an empty history",
           err_sync or "SYNCED", err_sync is not None and "RecoveryRequired" in err_sync)
    err_sign = refused(lambda: escrow.sign(wallet, "seller", BS, "00", escrow.terms(SMALL, dests(), [0])))
    record(f"{name}: entry deleted: sign", "refused (RecoveryRequired)", err_sign or "SIGNED",
           err_sign is not None and "RecoveryRequired" in err_sign)
    # whole file deleted
    escrow.GUARD._save(saved)
    os.replace(escrow.GUARD.path, escrow.GUARD.path + ".moved")
    try:
        err = refused(lambda: escrow.sync(wallet, BS))
        record(f"{name}: guard file deleted: fresh sync", "refused (RecoveryRequired)", err or "SYNCED",
               err is not None and "RecoveryRequired" in err)
    finally:
        os.replace(escrow.GUARD.path + ".moved", escrow.GUARD.path)
    # operator recovery for the entry-deleted case: escrow unspent -> allowed, history marked unknown
    st = escrow.GUARD._load()
    st.pop(f"seller|{wallet}", None)
    st.get("_escrows", {}).pop(f"seller|{ms}", None)
    escrow.GUARD._save(st)
    unspent = escrow.check_escrow_unspent("buyer", wallet)
    escrow.GUARD.recover("seller", wallet, ms, "test: guard entry lost; escrow checked unspent", unspent)
    e = escrow.GUARD.entry("seller", wallet, ms)
    record(f"{name}: operator recovery with escrow unspent", "entry restored, history_unknown, not fresh",
           {k: e.get(k) for k in ("history_unknown", "fresh", "last")}, e.get("history_unknown") and not e.get("fresh"))
    escrow.sync(wallet, BS)
    h, _ = pay(wallet)
    vey.settle(miner())
    record(f"{name}: payout after recovery and a fresh sync", "CONFIRMED", f"tx={h}", escrow.payout_state(h[0])[0] == escrow.CONFIRMED, tx=h)
    err = refused(lambda: escrow.GUARD.recover("seller", wallet, ms, "test", escrow_unspent_or_false("buyer", wallet)))
    record(f"{name}: operator recovery after the escrow is spent", "refused", err or "RECOVERED", err is not None)


def escrow_unspent_or_false(p, wallet):
    try:
        return escrow.check_escrow_unspent(p, wallet)
    except escrow.PayoutRefused:
        return False


def pay(wallet):
    d = dests()
    txset, _ = escrow.propose(wallet, "buyer", BS, d, [0])
    signed = escrow.sign(wallet, "seller", BS, txset, escrow.terms(SMALL, d, [0]))
    return t.submit(wallet, "seller", signed["tx_data_hex"]), signed


def case_corrupt():
    name = "fix3-guard-corrupt"
    wallet, ms = setup(name)
    escrow.sync(wallet, BS)
    good = open(escrow.GUARD.path).read()
    for label, bad in (("truncated", good[: len(good) // 2]), ("not JSON", "\x00\x01garbage"), ("JSON list", "[]")):
        with open(escrow.GUARD.path, "w") as f:
            f.write(bad)
        err = refused(lambda: escrow.sync(wallet, BS))
        err2 = refused(lambda: escrow.sign(wallet, "seller", BS, "00", escrow.terms(SMALL, dests(), [0])))
        record(f"{name}: {label}", "sync and sign refused (RecoveryRequired), not treated as empty",
               f"sync={err or 'SYNCED'}; sign={err2 or 'SIGNED'}",
               bool(err and err2 and "RecoveryRequired" in err and "RecoveryRequired" in err2))
    with open(escrow.GUARD.path, "w") as f:
        f.write(good)


def case_rollback():
    """Fix 3: restore BOTH the wallet and the guard from an old backup."""
    name = "fix3-rollback-wallet-and-guard"
    wallet, ms = setup(name)
    escrow.sync(wallet, P)
    guard_bak = escrow.GUARD.path + f".{name}.bak"
    shutil.copy(escrow.GUARD.path, guard_bak)
    wallet_file_op("seller", wallet, "cp {f} {f}.bak && cp {f}.keys {f}.keys.bak")
    vey.use("seller", wallet)
    escrow.sync(wallet, P)
    # A: signed but NOT broadcast
    da = dests()
    ta, _ = escrow.propose(wallet, "buyer", BS, da, [0])
    sa = escrow.sign(wallet, "seller", BS, ta, escrow.terms(SMALL, da, [0]))
    # roll back wallet and guard together
    wallet_file_op("seller", wallet, "cp {f}.bak {f} && cp {f}.keys.bak {f}.keys")
    shutil.copy(guard_bak, escrow.GUARD.path)
    vey.use("seller", wallet)
    escrow.sync(wallet, ("seller", "arbitrator"))
    db = [{"address": t.MAIN["arbitrator"], "amount": SMALL}]
    tb, _ = escrow.propose(wallet, "arbitrator", ("arbitrator", "seller"), db, [0])
    err = refused(lambda: escrow.sign(wallet, "seller", ("arbitrator", "seller"), tb, escrow.terms(SMALL, db, [0])))
    record(f"{name}: payout A signed, not broadcast; wallet+guard rolled back; sign conflicting B",
           "OBSERVED limitation: not detectable locally", f"{'refused: ' + err if err else 'SIGNED (conflicting payout B now exists alongside A)'}",
           True, observed=True, note="residual risk documented in SPEC-ESCROW-SAFETY; only one of A/B can confirm")
    h = t.submit(wallet, "buyer", sa["tx_data_hex"])
    vey.settle(miner())
    # B: after A is on-chain, a rollback is caught by the chain check
    wallet_file_op("seller", wallet, "cp {f}.bak {f} && cp {f}.keys.bak {f}.keys")
    shutil.copy(guard_bak, escrow.GUARD.path)
    vey.use("seller", wallet)
    try:
        escrow.sync(wallet, ("seller", "arbitrator"))
        tc, _ = escrow.propose(wallet, "arbitrator", ("arbitrator", "seller"), db, [0], max_retries=1)
        err = refused(lambda: escrow.sign(wallet, "seller", ("arbitrator", "seller"), tc, escrow.terms(SMALL, db, [0])))
    except (escrow.PayoutRefused, vey.RpcError, RuntimeError) as e:
        err = f"{type(e).__name__}: {str(e)[:200]}"
    record(f"{name}: payout A confirmed; wallet+guard rolled back; another payout", "refused (escrow spent on-chain)",
           err or "SIGNED", err is not None, tx=h)
    os.remove(guard_bak)


def case_copy():
    """Fix 3: a second copy of the escrow wallet."""
    name = "fix3-concurrent-copy"
    wallet, ms = setup(name)
    escrow.sync(wallet, BS)
    copy = wallet + "_copy"
    wallet_file_op("seller", wallet, "cp {f} {f}_copy && cp {f}.keys {f}_copy.keys")
    vey.use("seller", copy)
    err = refused(lambda: escrow.sync_round(copy, ("seller",)))
    record(f"{name}: copy under another name: sync", "refused (RecoveryRequired: copy)", err or "SYNCED",
           err is not None and "RecoveryRequired" in err)
    escrow.GUARD.set("seller", copy, True, "test: forge a fresh flag for the copy")
    err = refused(lambda: escrow.sign(copy, "seller", BS, "00", escrow.terms(SMALL, dests(), [0])))
    record(f"{name}: copy under another name: sign (even with a forged fresh flag)", "refused", err or "SIGNED",
           err is not None and "RecoveryRequired" in err)
    err = refused(lambda: escrow.GUARD.register_escrow("seller", copy, ms))
    record(f"{name}: registering the copy as a new escrow", "refused", err or "REGISTERED", err is not None)
    record(f"{name}: copies on another host with their own guard file", "OBSERVED limitation", "not detectable by a local guard",
           True, observed=True)


def hash_at(h, url=vey.NODE):
    return vey.daemon("get_block_header_by_height", {"height": h}, url=url)["block_header"]["hash"]


def case_deepreorg(depth=300, lead=10):
    """Fix 1. PR 1's test made node B's chain 300 blocks LONGER, but node A had mined only a few blocks
    after the fork, so only those few were detached. Here node A mines at least `depth` blocks after the
    fork (the deposit among them) before node B overtakes it."""
    from phase3b_fixes import partition, mine_on, tx_height
    from phase3c_remaining import wait_converged
    name = f"fix1-deep-reorg-{depth}-detached"
    wallet, ms = t.setup_group(name)
    reward = escrow.block_reward()
    vey.use("seller", "main")
    vey.w("seller", "refresh")
    partition(True)
    try:
        anc_h = vey.height() - 1                      # top block both nodes share
        anc = hash_at(anc_h)
        anc_b = hash_at(anc_h, vey.NODE_B)
        dep = vey.w("seller", "transfer", {"destinations": [{"address": ms, "amount": SMALL}], "priority": 0})["tx_hash"]
        watch = escrow.DepositWatch(dep, SMALL, reward=reward)
        for _ in range(60):
            mine_on(vey.NODE, 1, miner())
            if isinstance(tx_height(dep), int):
                break
        dep_h = tx_height(dep)
        while watch.poll()[0] != "FINAL":
            mine_on(vey.NODE, 1, miner())
        need = anc_h + depth - vey.height() + 1
        if need > 0:
            mine_on(vey.NODE, need, miner())
        old_tip_h = vey.height() - 1
        old_tip = hash_at(old_tip_h)
        a_chain = {h: hash_at(h) for h in range(anc_h + 1, old_tip_h + 1)}
        state_before = watch.poll()[0]
        # s14 (Haveno): give clients of node A time to sync the old chain first, so that they too must undo
        # more than 100 blocks (s14 final0019c: Haveno's wallets lagged and never hit the limit)
        hold = int(os.environ.get("DEEPREORG_HOLD_SECS", "0"))
        if hold:
            time.sleep(hold)
        hb = mine_on(vey.NODE_B, (old_tip_h - anc_h) + lead, miner())
    finally:
        partition(False)
    conv = wait_converged(900)
    new_tip_h = vey.height() - 1
    new_tip = hash_at(new_tip_h)
    detached = sum(1 for h, hh in a_chain.items() if h > new_tip_h or hash_at(h) != hh)
    old_tip_hdr = vey.daemon("get_block_header_by_hash", {"hash": old_tip}).get("block_header", {})
    anc_still = hash_at(anc_h) == anc
    record(f"{name}: chain switch", f">= {depth} previously accepted blocks detached; ancestor kept; old tip orphaned",
           {"common_ancestor": {"height": anc_h, "hash": anc, "same_on_b": anc == anc_b}, "old_tip": {"height": old_tip_h, "hash": old_tip},
            "new_tip": {"height": new_tip_h, "hash": new_tip}, "deposit_height_on_a": dep_h, "blocks_a_mined_after_fork": len(a_chain),
            "detached": detached, "old_tip_orphan_status": old_tip_hdr.get("orphan_status"), "ancestor_still_main": anc_still,
            "converged": conv, "watch_before": state_before},
           conv and anc_still and detached >= depth and old_tip_hdr.get("orphan_status") is True and state_before == "FINAL")
    state_after, _ = watch.poll()
    # wallet2 refuses to follow a reorg deeper than max-reorg-depth (default 100 blocks): refresh throws and the
    # wallet stops syncing. Run r4 hit this and aborted (FAIL kept). Record the refusal, then do what an operator
    # would: rescan the wallet from scratch (rescan_blockchain), which also makes the guard treat it as stale.
    refusals = {}
    for p, wname in [(p, wallet) for p in P] + [("seller", "main")]:
        vey.use(p, wname)
        try:
            vey.w(p, "refresh")
            refusals[f"{p}/{wname}"] = "followed"
        except vey.RpcError as e:
            if "reorg exceeds maximum allowed depth" not in str(e):
                raise
            refusals[f"{p}/{wname}"] = "refused"
            vey.w(p, "rescan_blockchain", {"hard": True}, timeout=1800)
            # r5: after a hard rescan a multisig wallet reports "multisig, but not yet finalized" until it is
            # reopened (FAIL kept); reopen it from disk
            vey.w(p, "store")
            vey.w(p, "close_wallet")
            vey._open.pop(p, None)
            vey.use(p, wname)
            if wname == wallet:
                escrow.GUARD.set(p, wallet, False, "rescanned after a reorg deeper than max-reorg-depth")
    # A wallet refuses only if it had synced more than 100 blocks past the fork; one that was closed during the
    # partition (r5: the seller's escrow wallet) follows normally. r5 expected every wallet to refuse (test bug, kept).
    heights = {k: vey.w(k.split("/")[0], "get_height")["height"] for k in refusals if k.endswith(wallet)}
    record(f"{name}: wallets refuse a reorg deeper than 100 blocks until rescanned", "at least one wallet refuses; after rescan and reopen every escrow wallet is on the new chain",
           {"refresh": refusals, "heights_after": heights, "chain_height": vey.height()},
           "refused" in refusals.values() and all(h >= vey.height() - 1 for h in heights.values()))
    views = {}
    for p in P:
        vey.use(p, wallet)
        vey.w(p, "refresh")
        b = vey.w(p, "get_balance")
        views[p] = (b["balance"], b["unlocked_balance"])
    record(f"{name}: deposit after the reorg", "watch PAUSED_REORG; no wallet shows the deposit unlocked",
           {"watch": state_after, "reorgs": watch.reorgs, "deposit_now": tx_height(dep), "views": {k: [vey.vey(x) for x in v] for k, v in views.items()}},
           state_after == "PAUSED_REORG" and all(v[1] == 0 for v in views.values()))
    vey.settle(miner())
    for _ in range(watch.required + 5):
        st, conf = watch.poll()
        if st == "FINAL":
            break
        mine_on(vey.NODE, 1, miner())
    record(f"{name}: deposit re-mined on the new chain", "FINAL again; reorgs=1", {"state": st, "conf": conf, "reorgs": watch.reorgs, "height": tx_height(dep)},
           st == "FINAL" and watch.reorgs == 1, tx=dep)
    escrow.sync(wallet, BS)
    h, _ = pay(wallet)
    vey.settle(miner())
    record(f"{name}: trade state recovers: payout after the reorg", "CONFIRMED", f"tx={h} state={escrow.payout_state(h[0])[0]}",
           escrow.payout_state(h[0])[0] == escrow.CONFIRMED, tx=h)


SAVE_SNIPPET = """
import os, sys
sys.path.insert(0, sys.argv[1])
os.environ['ESCROW_GUARD_FILE'] = sys.argv[2]
import escrow
escrow.GUARD.set('seller', 'w', True, 'new state')
"""


def case_savecrash():
    """Fix 4: crash at each guard save stage (process killed with os._exit, like kill -9)."""
    name = "fix4-guard-save-crash"
    for stage in escrow.SignGuard.STAGES:
        d = tempfile.mkdtemp()
        path = os.path.join(d, "guard.json")
        g = escrow.SignGuard(path)
        g.register_escrow("seller", "w", "MaddrTEST")
        g.set("seller", "w", False, "old state")
        old = g._load()
        env = {**os.environ, "ESCROW_GUARD_HALT_AT": stage, "ESCROW_GUARD_FILE": path}
        r = subprocess.run([sys.executable, "-I", "-c", SAVE_SNIPPET, HERE, path], env=env, capture_output=True, text=True)
        try:
            now = escrow.SignGuard(path)._load()
            state = "old" if now == old else ("new" if now.get("seller|w", {}).get("last") == "new state" else "other")
        except escrow.RecoveryRequired as e:
            state = f"unreadable: {e}"
        leftovers = sorted(os.listdir(d))
        expect = "old" if stage in ("tmp-partial", "tmp-written") else "new"
        record(f"{name}: killed at {stage}", f"exit 77; guard loads as the {expect} state",
               f"exit={r.returncode}; loads as {state}; files={leftovers}", r.returncode == 77 and state == expect)
        shutil.rmtree(d)


CASES = {"switch": case_switch, "propose": case_propose, "guardgone": case_guardgone, "corrupt": case_corrupt,
         "rollback": case_rollback, "copy": case_copy, "savecrash": case_savecrash,
         "deepreorg": case_deepreorg}

if __name__ == "__main__":
    t.main_addresses()
    vey.use("miner", "main")
    t.MAIN_MINER = vey.w("miner", "get_address")["address"]
    for c in sys.argv[1:] or list(CASES):
        try:
            CASES[c]()
        except Exception as e:
            record(f"{c}: harness error", "case runs to completion", f"{type(e).__name__}: {str(e)[:300]}", False)
    out = os.environ.get("RESULTS_FILE", "evidence/review-fixes/results.jsonl")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "a") as f:
        for r in t.RESULTS:
            f.write(json.dumps(r) + "\n")
    fails = [r for r in t.RESULTS if r["result"] != "PASS"]
    print(f"\n{len(t.RESULTS) - len(fails)}/{len(t.RESULTS)} checks passed")
    sys.exit(1 if fails else 0)
