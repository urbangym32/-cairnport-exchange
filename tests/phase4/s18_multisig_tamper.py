#!/usr/bin/env python3
"""s18 (review of f6b3f44): does the pinned VEY wallet's sign_multisig sign only what describe_transfer shows?

Source (vendor/veylorah-core, patches/haveno-monero do not touch it): wallet2::sign_multisig_tx rebuilds the transaction
from the set's construction data (tx_builder_ringct_t::init with reconstruction=true: inputs, outputs, extra and
unlock_time 0 are rewritten from sources/splitted_dsts/change_dts/extra; the fee is sources minus destinations; the
proposer's range proofs and pseudo-outputs must match the rebuilt outputs or init fails), then signs that. describe_transfer
reads the same construction data. This test checks it on the isolated testnet with a fresh 2-of-3 escrow (buyer, seller,
arbitrator wallets): each case the buyer proposes 1 VEY to its own address, the set is tampered (tests/phase4/tamper),
the seller describes and signs it.

  tx-*  the transaction inside the set is changed, construction data untouched. Expected: refused, or the signed tx is the
        untampered one (identical output keys, fee, unlock time 0, extra), and describe_transfer is unchanged.
  cd-*  the construction data is changed (what describe_transfer shows). Expected: refused; if anything is signed it must
        match the description. The tool's policy (tools/recover_trapped.py check_policy) is also run on each description.
At the end the first tampered tx-* set that signed (rebuilt by signing) is submitted: the buyer receives exactly the described
amount.

Isolated testnet only; no keys or seeds are printed.  RUN_ID=... python3 s18_multisig_tamper.py
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import vey  # noqa: E402
import phase3_multisig as t  # noqa: E402
import hv  # noqa: E402

CASE = "s18-multisig-tamper"
TAMPER = os.path.join(HERE, "tamper", "multisig_tamper")
spec = importlib.util.spec_from_file_location("recover_trapped", os.path.join(HERE, "..", "..", "tools", "recover_trapped.py"))
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)
AMOUNT = vey.ATOMIC
MODES = os.environ.get("S18_MODES", "").split(",") if os.environ.get("S18_MODES") else ["control", "tx-vout", "tx-fee", "tx-unlock", "tx-extra", "cd-dest", "cd-amount", "cd-unlock", "cd-extra", "cd-change", "cd-sources"]


def tamper(work, wallet, mode, txset_hex, other_addr=""):
    """Run the tamper program in the build image on a copy of the buyer's (proposer's) escrow wallet."""
    open(os.path.join(work, "in.hex"), "w").write(txset_hex)
    cmd = ["docker", "run", "--rm", "--network", "none", "-v", f"{work}:/w", "-v", f"{TAMPER}:/usr/local/bin/multisig_tamper:ro",
           "cairnport/vey-build:tamper", "multisig_tamper", f"/w/{wallet}", "/w/pw", mode, "/w/in.hex"]
    if mode != "inspect":
        cmd += ["/w/out.hex"] + ([other_addr] if other_addr else [])
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if out.returncode != 0:
        raise RuntimeError(f"tamper {mode}: rc={out.returncode} {out.stderr[-300:]}")
    lines = [l for l in out.stdout.splitlines() if l.startswith("{")]
    if mode == "inspect":
        return json.loads(lines[-1])
    return open(os.path.join(work, "out.hex")).read().strip()


def desc_summary(d):
    x = d[0]
    return {"recipients": [(r["address"][:12], r["amount"]) for r in x.get("recipients", [])], "fee": x.get("fee"),
            "unlock_time": x.get("unlock_time"), "change": x.get("change_amount"), "payment_id": x.get("payment_id"),
            "extra": x.get("extra", "")}


def policy(desc, to, escrow_unlocked, keys=None):
    a = types.SimpleNamespace(expect_to=to, max_fee=10 ** 10, min_amount=1)
    try:
        rt.check_policy(desc, a, escrow_unlocked, escrow_unlocked, keys)
        return "accepted"
    except SystemExit as e:
        return "refused: " + str(e)[:120]


def main():
    t.RUN = os.environ.get("RUN_ID", t.RUN)
    t.MAIN_MINER = vey.w("miner", "get_address")["address"]
    t.main_addresses()
    to, other = t.MAIN["buyer"], t.MAIN["arbitrator"]
    wallet, ms = t.setup_group("tamper")
    t.fund("tamper", wallet, ms)
    vey.use("buyer", wallet)
    vey.w("buyer", "store")  # the copy must hold the finished multisig keys
    work = tempfile.mkdtemp(prefix="s18-")
    os.chmod(work, 0o755)
    for suf in ("", ".keys"):
        subprocess.run(["docker", "cp", f"cairnport-vey-testnet-wallet-buyer-1:/home/vey/wallets/{wallet}{suf}", os.path.join(work, wallet + suf)], check=True)
    open(os.path.join(work, "pw"), "w").write(vey._password())
    for f in os.listdir(work):
        os.chmod(os.path.join(work, f), 0o644)
    vey.use("seller", wallet)
    escrow_unlocked = vey.w("seller", "get_balance")["unlocked_balance"]
    to_submit = None
    try:
        for mode in MODES:
            t.sync("tamper", wallet, ("buyer", "seller"))
            txset = t.propose(wallet, "buyer", [{"address": to, "amount": AMOUNT}])
            orig = tamper(work, wallet, "inspect", txset)["txs"][0]
            vey.use("seller", wallet)
            d_orig = vey.w("seller", "describe_transfer", {"multisig_txset": txset})["desc"]
            bad = txset if mode == "control" else tamper(work, wallet, mode, txset, other)
            # what the tamper program wrote, read back with the proposer's keys (parse runs wallet2's load checks too)
            try:
                tin = tamper(work, wallet, "inspect", bad)["txs"][0]
                tampered_view = {"extra": tin["extra"], "cd_extra": tin["cd_extra"], "cd_unlock_time": tin["cd_unlock_time"], "unlock_time": tin["unlock_time"],
                                 "fee": tin["rct_fee"], "vout_changed": tin["vout"] != orig["vout"], "cd_dsts": len(tin["cd_dsts"])}
            except RuntimeError as e:
                tampered_view = {"unreadable_with_load_checks": str(e)[-160:]}
            try:
                d = vey.w("seller", "describe_transfer", {"multisig_txset": bad})["desc"]
                dsum = desc_summary(d)
                # 0035: the escrow's own outputs are the inputs of the untampered proposal
                pol = policy(d, to, escrow_unlocked, {(x.get("pubkey") or "")[:64] for x in d_orig[0].get("sources", [])})
            except vey.RpcError as e:
                d, dsum, pol = None, {"error": str(e)[:160]}, "n/a"
            try:
                signed = vey.w("seller", "sign_multisig", {"tx_data_hex": bad})
                s = tamper(work, wallet, "inspect", signed["tx_data_hex"])["txs"][0]
                sign_out = "SIGNED"
            except vey.RpcError as e:
                signed, s, sign_out = None, None, "refused: " + str(e)[:160]
            same_as_orig = s is not None and s["vout"] == orig["vout"] and s["rct_fee"] == orig["rct_fee"] and s["unlock_time"] == 0 and s["extra"] == orig["extra"]
            if mode == "control":
                ok = s is not None and same_as_orig and d_orig == d
            elif mode.startswith("tx-"):
                ok = (s is None) or (same_as_orig and desc_summary(d_orig) == dsum)
            elif mode == "cd-sources":
                # 0035 (CR F8): an input replaced in the construction data. Either the wallet refuses the set outright
                # (describe and sign both fail: wallet2's sanity check ties sources to the tx), or the tool's policy refuses
                # the description (inputs are not the escrow's outputs) and nothing but the untampered tx is signed.
                # (The first live run expected only the second; the wallet does the first: kept as FAIL, -t0035)
                ok = (d is None and s is None) or (pol.startswith("refused") and "not outputs" in pol and (s is None or same_as_orig))
            elif mode == "cd-extra":
                # a second nonce added to the construction data: signing rebuilds extra keeping only the first nonce
                # (set_tx_extra), so the signed tx must be the untampered one; the tool's policy must refuse the description
                ok = s is None or (same_as_orig and desc_summary(d_orig)["recipients"] == dsum["recipients"] and d is not None and not rt.extra_ok(d[0].get("extra", "")))
            else:
                # construction data changed: refused, or what is signed is exactly what describe_transfer shows
                ok = s is None or (d is not None and len(d) == 1 and s["rct_fee"] == d[0].get("fee") and s["unlock_time"] == d[0].get("unlock_time") == 0
                                   and s["extra"] == d[0].get("extra") and same_as_orig and desc_summary(d_orig)["recipients"] == dsum["recipients"])
            reason = hv.sh("docker logs --since 40s cairnport-vey-testnet-wallet-seller-1 2>&1 | grep -o 'Failed to validate multisig tx data: .*' | tail -1", check=False).strip()
            if s is not None and to_submit is None and mode.startswith("tx-"):
                to_submit = signed["tx_data_hex"]
            hv.log(CASE, f"{mode}: " + ("untampered set signs; signed tx = proposed tx" if mode == "control" else
                                         "tampered tx inside the set: refused or signed as the untampered tx" if mode.startswith("tx-") else
                                         "tampered construction data: not signed"), ok,
                   {"describe_before": desc_summary(d_orig), "describe_tampered": dsum, "tool_policy_on_description": pol, "sign": sign_out, "tampered_set_as_written": tampered_view, "wallet_rpc_reason": reason if s is None else None,
                    "signed_equals_proposed": same_as_orig if s else None,
                    "signed": None if s is None else {"vout": len(s["vout"]), "fee": s["rct_fee"], "unlock_time": s["unlock_time"]},
                    "proposed": {"vout": len(orig["vout"]), "fee": orig["rct_fee"], "unlock_time": orig["unlock_time"]}})
        if to_submit:
            vey.use("buyer", "main")
            vey.w("buyer", "refresh")
            before = vey.w("buyer", "get_balance")["balance"]
            vey.use("seller", wallet)
            h = vey.w("seller", "submit_multisig", {"tx_data_hex": to_submit})["tx_hash_list"]
            vey.settle(t.MAIN_MINER)
            vey.use("buyer", "main")
            vey.w("buyer", "refresh")
            after = vey.w("buyer", "get_balance")["balance"]
            hv.log(CASE, "a signed tampered set (tx-* case that signed; the tx was rebuilt by signing) is valid on chain and pays exactly the described amount",
                   after - before == AMOUNT, {"tx": h, "received": after - before, "described": AMOUNT})
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
