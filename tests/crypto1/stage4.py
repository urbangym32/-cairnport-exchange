"""Crypto payments stage 4 on the isolated test network: the operator's fixed or market price per market.

The arbitrator node holds a test admin key (certificate from the testnet root key in ROOT_DIR). A test price feed
(fakeprices.py on 127.0.0.1:8078) serves Monero's USD price and Bitcoin per Monero from PRICES_FILE.

  python3 -I stage4.py setup        # admin key + certificate on the arbitrator, sign-up declaration on alice and bob
  python3 -I stage4.py fixedbtc     # FIXED $10 on BTC: quantity-only offer, priced from USD at take, automatic trade
  python3 -I stage4.py fixedxmr     # FIXED $3 on XMR, same with Monero
  python3 -I stage4.py switch       # a price change removes the old offer; an accepted trade keeps its price
  python3 -I stage4.py market       # MARKET: seller sets the price, a feed price is refused
  python3 -I stage4.py nofeed       # no feed price: no fixed-price offer can be made

Env: JAR (daemon-all.jar with CairnportAdminTool), ROOT_DIR (testnet root key dir), P5_DATA, PRICES_FILE.
"""
import json
import os
import re
import subprocess
import sys
import time
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import stage1  # noqa: E402
import stage2  # noqa: E402
import stage3  # noqa: E402

hv, pb, flow, p5, paychains = stage1.hv, stage1.pb, stage1.flow, stage1.p5, stage1.paychains
import grpc_pb2_grpc as rpc  # noqa: E402  (stubs from tests/phase4/gen)

PW = "stage4-admin-password"
PRICES = os.environ.get("PRICES_FILE", "/home/claude/crypto1/prices.json")
FEED = {"USD": 150.0, "BTC": 0.0015}  # Monero = $150, 1 XMR = 0.0015 BTC, so 1 BTC = $100,000
SAT = 10 ** 8


def feed(values):
    json.dump(values, open(PRICES, "w"))
    time.sleep(70)  # Haveno asks the feed about once a minute


E2E_DIR = os.environ.get("E2E_DIR", "/mnt/project-files/admin-user/stage2/e2e")


class StatusWatch:
    """Polls the 0065 GetPaymentStatus gRPC on buyer, seller and arbitrator (empty id and this trade's id) and records
    every change, so the admin thread sees the statuses at AWAITING_PAYMENT, CONFIRMING and RELEASED."""

    def __init__(self, case, tid):
        import threading
        n = flow.nodes()
        self.case, self.tid, self.seen, self.rows, self.stop = case, tid, {}, [], False
        self.nodes = {k: n[k] for k in ("alice", "bob", "arbitrator") if k in n}
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def _poll(self):
        for name, node in self.nodes.items():
            stub = rpc.CairnportUserStub(node.ch)
            for q in ("", self.tid):
                try:
                    r = stub.GetPaymentStatus(pb.GetPaymentStatusRequest(trade_id=q), metadata=node.md, timeout=30)
                    got = [(t.trade_id, t.code, t.text) for t in r.trades if t.trade_id == self.tid]
                    val = {"found": bool(got), "code": got[0][1] if got else None, "text": got[0][2] if got else None, "listed": len(r.trades)}
                except Exception as e:  # noqa: BLE001
                    val = {"error": str(e)[:200]}
                key = (name, q or "*")
                if self.seen.get(key) != val:
                    self.seen[key] = val
                    self.rows.append({"t": time.strftime("%H:%M:%SZ", time.gmtime()), "node": name, "query": q or "(empty)", **val})

    def _run(self):
        while not self.stop:
            self._poll()
            time.sleep(4)

    def finish(self):
        self.stop = True
        self.t.join(timeout=60)
        self._poll()
        os.makedirs(E2E_DIR, exist_ok=True)
        with open(os.path.join(E2E_DIR, f"{self.case}-{self.tid[:8]}.jsonl"), "w") as f:
            for r in self.rows:
                f.write(json.dumps({"case": self.case, "trade": self.tid, **r}) + "\n")
        codes = {r["node"]: [x.get("code") for x in self.rows if x["node"] == r["node"] and x.get("query") != "(empty)"] for r in self.rows}
        hv.log(self.case, "payment status (0065 gRPC) seen on each node", all(codes.values()), codes)


def admin_stub():
    return rpc.CairnportAdminStub(flow.nodes()["arbitrator"].ch)


def user_stub(node):
    return rpc.CairnportUserStub(node.ch)


def tool(*args):
    out = subprocess.run(["java", "-Dcairnport.testHarness=true", "-cp", os.environ["JAR"], "haveno.core.cairnport.admin.CairnportAdminTool",
                          *args, "--dir", os.environ["ROOT_DIR"]], capture_output=True, text=True, timeout=180)
    if out.returncode != 0:
        raise RuntimeError(out.stderr[-800:])
    toks = re.findall(r"[A-Za-z0-9+/]{40,}={0,2}", out.stdout)
    return toks[-1]


def setup():
    n = flow.nodes()
    md = n["arbitrator"].md
    a = admin_stub()
    st = a.GetAdminStatus(_g().GetAdminStatusRequest(), metadata=md)
    if not st.has_key:
        a.CreateAdminKey(_g().CreateAdminKeyRequest(password=PW), metadata=md)
        st = a.GetAdminStatus(_g().GetAdminStatusRequest(), metadata=md)
    a.UnlockAdmin(_g().UnlockAdminRequest(password=PW), metadata=md)
    if not st.label or st.cert_problem:
        cert = tool("issue-cert", "--admin-pub", st.pub_key, "--label", "Stage 4 test admin", "--roles", "PRICING,FEES,MODERATION", "--days", "30")
        r = hv.wait(lambda: _try(lambda: a.ImportAdminCert(_g().ImportAdminCertRequest(cert_base64=cert, admin_password=PW), metadata=md)),
                    "admin certificate imported", timeout=300, every=10)
        hv.log("c4-setup", "test admin certificate imported on the arbitrator node", r is not None, r.record.status if r else None)
    for name in ("alice", "bob"):
        u = user_stub(n[name])
        d = u.GetDeclaration(_g().GetDeclarationRequest(), metadata=n[name].md)
        if not d.accepted:
            u.AcceptDeclaration(_g().AcceptDeclarationRequest(text_sha256=d.text_sha256), metadata=n[name].md)
        hv.log("c4-setup", f"{name} confirmed the sign-up declaration", user_stub(n[name]).GetDeclaration(_g().GetDeclarationRequest(), metadata=n[name].md).accepted)
    feed(FEED)


def _g():
    import grpc_pb2
    return grpc_pb2


def _try(fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        print("  not yet:", str(e)[:160], flush=True)
        return None


def policy(market, mode, usd=""):
    n = flow.nodes()
    a = admin_stub()
    a.UnlockAdmin(_g().UnlockAdminRequest(password=PW), metadata=n["arbitrator"].md)
    r = a.SetMarketPolicy(_g().SetMarketPolicyRequest(market=market, mode=mode, usd_price=usd, note="stage 4 test", admin_password=PW), metadata=n["arbitrator"].md)
    want = (mode, usd)

    def seen(node):
        ps = rpc.CairnportAdminStub(node.ch).GetAdminPolicies(_g().GetAdminPoliciesRequest(), metadata=node.md)
        return any(m.market == market and m.mode == mode and (mode != "FIXED" or Decimal(m.usd_price) == Decimal(usd)) and m.record_hash == r.record.hash
                   for m in ps.markets)
    for name in ("alice", "bob"):
        hv.wait(lambda: seen(n[name]), f"{name} sees {market} {want}", timeout=300, every=5)
    return r.record.hash


def post(node, code, amount_vey, market_based, price=""):
    acc = stage1._accounts()
    return node.call("offers", "PostOffer", pb.PostOfferRequest(
        currency_code=code, direction="SELL", price=price, use_market_based_price=market_based, market_price_margin_pct=0.0,
        amount=int(amount_vey * hv.ATOMIC), min_amount=int(amount_vey * hv.ATOMIC), security_deposit_pct=0.15,
        payment_account_id=acc["accounts"]["bob"][code], approved_max_deposit_fee=flow.default_approval(node, amount_vey)), timeout=600, retries=1).offer


def take(alice, code, offer, amount_vey):
    acc = stage1._accounts()
    hv.wait(lambda: any(o.id == offer.id for o in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code=code)).offers),
            "offer visible to buyer", timeout=300, every=5)
    time.sleep(30)
    r = alice.call("trades", "TakeOffer", pb.TakeOfferRequest(offer_id=offer.id, payment_account_id=acc["accounts"]["alice"][code],
                                                            approved_max_deposit_fee=flow.default_approval(alice, amount_vey)), timeout=900, retries=1)
    if r.HasField("failure_reason") and r.failure_reason.description:
        raise RuntimeError(f"take failed: {r.failure_reason.description}")
    return r.trade.trade_id


def expected(usd, code):
    coin_usd = Decimal(str(FEED["USD"])) if code == "XMRM" else Decimal(str(FEED["USD"])) / Decimal(str(FEED["BTC"]))
    return (Decimal(usd) / coin_usd).quantize(Decimal("0.00000001"))


def refused(fn):
    try:
        fn()
        return None
    except Exception as e:  # noqa: BLE001
        return str(e)[:200]


def _fixed_trade(code, usd, amount_vey, case):
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    policy(code, "FIXED", usd)
    err = refused(lambda: post(bob, code, amount_vey + 0.25, False, stage1.PRICE[code]))
    hv.log(case, "on a fixed-price market a seller's own price is refused", err is not None, err)
    offer = post(bob, code, amount_vey, True)
    hv.log(case, "seller posted a quantity-only offer", offer.use_market_based_price, {"id": offer.id[:12], "price_shown": offer.price})
    tid = take(alice, code, offer, amount_vey)
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    want = expected(usd, code)
    tb = bob.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    hv.log(case, f"trade priced from ${usd} per VEY at the feed's coin price", Decimal(t.price) == want and Decimal(tb.price) == want,
           {"buyer": t.price, "seller": tb.price}, str(want))
    watch = StatusWatch(case, tid)
    time.sleep(10)  # AWAITING_PAYMENT before paying
    pay_to = t.contract.maker_payment_account_payload.crypto_currency_account_payload.address
    if code == "BTC":
        atomic = int(round(Decimal(t.trade_volume) * SAT))
        paychains.pay(code, pay_to, atomic)
        stage2._wait_auto(case, alice, bob, tid, paychains.btc("getnewaddress", wallet="alice"))
    else:
        atomic = int(round(Decimal(t.trade_volume) * stage3.PICO))
        txid = paychains.pay(code, pay_to, atomic)
        stage3._wait_auto(case, alice, bob, tid, txid=txid)
    time.sleep(15)  # RELEASED
    watch.finish()
    return tid


def fixedbtc():
    _fixed_trade("BTC", "10", 50.25, "c4-fixed-btc")


def fixedxmr():
    _fixed_trade("XMRM", "3", 50.75, "c4-fixed-xmr")


def switch():
    case = "c4-switch"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    policy("BTC", "FIXED", "10")
    old = post(bob, "BTC", 51.25, True)
    accepted = post(bob, "BTC", 51.75, True)
    tid = take(alice, "BTC", accepted, 51.75)
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    price_before = t.price
    policy("BTC", "FIXED", "12")

    def gone():
        mine = bob.call("offers", "GetMyOffers", pb.GetMyOffersRequest(direction="SELL", currency_code="BTC")).offers
        return all(o.id != old.id for o in mine)
    removed = hv.wait(gone, "old-price offer removed by the seller's node", timeout=300, every=5)
    hv.log(case, "price change: the seller's offer made under the old price is removed", bool(removed), {"offer": old.id[:12]})
    seen = any(o.id == old.id for o in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code="BTC")).offers)
    hv.log(case, "the buyer no longer sees the old-price offer", not seen)
    t2 = alice.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    hv.log(case, "the trade accepted before the change keeps its price", t2.price == price_before, {"before": price_before, "after": t2.price})
    pay_to = t2.contract.maker_payment_account_payload.crypto_currency_account_payload.address
    paychains.pay("BTC", pay_to, int(round(Decimal(t2.trade_volume) * SAT)))
    stage2._wait_auto(case, alice, bob, tid, paychains.btc("getnewaddress", wallet="alice"))
    new = post(bob, "BTC", 52.25, True)
    tid2 = take(alice, "BTC", new, 52.25)
    t3 = flow.until(alice, tid2, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    hv.log(case, "a new offer is priced at the new $12", Decimal(t3.price) == expected("12", "BTC"), t3.price, str(expected("12", "BTC")))
    paychains.pay("BTC", t3.contract.maker_payment_account_payload.crypto_currency_account_payload.address, int(round(Decimal(t3.trade_volume) * SAT)))
    stage2._wait_auto(case, alice, bob, tid2, paychains.btc("getnewaddress", wallet="alice"))


def market():
    case = "c4-market"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    policy("BTC", "FIXED", "10")
    fixed = post(bob, "BTC", 53.25, True)
    policy("BTC", "MARKET")
    gone = hv.wait(lambda: all(o.id != fixed.id for o in bob.call("offers", "GetMyOffers", pb.GetMyOffersRequest(direction="SELL", currency_code="BTC")).offers),
                   "fixed-price offer removed after the switch", timeout=300, every=5)
    hv.log(case, "switch to MARKET: offers made under the fixed price are removed", bool(gone))
    err = refused(lambda: post(bob, "BTC", 53.75, True))
    hv.log(case, "on an open market a feed price is refused (VEY has no outside price)", err is not None, err)
    own = post(bob, "BTC", 54.25, False, stage1.PRICE["BTC"])
    tid = take(alice, "BTC", own, 54.25)
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    hv.log(case, "on an open market the seller's own price is used", Decimal(t.price) == Decimal(stage1.PRICE["BTC"]), t.price, stage1.PRICE["BTC"])
    paychains.pay("BTC", t.contract.maker_payment_account_payload.crypto_currency_account_payload.address, int(round(Decimal(t.trade_volume) * SAT)))
    stage2._wait_auto(case, alice, bob, tid, paychains.btc("getnewaddress", wallet="alice"))


def nofeed():
    case = "c4-nofeed"
    n = flow.nodes()
    bob = n["bob"]
    policy("BTC", "FIXED", "10")
    feed({"USD": FEED["USD"]})  # no Bitcoin price
    time.sleep(200)  # the client keeps the last BTC entry; the 2-minute USD/BTC skew rule refuses it after that
    err = refused(lambda: post(bob, "BTC", 55.25, True))
    hv.log(case, "no Bitcoin price in the feed: no fixed-price offer can be made", err is not None, err)
    feed(FEED)


def _tier_trade(code, amount_vey, price, need, case):
    """Open-market trade sized into a higher confirmation tier: the seller's node must wait for `need` confirmations."""
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    policy(code, "MARKET")
    offer = post(bob, code, amount_vey, False, price)
    tid = take(alice, code, offer, amount_vey)
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    watch = StatusWatch(case, tid)
    pay_to = t.contract.maker_payment_account_payload.crypto_currency_account_payload.address
    btc = code == "BTC"
    atomic = int(round(Decimal(t.trade_volume) * (SAT if btc else stage3.PICO)))
    paychains.pay(code, pay_to, atomic)
    mine_to = paychains.btc("getnewaddress", wallet="alice") if btc else None
    blocks, released, paid = 0, None, None
    end = time.time() + 2400
    while time.time() < end:
        ta = alice.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
        tb = bob.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
        if paid is None and ta.is_payment_sent:
            paid = blocks
        if tb.is_payout_published:
            released = blocks
            break
        if blocks < need + 6:
            if btc:
                paychains.btc("generatetoaddress", 1, mine_to)
            else:
                stage3.mine(1)
            blocks += 1
        time.sleep(12 if btc else 10)
    hv.log(case, f"{atomic} atomic {'sat' if btc else 'pico'} payment: no release before {need} confirmations",
           released is not None and released >= need, {"released_after_blocks": released, "paid_after": paid}, f">= {need}")
    time.sleep(15)
    watch.finish()


def tiers():
    # 30 VEY at 0.002 BTC = 0.06 BTC: over 0.05 BTC, so 6 confirmations (default tiers)
    _tier_trade("BTC", 30.25, "0.002", 6, "c4-tier-btc")
    # 30 VEY at 0.2 XMR = 6 XMR: over 5 XMR, so 15 confirmations
    _tier_trade("XMRM", 30.75, "0.2", 15, "c4-tier-xmr")


if __name__ == "__main__":
    globals()[sys.argv[1]]()
