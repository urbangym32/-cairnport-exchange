"""Phase 5 runbook drill: recover a TRAPPED late deposit from an FCMP++ 2-of-3 escrow with tools/recover_trapped.py
(three messages: trader create, arbitrator cosign, the trader's same create process signs and submits).

Isolated FCMP++ QA testnet on loopback only (node 127.0.0.1:38081). Disposable wallets made for this drill; no Haveno
node is involved, so the drill can run while nothing else mines. Results go to evidence/phase5/results.jsonl as case
drill-trapped-fcmp.

Usage: python3 drill_trapped.py [WORKDIR]   (default /home/claude/p5/drill)"""
import json
import os
import shutil
import subprocess
import sys
import time

import p5

hv, vey = p5.hv, p5.vey
CASE = "drill-trapped-fcmp"
BIN = "/home/claude/veylorahlab/build/p5/bin/veylorah-wallet-rpc"
TOOL = os.path.join(p5.REPO, "tools", "recover_trapped.py")
ROOT = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/p5/drill"
PW = "drill-" + os.urandom(6).hex()
PORTS = {"main": 38690, "trader": 38691, "seller": 38692, "arb": 38693}
DEPOSIT = 3 * 10 ** 12
MAX_FEE = 5 * 10 ** 10


def rpc(port, method, params=None, timeout=600):
    return vey.call(f"http://127.0.0.1:{port}", method, params, timeout)


def start_rpcs():
    procs = []
    for name, port in PORTS.items():
        d = os.path.join(ROOT, "setup", name)
        os.makedirs(d, exist_ok=True)
        procs.append(subprocess.Popen([BIN, "--testnet", "--daemon-address", "127.0.0.1:38081", "--trusted-daemon",
                                       "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", str(port), "--disable-rpc-login",
                                       "--wallet-dir", d, "--non-interactive", "--log-file", os.path.join(d, "rpc.log")],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    for port in PORTS.values():
        hv.wait(lambda: _up(port), f"wallet-rpc {port} up", timeout=120, every=2)
    return procs


def _up(port):
    try:
        rpc(port, "get_version", timeout=5)
        return True
    except Exception:
        return False


def tool(*args, check=True):
    r = subprocess.run([sys.executable, TOOL, *args, "--password-file", os.path.join(ROOT, "pw"), "--daemon",
                        "http://127.0.0.1:38081", "--rpc-bin", BIN], capture_output=True, text=True, timeout=3600)
    out = (r.stdout + r.stderr).strip()
    print(f"$ recover_trapped.py {args[0]} -> {r.returncode}\n{out[-1500:]}", flush=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"{args[0]} failed: {out[-600:]}")
    return r.returncode, out


def main():
    if os.path.exists(ROOT):
        shutil.rmtree(ROOT)
    os.makedirs(ROOT, mode=0o700)
    fd = os.open(os.path.join(ROOT, "pw"), os.O_WRONLY | os.O_CREAT, 0o600)
    os.write(fd, PW.encode())
    os.close(fd)
    procs = start_rpcs()
    try:
        run(procs)
    finally:
        for p in procs:
            p.terminate()


def run(procs):
    M, T, S, A = PORTS["main"], PORTS["trader"], PORTS["seller"], PORTS["arb"]
    rpc(M, "create_wallet", {"filename": "funder", "language": "English", "password": ""})
    funder = rpc(M, "get_address")["address"]
    # 2-of-3 escrow, the calls Haveno makes (prepare, make with own info too, exchange rounds)
    esc = {T: "trader_esc", S: "seller_esc", A: "arb_esc"}
    for p, n in esc.items():
        rpc(p, "create_wallet", {"filename": n, "language": "English", "password": PW})
    prep = {p: rpc(p, "prepare_multisig", {"enable_multisig_experimental": True})["multisig_info"] for p in esc}
    made = {p: rpc(p, "make_multisig", {"multisig_info": list(prep.values()), "threshold": 2, "password": PW}) for p in esc}
    rnd, addr = {p: made[p]["multisig_info"] for p in esc}, None
    for _ in range(4):
        if all(rpc(p, "is_multisig")["ready"] for p in esc):
            break
        nxt = {}
        for p in esc:
            r = rpc(p, "exchange_multisig_keys", {"multisig_info": [rnd[q] for q in esc if q != p], "password": PW})
            nxt[p], addr = r.get("multisig_info", ""), r.get("address") or addr
        rnd = nxt
    addr = addr or rpc(T, "get_address")["address"]
    hv.log(CASE, "2-of-3 FCMP++ escrow made (trader, seller, arbitrator)", all(rpc(p, "is_multisig")["ready"] for p in esc), {"escrow": addr[:16] + "…"})
    # fund the funder by coinbase, then the late deposit into the escrow
    vey.mine_blocks(75, funder)
    rpc(M, "refresh")
    hv.wait(lambda: int(rpc(M, "get_balance")["unlocked_balance"]) > DEPOSIT * 2, "funder unlocked", timeout=600, every=5)
    dep = rpc(M, "transfer", {"destinations": [{"address": addr, "amount": DEPOSIT}]})["tx_hash"]
    facts = p5.fcmp_facts(dep)
    hv.log(CASE, "late deposit into the escrow is FCMP++", p5.is_fcmp(facts), {"deposit": dep, **facts})
    vey.mine_blocks(12, funder)
    # as in a Haveno trade, every signer has exported once and imported the others' exports (FCMP++ needs every
    # signer's share announcement; the first drill run without this stopped at "share keys missing from 1 signer")
    for p in esc:
        rpc(p, "refresh")
    info = {p: rpc(p, "export_multisig_info")["info"] for p in esc}
    for p in esc:
        rpc(p, "import_multisig_info", {"info": [info[q] for q in esc if q != p]})
    rpc(M, "create_wallet", {"filename": "trader_main", "language": "English", "password": ""})
    trader_main = rpc(M, "get_address")["address"]
    for p in esc:
        rpc(p, "close_wallet")
    wd = {k: os.path.join(ROOT, k) for k in ("T", "A")}
    for d in wd.values():
        os.makedirs(d, mode=0o700)
    wallet = lambda p: os.path.join(ROOT, "setup", {T: "trader", A: "arb"}[p], esc[p])
    tinfo, ainfo = os.path.join(ROOT, "trader.info"), os.path.join(ROOT, "arb.info")
    txset, cos = os.path.join(ROOT, "recovery.txset"), os.path.join(ROOT, "recovery.cosigned")
    tool("export", "--wallet", wallet(T), "--workdir", wd["T"], "--out", tinfo)
    tool("export", "--wallet", wallet(A), "--workdir", wd["A"], "--out", ainfo)
    # message 1: the trader's create stays running until the arbitrator's file arrives
    create = subprocess.Popen([sys.executable, TOOL, "create", "--wallet", wallet(T), "--workdir", wd["T"], "--import", ainfo,
                               "--to", trader_main, "--out", txset, "--cosigned", cos, "--max-fee", str(MAX_FEE),
                               "--wait-minutes", "1440" if os.environ.get("DRILL_HUMAN") else "60", "--password-file", os.path.join(ROOT, "pw"),
                               "--daemon", "http://127.0.0.1:38081", "--rpc-bin", BIN],
                              stdout=open(os.path.join(ROOT, "create.out"), "w"), stderr=subprocess.STDOUT, text=True)
    hv.wait(lambda: os.path.exists(txset) and os.path.getsize(txset) > 0 or create.poll() is not None, "trader's set written", timeout=900, every=3)
    if create.poll() is not None:
        raise RuntimeError("create ended early: " + open(os.path.join(ROOT, "create.out")).read()[-800:])
    s = open(txset).read().strip()
    hv.log(CASE, "message 1: trader's set is an FCMP++ multisig set", bytes.fromhex(s[:62]) == b"Veylorah FCMP++ multisig tx set", s[:16])
    # second sweep P-6: the arbitrator's own node names each deposit's payout address (GetCairnportStatus
    # recovery_destinations); this drill's escrow is not a Haveno trade, so the binding is written as that node would
    binding = os.path.join(ROOT, "status.json")
    with open(binding, "w") as f:
        json.dump({"settlement_status": "", "recovery_destinations": {dep: trader_main}}, f)
    os.chmod(binding, 0o600)
    common = ["--wallet", wallet(A), "--workdir", wd["A"], "--import", tinfo, "--txset", txset, "--expect-deposit", dep,
              "--min-amount", str(DEPOSIT - MAX_FEE), "--binding", binding]
    # refusals before the real co-signature (none of them signs)
    rc, out = tool("sign-submit", *common, "--expect-to", trader_main, "--max-fee", str(MAX_FEE), check=False)
    hv.log(CASE, "older one-step sign-submit refuses an FCMP++ set", rc != 0 and "FCMP++ set" in out, out[-200:])
    rc, out = tool("cosign", *common, "--expect-to", funder, "--max-fee", str(MAX_FEE), "--out", cos + ".x", check=False)
    hv.log(CASE, "cosign refuses a payout to another address than the depositor's", rc != 0 and "pay only to the depositor" in out, out[-200:])
    # --min-amount must be at least the deposit minus --max-fee, so the fee case sets both (first drill run passed the
    # wide --min-amount and was refused by that rule instead: FAIL row kept)
    low = [x if x != str(DEPOSIT - MAX_FEE) else str(DEPOSIT - 1000) for x in common]
    rc, out = tool("cosign", *low, "--expect-to", trader_main, "--max-fee", "1000", "--out", cos + ".x", check=False)
    hv.log(CASE, "cosign refuses a fee above --max-fee", rc != 0 and "above --max-fee" in out, out[-200:])
    if os.environ.get("DRILL_HUMAN"):
        # operator drill: a person plays the arbitrator's operator and decides from the description alone; the trader's
        # create keeps running and finishes when the co-signed file appears (cosign is run only after their answer)
        desc = {"deposit": dep, "expect_to": trader_main, "deposit_amount": DEPOSIT, "max_fee": MAX_FEE,
                "txset": txset, "cosigned": cos, "cosign_args": common + ["--expect-to", trader_main, "--max-fee", str(MAX_FEE), "--out", cos + ".part"]}
        json.dump(desc, open(os.path.join(ROOT, "human.json"), "w"), indent=1)
        hv.log(CASE + "-human", "operator drill prepared: trader's create is waiting for the arbitrator operator's decision", None, {"deposit": dep})
        os._exit(0)  # leave the trader's create running
    # message 2: arbitrator checks and co-signs (no submit)
    tmp = cos + ".part"
    rc, out = tool("cosign", *common, "--expect-to", trader_main, "--max-fee", str(MAX_FEE), "--out", tmp, check=False)
    hv.log(CASE, "message 2: arbitrator checked the set and co-signed without submitting", rc == 0 and os.path.exists(tmp), out[-300:])
    if rc != 0:
        create.kill()
        raise RuntimeError("cosign failed")
    os.rename(tmp, cos)
    # message 3: the trader's waiting create signs and submits
    try:
        create.wait(timeout=900)
    except subprocess.TimeoutExpired:
        create.kill()
    out = open(os.path.join(ROOT, "create.out")).read()
    print(out[-2000:], flush=True)
    sub = [json.loads(l[l.index("{"):]) for l in out.splitlines() if '"submitted"' in l and "{" in l]
    ok = create.returncode == 0 and bool(sub)
    hv.log(CASE, "message 3: the trader's create process signed and submitted the recovery", ok, sub[-1] if sub else out[-300:])
    if not ok:
        raise RuntimeError("finish failed")
    txid = sub[-1]["submitted"][0]
    vey.mine_blocks(2, funder)
    facts = p5.fcmp_facts(txid)
    hv.log(CASE, "recovery tx is FCMP++ in the transaction data", p5.is_fcmp(facts), {"tx": txid, **facts})
    vey.mine_blocks(11, funder)
    rpc(M, "refresh")
    got = sum(int(t["amount"]) for t in rpc(M, "get_transfers", {"in": True}).get("in", []) if t.get("txid") == txid)
    hv.log(CASE, "trader received the whole late deposit minus the network fee", got == DEPOSIT - sub[-1]["fee"] and sub[-1]["fee"] <= MAX_FEE,
           {"received": got, "deposit": DEPOSIT, "fee": sub[-1]["fee"]})


if __name__ == "__main__":
    main()
