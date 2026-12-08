#!/usr/bin/env python3
"""Testnet admin set-up for the admin build's stage 3 rules (two root keys per certificate, co-signed price switches):

    admin2.py setup                give the arbitrator's test admin the SAFETY role and a second PRICING/SAFETY admin on
                                   bob's node; every certificate is approved by a second testnet root key
    admin2.py fixed MARKET USD     arbitrator admin sets a FIXED price; bob's admin co-signs it (the switch needs two)

Env: JAR (daemon jar with CairnportAdminTool), ROOT_DIR/CAIRNPORT_ROOT_PASSWORD for root 1; root 2 is read from
ROOT2_DIR (default /mnt/project-files/admin-user/testnet-root2).
"""
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stage4 as s4  # noqa: E402

hv, flow = s4.hv, s4.flow
ROOT2 = os.environ.get("ROOT2_DIR", "/mnt/project-files/admin-user/testnet-root2")


def root_tool(root_dir, password, *args):
    env = dict(os.environ, CAIRNPORT_ROOT_PASSWORD=password)
    out = subprocess.run(["java", "-Dcairnport.testHarness=true", "-cp", os.environ["JAR"], "haveno.core.cairnport.admin.CairnportAdminTool",
                          *args, "--dir", root_dir], capture_output=True, text=True, timeout=180, env=env)
    if out.returncode != 0:
        raise RuntimeError(out.stderr[-800:])
    return re.findall(r"[A-Za-z0-9+/]{40,}={0,2}", out.stdout)[-1]


def stub(node):
    return s4.rpc.CairnportAdminStub(node.ch)


def certify(node, label, roles):
    g = s4._g()
    a = stub(node)
    st = a.GetAdminStatus(g.GetAdminStatusRequest(), metadata=node.md)
    pub = st.pub_key if st.has_key else a.CreateAdminKey(g.CreateAdminKeyRequest(password=s4.PW), metadata=node.md).pub_key
    cert = root_tool(os.environ["ROOT_DIR"], os.environ["CAIRNPORT_ROOT_PASSWORD"], "issue-cert", "--admin-pub", pub, "--label", label,
                     "--roles", roles, "--days", "30")
    approval = root_tool(os.path.join(ROOT2, "key"), open(os.path.join(ROOT2, "PASSWORD-TESTNET-ONLY")).read().strip(), "approve-cert", "--cert", cert)
    rel = a.RelayAdminRecord(g.RelayAdminRecordRequest(record_base64=approval), metadata=node.md)  # the approval goes first
    a.UnlockAdmin(g.UnlockAdminRequest(password=s4.PW), metadata=node.md)
    r = hv.wait(lambda: s4._try(lambda: a.ImportAdminCert(g.ImportAdminCertRequest(cert_base64=cert, admin_password=s4.PW), metadata=node.md)),
                f"{label} certificate imported", timeout=300, every=10)
    hv.log("c5-admin", f"{label}: certificate ({roles}) issued by root 1, approved by root 2", True,
           {"pub": pub[:12], "import": r.record.status, "approval": rel.record.status})
    return pub


def setup():
    n = flow.nodes()
    certify(n["arbitrator"], "Stage 4 test admin", "PRICING,FEES,MODERATION,SAFETY")
    certify(n["bob"], "Second test admin", "PRICING,SAFETY")


def fixed(market, usd):
    n = flow.nodes()
    g = s4._g()
    arb, bob = n["arbitrator"], n["bob"]
    a = stub(arb)
    a.UnlockAdmin(g.UnlockAdminRequest(password=s4.PW), metadata=arb.md)
    r = a.SetMarketPolicy(g.SetMarketPolicyRequest(market=market, mode="FIXED", usd_price=usd, note="pilot", admin_password=s4.PW), metadata=arb.md)
    target = r.record.hash
    time.sleep(10)
    b = stub(bob)
    b.UnlockAdmin(g.UnlockAdminRequest(password=s4.PW), metadata=bob.md)
    c = b.AdminAction(g.AdminActionRequest(type="COSIGN", body={"target": target, "reason": "pilot co-sign"}, admin_password=s4.PW), metadata=bob.md)

    def seen(node):
        ps = stub(node).GetAdminPolicies(g.GetAdminPoliciesRequest(), metadata=node.md)
        return any(m.market == market and m.mode == "FIXED" and m.record_hash == target for m in ps.markets)
    for name in ("alice", "bob"):
        hv.wait(lambda: seen(n[name]), f"{name} sees co-signed FIXED {market} ${usd}", timeout=300, every=5)
    hv.log("c5-admin", f"FIXED {market} ${usd} by one admin, co-signed by a second, in force on buyer and seller", True,
           {"record": target[:12], "cosign": c.record.status})


def _action(node, typ, body):
    g = s4._g()
    a = stub(node)
    a.UnlockAdmin(g.UnlockAdminRequest(password=s4.PW), metadata=node.md)
    return a.AdminAction(g.AdminActionRequest(type=typ, body=body, admin_password=s4.PW), metadata=node.md)


def _status(node, tid):
    g = s4._g()
    r = s4.rpc.CairnportUserStub(node.ch).GetPaymentStatus(g.GetPaymentStatusRequest(trade_id=tid), metadata=node.md, timeout=30)
    return r.trades[0].code if r.trades else None


def pause(amount_vey=9.75):
    """A fixed-price VEY/BTC trade during an emergency pause: paid and confirmed, but nothing released until the resume."""
    case = "c5-pause"
    n = flow.nodes()
    alice, bob, arb = n["alice"], n["bob"], n["arbitrator"]
    offer = s4.post(bob, "BTC", amount_vey, True)
    tid = s4.take(alice, "BTC", offer, amount_vey)
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    r = _action(arb, "PAUSE", {"scope": "BTC", "minutes": "20", "reason": "stage 5 pause test"})
    hv.log(case, "operator paused the BTC market (one SAFETY admin, 20 minutes)", r.record.status in ("APPLIED", "LOGGED"), r.record.status)
    hv.wait(lambda: s4.rpc.CairnportAdminStub(bob.ch).GetAdminPolicies(s4._g().GetAdminPoliciesRequest(), metadata=bob.md).pauses,
            "seller's node sees the pause", timeout=300, every=5)
    s4.paychains.pay("BTC", t.contract.maker_payment_account_payload.crypto_currency_account_payload.address,
                     int(round(s4.Decimal(t.trade_volume) * s4.SAT)))
    mine_to = s4.paychains.btc("getnewaddress", wallet="alice")
    for _ in range(8):
        s4.paychains.btc("generatetoaddress", 1, mine_to)
        time.sleep(12)
    tb = bob.call("trades", "GetTrade", s4.pb.GetTradeRequest(trade_id=tid)).trade
    ta = alice.call("trades", "GetTrade", s4.pb.GetTradeRequest(trade_id=tid)).trade
    st = _status(bob, tid)
    hv.log(case, "paused: payment has 8 confirmations, buyer marked it sent, seller's node released nothing and shows PAUSED",
           ta.is_payment_sent and not tb.is_payout_published and not tb.is_payment_received and st == "PAUSED",
           {"buyer_marked_sent": ta.is_payment_sent, "payout": tb.is_payout_published, "seller_status": st})
    r = _action(arb, "RESUME", {"scope": "BTC", "reason": "stage 5 pause test over"})
    hv.log(case, "operator resumed the BTC market", r.record.status in ("APPLIED", "LOGGED"), r.record.status)
    t2 = flow.until(bob, tid, "is_payout_published", "payout after resume", timeout=900)
    hv.log(case, "after the resume the seller's node released by itself", t2.is_payout_published, s4.flow.summary(t2))


if __name__ == "__main__":
    {"setup": lambda: setup(), "fixed": lambda: fixed(sys.argv[2], sys.argv[3]), "pause": lambda: pause()}[sys.argv[1]]()
