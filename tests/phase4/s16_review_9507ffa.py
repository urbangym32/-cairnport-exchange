"""Scenario 16 (Haveno 0030): review of 9507ffa. Isolated VEY testnet only.

  recovery <seller|buyer> <variant> [amount]   one-sided escrow; the loser's recovery (CairnportDepositRecovery 0030)
      spend     normal recovery; then every recovered output is sent to a disposable wallet (receipt, confirmations,
                unlock checked) - item 4
      feelimit  the automatic recovery-fee limit is set below the real fee: recovery waits for approval with the inputs
                reserved; a too-low approval is not enough; an adequate approval lets it finish - item 5
      reorg     the recovery spend is mined only on node A and released; node B mines a longer chain containing the
                kept deposit instead; after the reorg recovery must notice the orphaned spend and report TRAPPED; then
                the late deposit is recovered from the escrow with tools/recover_trapped.py - items 1 and 2
      reorgconf the spend is buried and recovery is held at SWEEP_CONFIRMED; node B mines a longer chain without it;
                recovery must go back to waiting (not released), and release only after the spend is mined again - item 2
  payoutguard   payout removed from both pools AND the trade wallets' records (rescanned), re-broadcast held 6 blocks,
                seller restarted meanwhile: no state revert, no replacement, the identical payout confirms - item 3
  mixedload     sustained congestion with mixed fee rates: deposits within the default limits, payout shows
                "Awaiting confirmation" with the reason, agreed amounts kept - item 6
"""
import json
import os
import sys
import time

import chain
import flow
import hv
import vey
from s15_fee_review import (FLAG_NODES, agreed_deposit, balances, chain_height, node_b_pool_tx, reason, restart_nodes,
                            tx_full, tx_info, winner)

pb = hv.pb
CASE = "s16-review-9507ffa"
TOOL = "/home/vey/haveno/tools/recover_trapped.py"  # the data volume (the image filesystem is read-only)


def status(node, tid):
    return json.loads(node.call("trades", "GetCairnportStatus", pb.GetCairnportStatusRequest(trade_id=tid)).status_json)


def rstate(node, tid):
    try:
        return status(node, tid).get("recovery_state")
    except Exception:
        return None


def log_lines(node, needle, tid):
    return hv.hexec(f"grep -h '{needle}' /home/vey/haveno/{node}/haveno.log | grep {tid.split('-')[0]} | cut -c1-300 || true").strip()


def mine_on(url, n):
    return chain.mine_on(url, n)


def converge(timeout=900):
    for _ in range(timeout // 2):
        if chain.tops_equal():
            return True
        time.sleep(2)
    return False


def one_sided_refund(tag, committed, amount, loser_opts):
    """Restart all nodes with the one-sided test flag (loser also gets loser_opts), trade, refund the committed party by
    dispute. Returns (tid, offer, nodes, dropped_hash, dropped_hex, loser_before)."""
    keep = "maker" if committed == "seller" else "taker"
    loser = "alice" if committed == "seller" else "bob"
    flag = f"-Dcairnport.test.relayOnlyDeposit={keep}"
    for k in FLAG_NODES:
        hv.node_cmd("stop", k)
    # wait for each node to exit (the arbitrator holds hundreds of trade wallets and can take minutes); a start
    # while the old process still runs never initialises ("arbitrator not initialised" in the 0033 full suite)
    for k in FLAG_NODES:
        try:
            hv.wait(lambda: not hv.hexec(f"pgrep -f '[a]ppDataDir=/home/vey/haveno/{k} ' || true").strip(), f"{k} stopped", timeout=600, every=3)
        except TimeoutError:
            pass
        hv.node_cmd("kill", k)
    for k in FLAG_NODES:
        hv.node_cmd("start", k, flag + (" " + loser_opts if k == loser and loser_opts else ""))
        hv.Node(k).ready(timeout=1800)
    arb, alice, bob = hv.Node("arbitrator"), hv.Node("alice"), hv.Node("bob")
    winner_node, loser_node = (bob, alice) if committed == "seller" else (alice, bob)
    loser_before = balances(loser_node)
    o = flow.post_offer(bob, amount)
    tid = flow.take_offer(alice, o.id).trade_id
    kept_attr = "maker_deposit_tx_id" if keep == "maker" else "taker_deposit_tx_id"
    hv.wait(lambda: (tx_info(getattr(alice.trade(tid), kept_attr)) or {}).get("height"), f"{keep} deposit mined", timeout=1200, every=10, mine_each=1)
    hv.mine(12)
    kept = hv.hexec(f"cat /home/vey/haveno/arbitrator/cairnport-test-dropped/{tid}.hex 2>/dev/null || true").split()
    dropped_hash, dropped_hex = (kept + [None, None])[:2]
    hv.log(CASE, f"{tag}: only the {committed}'s deposit is on chain; the other is kept off-chain", bool(dropped_hex) and tx_info(dropped_hash) is None,
           {"trade": tid, "dropped_deposit": dropped_hash})
    arb_sees = lambda: any(d.trade_id == tid for d in arb.call("disputes", "GetDisputes", pb.GetDisputesRequest()).disputes)
    opened = False
    for attempt in range(12):
        try:
            winner_node.call("disputes", "OpenDispute", pb.OpenDisputeRequest(trade_id=tid))
        except Exception as e:
            print("open dispute:", (getattr(e, "details", lambda: str(e))() or str(e))[:200], flush=True)
        try:
            hv.wait(arb_sees, "arbitrator sees dispute", timeout=120, every=6)
            opened = True
            break
        except TimeoutError:
            hv.mine(1)
    hv.log(CASE, f"{tag}: the {committed} opened a dispute; the arbitrator has it (the refund needs the arbitrator's ruling)", opened, {"attempts": attempt + 1})
    if not opened:
        raise RuntimeError("dispute not opened")
    arb.call("disputes", "ResolveDispute", pb.ResolveDisputeRequest(trade_id=tid, winner=winner(committed.upper()), reason=reason("OTHER"),
                                                                   summary_notes=f"s16 refund of the only committed deposit ({committed})"), timeout=900, retries=1)
    flow.until(winner_node, tid, "is_payout_published", f"{tag}: refund published", timeout=2400, mine_each=0)
    tw = winner_node.trade(tid)
    amt = int(tw.amount)
    escrow = amt + agreed_deposit(amt, o.seller_security_deposit_pct) if committed == "seller" else agreed_deposit(amt, o.buyer_security_deposit_pct)
    fee = int(tw.buyer_payout_tx_fee) + int(tw.seller_payout_tx_fee)
    got = int(tw.seller_payout_amount) if committed == "seller" else int(tw.buyer_payout_amount)
    hv.log(CASE, f"{tag}: ruling refunds the {committed}'s whole escrow minus the payout fee", got == escrow - fee, {"refund": got, "escrow": escrow, "payout_fee": fee})
    return tid, o, {"arbitrator": arb, "alice": alice, "bob": bob, "winner": winner_node, "loser": loser_node, "loser_name": loser}, dropped_hash, dropped_hex, loser_before


def spend_proof(tag, tid, st, dep_kis=None):
    h = chain_height()
    proof = []
    for ki, sh_ in st["recovery_spends"].items():
        t = tx_full(vey.NODE, sh_)
        proof.append({"deposit_input_key_image": ki, "spend_tx": sh_, "spend_tx_key_images": t and t["key_images"],
                      "height": t and t["height"], "confirmations": (h - t["height"]) if t and t["height"] else None, "fee": t and t["fee"]})
    ok = len(proof) == 1 and all(p["spend_tx_key_images"] == [p["deposit_input_key_image"]] and (p["confirmations"] or 0) >= 10 for p in proof)
    if dep_kis is not None:
        ok = ok and set(st["recovery_spends"]).issubset(set(dep_kis))
    hv.log(CASE, f"{tag}: one confirmed spend of one deposit input invalidates the deposit (0030 spends only the largest input)", ok,
           {"spends": proof, "deposit_key_images": dep_kis})
    return proof


def part_recovery(committed="seller", variant="spend", amount=None):
    loser = "alice" if committed == "seller" else "bob"
    tag = f"recovery {committed}-only {variant}"
    amounts = {"spend": 6.21, "feelimit": 6.25, "reorg": 6.29, "reorgconf": 6.33}
    disp_addr = None
    opts = ""
    if variant == "spend":
        wname = "disp-" + "".join(c for c in hv.RUN if c.isalnum())[-20:]
        vey.create("buyer", wname)
        disp_addr = vey.w("buyer", "get_address")["address"]
        opts = f"-Dcairnport.test.recoverySpendTo={disp_addr} -Dcairnport.test.recoveryHoldSec=120 -Dcairnport.test.recoveryHoldStep=sweep"
        hv.log(CASE, f"{tag}: disposable wallet created on a separate wallet-rpc", True, {"wallet": wname, "address": disp_addr[:12]})
    elif variant == "feelimit":
        # absolute cap below the real fee (0.001 VEY): the 1% cap alone did not bind when the largest input was big (-final0033 FAIL kept)
        opts = "-Dcairnport.maxRecoveryFeePct=0.01 -Dcairnport.maxRecoveryFee=0.001"
    elif variant == "reorg":
        opts = "-Dcairnport.test.recoveryHoldSec=240 -Dcairnport.test.recoveryHoldStep=sweep"
    elif variant == "reorgconf":
        opts = "-Dcairnport.test.recoveryHoldSec=300 -Dcairnport.test.recoveryHoldStep=sweep,rescan"
    try:
        tid, o, n, dropped_hash, dropped_hex, loser_before = one_sided_refund(tag, committed, float(amount) if amount else amounts[variant], opts)
        L = n["loser"]
        dep_kis = None

        if variant == "spend":
            hv.wait(lambda: log_lines(loser, "recovery holding", tid), "recovery reaches the spend step (held)", timeout=1200, every=6, mine_each=1)
            r = vey.other(vey.NODE_B, "send_raw_transaction", {"tx_as_hex": dropped_hex, "do_not_relay": True})
            dep_kis = node_b_pool_tx(dropped_hash)
            hv.log(CASE, f"{tag}: node B holds the signed deposit (unrelayed) during recovery", r.get("status") == "OK" and bool(dep_kis), {"deposit_key_images": dep_kis})
            hv.wait(lambda: rstate(L, tid) == "RELEASED", "recovery RELEASED", timeout=3600, every=8, mine_each=1)
            st = status(L, tid)
            hv.log(CASE, f"{tag}: recovery RELEASED by itself", True, st)
            spend_proof(tag, tid, st, dep_kis)
            hv.wait(lambda: status(L, tid).get("test_spends"), "recovered outputs sent to the disposable wallet", timeout=900, every=8, mine_each=1)
            st = status(L, tid)
            spends = [dict(zip(("key_image", "tx", "amount", "fee"), x.split(">"))) for x in st["test_spends"].split(",") if x]
            hv.log(CASE, f"{tag}: every recovered output (the spend's output and the released inputs) sent to the disposable wallet",
                   len(spends) >= 1, {"spends": spends})
            # wait until every test spend is mined 10+ deep (the second spend can be sent minutes after the first; -final0033
            # and -final0033b checked after a fixed 12 blocks and missed it, FAIL kept)
            def _deep():
                h0 = chain_height()
                return all(isinstance(chain.tx_where(x["tx"], vey.NODE), int) and h0 - chain.tx_where(x["tx"], vey.NODE) >= 10 for x in spends)
            hv.wait(_deep, "every test spend mined 10+ deep", timeout=1800, every=8, mine_each=1)
            vey.use("buyer", "disp-" + "".join(c for c in hv.RUN if c.isalnum())[-20:])
            vey.w("buyer", "refresh")
            tr = vey.w("buyer", "get_transfers", {"in": True}).get("in", [])
            got = {t["txid"]: t for t in tr}
            bal = vey.w("buyer", "get_balance")
            h = chain_height()
            rows = []
            for s in spends:
                t = got.get(s["tx"])
                rows.append({"tx": s["tx"], "sent": int(s["amount"]) - int(s["fee"]), "received": t and t["amount"],
                             "confirmations": t and (h - t["height"]), "unlocked": t and not t.get("locked")})
            expect = sum(int(s["amount"]) - int(s["fee"]) for s in spends)
            ok = all(r_["received"] == r_["sent"] and (r_["confirmations"] or 0) >= 10 for r_ in rows) and int(bal["unlocked_balance"]) == expect
            hv.log(CASE, f"{tag}: disposable wallet received, confirmed and unlocked every recovered output", ok,
                   {"rows": rows, "unlocked_balance": bal["unlocked_balance"], "expected": expect})
            ss = sum(int(s["amount"]) for s in spends)
            fee0 = sum(int(p["fee"] or 0) for p in [tx_full(vey.NODE, x) for x in st["recovery_spends"].values()])
            want = loser_before["balance"] - fee0 - ss
            try:  # fee0030b: Haveno's cached balance lagged the test spend by minutes (FAIL kept)
                hv.wait(lambda: balances(L)["balance"] == want, "loser balance reflects the spends", timeout=600, every=15)
            except TimeoutError:
                pass
            after = balances(L)
            hv.log(CASE, f"{tag}: loser's balance = before - recovery fee - what it sent away; reservations unchanged",
                   after["balance"] == loser_before["balance"] - fee0 - ss and after["reserved"] == loser_before["reserved"],
                   {"before": loser_before, "after": after, "recovery_fee": fee0, "sent_to_disposable": ss})
            outs = []
            for url, name in ((vey.NODE_B, "node B"), (vey.NODE, "node A")):
                r = vey.other(url, "send_raw_transaction", {"tx_as_hex": dropped_hex, "do_not_relay": False})
                outs.append({"node": name, **{k: r.get(k) for k in ("status", "reason", "double_spend")}})
            hv.mine(3)
            hv.log(CASE, f"{tag}: the kept deposit broadcast after recovery is refused as a double spend and never mined",
                   outs[1]["status"] != "OK" and tx_info(dropped_hash) is None, {"broadcast": outs})

        elif variant == "feelimit":
            hv.wait(lambda: rstate(L, tid) == "FEE_APPROVAL_NEEDED", "recovery waits for fee approval", timeout=1200, every=6, mine_each=1)
            st = status(L, tid)
            b = balances(L)
            hv.log(CASE, f"{tag}: fee above the automatic limit: recovery waits for the trader's approval, nothing spent, inputs reserved",
                   not st.get("recovery_spends") and b["reserved"] > loser_before["reserved"], {"status": st, "balances": b})
            fee = int(st["recovery_note"].split("spend fee ")[1].split(" ")[0])
            low = L.call("trades", "ApproveRecoveryFee", pb.ApproveRecoveryFeeRequest(trade_id=tid, max_fee=fee // 2))
            hv.mine(1)
            hv.wait(lambda: rstate(L, tid) == "FEE_APPROVAL_NEEDED" and "approval" in status(L, tid)["recovery_note"], "re-checked", timeout=300, every=6, mine_each=1)
            hv.log(CASE, f"{tag}: an approval below the fee is not enough (still waiting, nothing spent)", not status(L, tid).get("recovery_spends"),
                   {"approved": fee // 2, "status": status(L, tid)})
            L.call("trades", "ApproveRecoveryFee", pb.ApproveRecoveryFeeRequest(trade_id=tid, max_fee=fee * 2))
            hv.wait(lambda: rstate(L, tid) == "RELEASED", "recovery RELEASED after approval", timeout=3600, every=8, mine_each=1)
            st = status(L, tid)
            proof = spend_proof(tag, tid, st)
            hv.log(CASE, f"{tag}: after the trader approved {fee * 2}, the spend paid {proof[0]['fee']} (within the approval) and recovery released",
                   int(proof[0]["fee"]) <= fee * 2, st)

        elif variant == "reorg":
            hv.wait(lambda: log_lines(loser, "recovery holding", tid), "recovery reaches the spend step (held)", timeout=1200, every=6, mine_each=1)
            chain.partition(True)
            fork_h = chain_height()
            r = vey.other(vey.NODE_B, "send_raw_transaction", {"tx_as_hex": dropped_hex, "do_not_relay": False})
            hv.log(CASE, f"{tag}: nodes partitioned; node B has the kept deposit, node A does not", r.get("status") == "OK",
                   {"fork_height": fork_h, "node_b": {k: r.get(k) for k in ("status", "reason")}})
            hv.wait(lambda: rstate(L, tid) == "SWEEP_SENT", "recovery spend sent (to node A only)", timeout=900, every=6)
            st = status(L, tid)
            spend = list(st["recovery_spends"].values())[0]
            while rstate(L, tid) != "RELEASED":
                mine_on(vey.NODE, 1)
                time.sleep(4)
                if chain_height() > fork_h + 60:
                    break
            st_rel = status(L, tid)
            a_h = chain_height()
            hv.log(CASE, f"{tag}: on node A's chain the spend is buried and recovery RELEASED", st_rel["recovery_state"] == "RELEASED",
                   {"spend": spend, "spend_on_a": tx_full(vey.NODE, spend), "height_a": a_h, "status": st_rel})
            rel_bal = balances(L)
            hb = mine_on(vey.NODE_B, (a_h - fork_h) + 6)
            dep_b = vey.other(vey.NODE_B, "get_transactions", {"txs_hashes": [dropped_hash]}).get("txs", [{}])[0].get("block_height")
            chain.partition(False)
            conv = converge()
            dep = tx_full(vey.NODE, dropped_hash)
            sp = tx_full(vey.NODE, spend)
            hv.log(CASE, f"{tag}: node B's longer chain (with the late deposit, without the spend) replaced node A's",
                   conv and dep and dep["height"] and not (sp and sp["height"]),
                   {"node_b_height": hb, "deposit_height": dep and dep["height"], "deposit_height_on_b": dep_b, "spend_now": sp})
            hv.wait(lambda: rstate(L, tid) == "TRAPPED", "recovery notices the orphaned spend: TRAPPED", timeout=1200, every=8, mine_each=1)
            st = status(L, tid)
            orphan = log_lines(loser, "no longer in the chain\\|was mined after the escrow", tid)
            hv.log(CASE, f"{tag}: after the reorg recovery no longer treats the deposit as invalid: TRAPPED (was RELEASED)",
                   st["recovery_state"] == "TRAPPED" and "RELEASED" in st["recovery_note"], {"status": st, "log": orphan[:600]})
            hv.log(CASE, f"{tag}: the loser's escrow wallet is kept (one-sided escrow)", st.get("one_sided_escrow_kept") is True and
                   status(n["arbitrator"], tid).get("one_sided_escrow_kept") is True, None)
            trapped_recovery(tag, tid, n, dropped_hash)

        elif variant == "reorgconf":
            hv.wait(lambda: log_lines(loser, "before sweep", tid), "recovery reaches the spend step (held)", timeout=1200, every=6, mine_each=1)
            chain.partition(True)
            fork_h = chain_height()
            hv.wait(lambda: rstate(L, tid) == "SWEEP_SENT", "recovery spend sent (to node A only)", timeout=900, every=6)
            spend = list(status(L, tid)["recovery_spends"].values())[0]
            while not log_lines(loser, "before rescan", tid):
                mine_on(vey.NODE, 1)
                time.sleep(4)
                if chain_height() > fork_h + 60:
                    break
            st_c = status(L, tid)
            a_h = chain_height()
            hv.log(CASE, f"{tag}: spend buried on node A; recovery at SWEEP_CONFIRMED (held before release)", st_c["recovery_state"] == "SWEEP_CONFIRMED",
                   {"spend": spend, "spend_on_a": tx_full(vey.NODE, spend), "status": st_c})
            hb = mine_on(vey.NODE_B, (a_h - fork_h) + 6)
            chain.partition(False)
            conv = converge()
            sp = tx_full(vey.NODE, spend)
            hv.log(CASE, f"{tag}: node B's longer chain (without the spend) replaced node A's; the spend is back in the pool",
                   conv and sp is not None and sp["height"] is None, {"node_b_height": hb, "spend_now": sp})
            # fee0030b (FAIL kept): the mining in the wait below put the orphaned spend straight back into a block, so it was
            # buried again before Haveno's next step and the release was correct but the orphan was never observed. Now the
            # orphaned spend is removed from both pools before every block, so the new chain stays without it until Haveno
            # has reacted.
            def flush_spend():
                for url in (vey.NODE, vey.NODE_B):
                    try:
                        vey.call(url, "flush_txpool", {"txids": [spend]})
                    except Exception:
                        pass
            flush_spend()
            hv.wait(lambda: log_lines(loser, "checking spent state", tid) or rstate(L, tid) != "SWEEP_CONFIRMED",
                    "the held release step resumes", timeout=600, every=5)
            seen = []
            for _ in range(150):
                s_ = rstate(L, tid)
                seen.append(s_)
                if s_ in ("SWEEP_SENT", "PENDING", "TRAPPED", "FINAL"):
                    break
                flush_spend()
                mine_on(vey.NODE, 1)
                time.sleep(6)
            st = status(L, tid)
            hv.log(CASE, f"{tag}: recovery noticed the orphaned spend and went back to waiting; never RELEASED meanwhile",
                   seen[-1] in ("SWEEP_SENT", "PENDING") and "RELEASED" not in seen and "FINAL" not in seen,
                   {"states_seen": seen, "status": st, "log": log_lines(loser, "no longer in the chain", tid)[:400],
                    "reserved_again": log_lines(loser, "reorg or eviction", tid)[:300]})
            hv.wait(lambda: rstate(L, tid) == "RELEASED", "recovery RELEASED after a spend is mined on the new chain", timeout=3600, every=8, mine_each=1)
            st = status(L, tid)
            proof = spend_proof(tag, tid, st)
            hv.log(CASE, f"{tag}: released only after a spend of the input was mined and buried on the new chain",
                   proof[0]["confirmations"] is not None and proof[0]["confirmations"] >= 10,
                   {"orphaned_spend": spend, "spend_now": proof[0]["spend_tx"], "status": st})
    finally:
        try:
            chain.partition(False)
        except Exception:
            pass
        restart_nodes(FLAG_NODES)


def trapped_recovery(tag, tid, n, dropped_hash):
    """Item 1: recover the late deposit from the 2-of-3 escrow with the loser and the arbitrator (tools/recover_trapped.py)."""
    loser = n["loser_name"]
    L = n["loser"]
    dep = tx_full(vey.NODE, dropped_hash)
    hv.wait(lambda: chain_height() - (tx_full(vey.NODE, dropped_hash) or {}).get("height", 10 ** 9) >= 11, "late deposit unlocked", timeout=1200, every=6, mine_each=1)
    short = tid.split("-")[0]
    lw = hv.hexec(f"ls /home/vey/haveno/{loser}/vey_testnet/wallet/ | grep '^xmr_trade_{short}_' | grep -v '\\.' | head -1").strip()
    aw = hv.hexec(f"ls /home/vey/haveno/arbitrator/vey_testnet/wallet/ | grep '^xmr_trade_{short}_' | grep -v '\\.' | head -1").strip()
    hv.log(CASE, f"{tag}: escrow wallets of the loser and the arbitrator still exist", bool(lw) and bool(aw), {"loser": lw, "arbitrator": aw})
    to = L.call("wallets", "GetXmrPrimaryAddress", pb.GetXmrPrimaryAddressRequest()).primary_address
    before = balances(L)
    wd = f"/tmp/rt-{short}"
    hv.hexec(f"rm -rf {wd} && mkdir -p {wd}")
    pw = hv.tool_pw_env()  # 0035: the tool has no default password
    run = lambda party, args: hv.hexec(f"cd /tmp && {pw} python3 {TOOL} {args} 2>&1 | tail -6")
    lwp = f"/home/vey/haveno/{loser}/vey_testnet/wallet/{lw}"
    awp = f"/home/vey/haveno/arbitrator/vey_testnet/wallet/{aw}"
    out = {}
    out["export_loser"] = run(loser, f"export --wallet {lwp} --workdir {wd}/loser --out {wd}/loser.info")
    out["export_arbitrator"] = run("arbitrator", f"export --wallet {awp} --workdir {wd}/arb --out {wd}/arb.info")
    out["create"] = run(loser, f"create --wallet {lwp} --workdir {wd}/loser --import {wd}/arb.info --to {to} --out {wd}/recovery.txset")
    # review of 8972622: the arbitrator signs only within a fee ceiling and a minimum amount (0.01 VEY; the escrow balance
    # the arbitrator's own export shows, minus that ceiling)
    max_fee = 10 ** 10
    arb_bal = int(json.loads([l for l in out["export_arbitrator"].splitlines() if l.startswith('{"exported"')][0])["unlocked_balance"])
    out["sign_submit"] = run("arbitrator", f"sign-submit --wallet {awp} --workdir {wd}/arb --import {wd}/loser.info --txset {wd}/recovery.txset "
                                           f"--expect-to {to} --expect-deposit {dropped_hash} --max-fee {max_fee} --min-amount {arb_bal - max_fee}")
    sub = [l for l in out["sign_submit"].splitlines() if l.startswith("{\"submitted\"")]
    info = json.loads(sub[0]) if sub else None
    hv.log(CASE, f"{tag}: TRAPPED recovery: loser and arbitrator signed a payout of the late deposit from the escrow to the loser",
           bool(info and info["submitted"]), {"tool_output": out, "late_deposit": dep})
    if not info:
        return
    rh = info["submitted"][0]
    hv.wait(lambda: (tx_full(vey.NODE, rh) or {}).get("height"), "recovery tx mined", timeout=600, every=6, mine_each=1)
    hv.mine(12)
    rt = tx_full(vey.NODE, rh)
    time.sleep(30)
    after = balances(L)
    hv.log(CASE, f"{tag}: the loser received the late deposit minus the network fee, confirmed and unlocked",
           after["balance"] - before["balance"] == info["amount"] and after["available"] - before["available"] >= info["amount"],
           {"recovery_tx": rh, "height": rt and rt["height"], "amount": info["amount"], "fee": info["fee"], "before": before, "after": after})


def part_payoutguard(amount=6.37):
    """Item 3: the payout is removed from both daemon pools and from the trade wallets' records (rescan), the signed
    payout is kept by Haveno; re-broadcast is held for 6 blocks (past the 3-block revert window) and the seller is
    restarted meanwhile. Expect: no revert, no replacement, the identical payout confirms with the agreed amounts."""
    amount = float(amount)  # fee0030b: a command-line amount arrived as a string (MemoryError in the quote; FAIL kept)
    tag = "payout guard"
    n = restart_nodes(FLAG_NODES, "-Dcairnport.test.payoutRebroadcastSkipBlocks=40 -Dcairnport.test.forgetPayoutInWallet=true")  # fee0030: 6 blocks passed before Haveno polled (FAIL kept)
    alice, bob = n["alice"], n["bob"]
    try:
        o = flow.post_offer(bob, amount)
        tid = flow.take_offer(alice, o.id).trade_id
        flow.until(alice, tid, "is_deposits_unlocked", f"{tag}: deposits unlocked", timeout=1800)
        alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid), timeout=900)
        flow.until(bob, tid, "is_payment_sent", f"{tag}: seller sees payment sent", timeout=1800, mine_each=0)
        bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=1500)
        t = flow.until(alice, tid, "is_payout_published", f"{tag}: payout published", timeout=2400, mine_each=0)
        pid = t.payout_tx_id
        before = tx_full(vey.NODE, pid)
        for url in (vey.NODE, vey.NODE_B):
            vey.call(url, "flush_txpool", {"txids": [pid]})
        h0 = chain_height()
        hv.log(CASE, f"{tag}: payout removed from both nodes' pools", tx_full(vey.NODE, pid) is None and tx_full(vey.NODE_B, pid) is None,
               {"payout": pid, "before": before, "height": h0})
        mine_on(vey.NODE, 1)
        hv.wait(lambda: hv.hexec(f"grep -h 'trade wallet of .* rescanned from scratch after payout {pid}' /home/vey/haveno/*/haveno.log | wc -l").strip() not in ("", "0"),
                "trade wallets rescanned (payout record dropped)", timeout=600, every=6)
        forgot = hv.hexec(f"grep -h 'rescanned from scratch after payout {pid}' /home/vey/haveno/*/haveno.log | cut -c1-260").strip()
        hv.log(CASE, f"{tag}: the trade wallets dropped their record of the payout (test hook rescan); Haveno keeps the signed payout",
               "wallet lists it: 0" in forgot, {"log": forgot})
        states = []
        restarted = False
        guard_seen = lambda: hv.hexec(f"grep -h 'payout {pid} .*not reverting state' /home/vey/haveno/*/haveno.log | wc -l").strip() not in ("", "0")
        while chain_height() < h0 + 36 and not (restarted and guard_seen()):
            mine_on(vey.NODE, 1)
            time.sleep(40)
            states.append({"h": chain_height(), "alice": alice.trade(tid).payout_state, "bob": bob.trade(tid).payout_state if not restarted or True else None,
                           "in_pool": tx_full(vey.NODE, pid) is not None})
            if not restarted and (guard_seen() or chain_height() >= h0 + 18):
                hv.node_cmd("kill", "bob")
                time.sleep(5)
                hv.node_cmd("start", "bob", "-Dcairnport.test.payoutRebroadcastSkipBlocks=12")
                bob = hv.Node("bob")
                bob.ready(timeout=900)
                restarted = True
                states.append({"event": "seller killed and restarted while the payout was missing"})
        guard = hv.hexec(f"grep -h 'payout {pid} .*not reverting state' /home/vey/haveno/*/haveno.log | head -3 | cut -c1-260").strip()
        hv.log(CASE, f"{tag}: Haveno's revert path was reached and the guard kept the state (no revert, no new payout)", bool(guard),
               {"guard_log": guard, "states": states})
        hv.wait(lambda: "re-broadcast the identical signed transaction" in hv.hexec(f"grep 'payout {pid}' /home/vey/haveno/*/haveno.log || true"),
                "re-broadcast", timeout=900, every=6, mine_each=1)
        hv.wait(lambda: alice.trade(tid).payout_state in ("PAYOUT_CONFIRMED", "PAYOUT_UNLOCKED"), "payout confirmed", timeout=1800, every=6, mine_each=1)
        t = alice.trade(tid)
        reverted = hv.hexec(f"grep -h 'Reverting state of .* {tid}\\|Resetting missing or failed payout tx after payout error for .* {tid}' /home/vey/haveno/*/haveno.log | head -3 || true").strip()
        who = hv.hexec(f"grep -h 're-broadcast the identical signed transaction' /home/vey/haveno/*/haveno.log | grep {pid} | cut -c1-200").strip()
        kis = before["key_images"]
        spenders = vey.other(vey.NODE, "is_key_image_spent", {"key_images": kis})
        hv.log(CASE, f"{tag}: the confirmed payout is the original (same hash); no revert, no replacement; escrow spent only by it",
               t.payout_tx_id == pid and not reverted and (tx_full(vey.NODE, pid) or {}).get("height") is not None,
               {"payout": t.payout_tx_id, "rebroadcasts": who.splitlines()[:6], "revert_log": reverted, "escrow_key_images_spent": spenders.get("spent_status")})
        flow.payout_check(CASE + f" {tag}", t)
    finally:
        restart_nodes(FLAG_NODES)


def part_mixedload(amount=6.41, minutes=20):
    """Item 6: sustained congestion with mixed fee rates (tiers 1-4 mixed). Default deposit limits, trader approval of
    the quote; payout under load shows 'Awaiting confirmation' with the reason; agreed amounts are kept."""
    amount, minutes = float(amount), int(minutes)
    tag = "mixed-rate load"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    # fee0030: transactions left by earlier tests (an orphaned recovery spend and node B's unrelayed copies of dropped
    # deposits, all conflicting with mined txs) never leave the pools, so priming timed out (FAIL kept); drop them first
    for url in (vey.NODE, vey.NODE_B):
        stale = [t["id_hash"] for t in (vey.other(url, "get_transaction_pool", {}).get("transactions") or [])]
        if stale:
            vey.call(url, "flush_txpool", {"txids": stale})
            print("flushed stale pool txs", url, stale, flush=True)
    chain.Traffic.prime()
    # fee0030b: a backlog of 450 sends per block (tiers 1-3) made the clearing rate tier 4, so the deposit was refused by
    # the 0.05 VEY cap whatever the trader approved (OBSERVED rows kept). Now two phases: a mixed load that blocks can
    # still carry (tiers 1-2, 40 sends per block) while the trade is funded, then a growing tier 2-3 backlog for the
    # payout. Recipient amounts and approval limits are unchanged in both.
    traffic = chain.Traffic(block_secs=60, min_backlog=40, priorities=(1, 1, 2))
    traffic.start()
    try:
        time.sleep(240)
        pool = vey.other(vey.NODE, "get_transaction_pool_stats")["pool_stats"]
        rates = mixed_rates()
        hv.log(CASE, f"{tag}: pool holds transactions at several fee rates (phase 1)", len(rates) >= 2, {"pool_bytes": pool["bytes_total"], "txs": pool["txs_total"], "rate_counts": rates})
        qb, qa = flow.quote(bob, amount), flow.quote(alice, amount)
        hv.log(CASE, f"{tag}: quotes (tier chosen by the clearing rate)", None, {"seller": qb, "buyer": qa})
        ab, aa = int(int(qb["estimated_fee"]) * 1.25), int(int(qa["estimated_fee"]) * 1.25)
        try:
            o = flow.post_offer(bob, amount, approve=ab)
            t = flow.take_offer(alice, o.id, approve=aa)
            tid = t.trade_id
        except Exception as e:
            hv.log(CASE, f"{tag}: trade under default limits", None, {"refused": (getattr(e, "details", lambda: str(e))() or str(e))[:300]})
            return
        hv.log(CASE, f"{tag}: trade taken within the default limits with each trader's approval", True, {"trade": tid, "approved": {"seller": ab, "buyer": aa}})
        flow.until(alice, tid, "is_deposits_unlocked", f"{tag}: deposits unlocked under load", timeout=5400, mine_each=0)
        ta, tb = alice.trade(tid), bob.trade(tid)
        hv.log(CASE, f"{tag}: deposit fees within each approval", int(ta.buyer_deposit_tx_fee) <= aa and int(tb.seller_deposit_tx_fee) <= ab,
               {"buyer_fee": ta.buyer_deposit_tx_fee, "seller_fee": tb.seller_deposit_tx_fee, "approved": {"buyer": aa, "seller": ab}})
        # phase 2 (fee0030d: a 120-send backlog was cleared in about a minute; now 220, about 5 blocks of demand per block)
        traffic.priorities, traffic.min_backlog = (1, 2, 3, 3), 220
        time.sleep(420)
        r2 = mixed_rates()
        hv.log(CASE, f"{tag}: congestion raised for the payout (tiers 1-3 mixed, backlog growing)", len(r2) >= 2 and len(set(r2) | set(rates)) >= 3,
               {"rate_counts": r2, "pool": vey.other(vey.NODE, "get_transaction_pool_stats")["pool_stats"]["bytes_total"]})
        alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid), timeout=900)
        flow.until(bob, tid, "is_payment_sent", f"{tag}: seller sees payment sent", timeout=1800, mine_each=0)
        bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid), timeout=1500)
        t = flow.until(alice, tid, "is_payout_published", f"{tag}: payout published under load", timeout=2400, mine_each=0)
        samples = []
        t_end = time.time() + minutes * 60
        while time.time() < t_end:
            s = status(alice, tid)["settlement_status"]
            samples.append({"t": int(time.time()), "state": alice.trade(tid).payout_state, "status": s})
            if alice.trade(tid).payout_state in ("PAYOUT_CONFIRMED", "PAYOUT_UNLOCKED"):
                break
            time.sleep(60)
        aw = [x for x in samples if x["status"].startswith("Awaiting confirmation")]
        hv.log(CASE, f"{tag}: while the payout waits, the trade shows 'Awaiting confirmation' with the reason and no deadline",
               bool(aw) and all("No settlement time can be given" in x["status"] for x in aw), {"samples": samples[:3] + samples[-2:], "n": len(samples)})
        # fee0030d (FAIL kept): the status said the payout "pays 0 atomic units per weight unit" (no weight for a pool tx
        # from get_transactions) and so counted every pool tx as ahead of it; 0031 takes fee and weight from the pool listing
        import re
        bad = [x["status"][:200] for x in aw if re.search(r"pays 0 atomic units", x["status"])]
        hv.log(CASE, f"{tag}: the status gives the payout's real fee rate", bool(aw) and not bad, {"bad": bad[:2]})
    finally:
        traffic.stop()
    hv.wait(lambda: alice.trade(tid).payout_state in ("PAYOUT_CONFIRMED", "PAYOUT_UNLOCKED"), f"{tag}: payout confirms after the load", timeout=3600, every=10, mine_each=1)
    t = alice.trade(tid)
    hv.log(CASE, f"{tag}: payout confirmed after the load stopped", True, {"payout": t.payout_tx_id, "blocks": len(traffic.all_blocks())})
    flow.payout_check(CASE + f" {tag}", t)


def mixed_rates():
    r = vey.other(vey.NODE, "get_transaction_pool", {})
    counts = {}
    for t in r.get("transactions", []) or []:
        w = t.get("weight") or t.get("blob_size") or 1
        rate = int(t.get("fee", 0)) // w
        k = "tier4" if rate >= 200_000_000 else "tier3" if rate >= 15_000_000 else "tier2" if rate >= 4_000_000 else "tier1"
        counts[k] = counts.get(k, 0) + 1
    return counts


if __name__ == "__main__":
    part = sys.argv[1]
    {"recovery": part_recovery, "payoutguard": part_payoutguard, "mixedload": part_mixedload}[part](*sys.argv[2:])
