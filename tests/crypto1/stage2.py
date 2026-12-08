"""Crypto payments stage 2 on the isolated test network: automatic Bitcoin payments at both ends.

Bob (seller, maker) has a watch-only key (a tpub descriptor of his "bobshop" Bitcoin wallet) for his Bitcoin
payment account, in <bob data dir>/cairnport-payment-watch.json. His node gives each trade a fresh address from it.
Alice (buyer) pays from her own Bitcoin wallet. Nobody presses "payment sent" or "payment received": the buyer's
node marks the payment sent when it sees it confirmed once, and the seller's node releases the VEY when both
Bitcoin nodes (18443 and 18453) show the full amount with 3 confirmations.

  python3 -I stage2.py trades 5          # automatic VEY/BTC trades
  python3 -I stage2.py short             # underpayment: nothing happens until the rest is paid
  python3 -I stage2.py split             # second Bitcoin node cut off: no release until it sees the payment
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import stage1  # noqa: E402

hv, pb, flow, p5, paychains = stage1.hv, stage1.pb, stage1.flow, stage1.p5, stage1.paychains
CODE = "BTC"
SAT = paychains.SAT


def _descriptor():
    acct = stage1._accounts()["accounts"]["bob"][CODE]
    return json.load(open(os.path.join(os.environ["P5_DATA"], "bob", "cairnport-payment-watch.json")))[acct]


def _start(n, amount_vey, case):
    alice, bob = n["alice"], n["bob"]
    acc = stage1._accounts()
    offer = bob.call("offers", "PostOffer", pb.PostOfferRequest(
        currency_code=CODE, direction="SELL", price=stage1.PRICE[CODE], use_market_based_price=False,
        amount=int(amount_vey * hv.ATOMIC), min_amount=int(amount_vey * hv.ATOMIC), security_deposit_pct=0.15,
        payment_account_id=acc["accounts"]["bob"][CODE], approved_max_deposit_fee=flow.default_approval(bob, amount_vey)), timeout=600).offer
    hv.wait(lambda: any(o.id == offer.id for o in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code=CODE)).offers),
            "offer visible to buyer", timeout=300, every=5)
    r = alice.call("trades", "TakeOffer", pb.TakeOfferRequest(offer_id=offer.id, payment_account_id=acc["accounts"]["alice"][CODE],
                                                            approved_max_deposit_fee=flow.default_approval(alice, amount_vey)), timeout=900, retries=1)
    if r.HasField("failure_reason") and r.failure_reason.description:
        raise RuntimeError(f"take failed: {r.failure_reason.description}")
    tid = r.trade.trade_id
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    pay_to = t.contract.maker_payment_account_payload.crypto_currency_account_payload.address
    static = acc["seller_addresses"][CODE]
    hv.log(case, "contract pays to a fresh address, not the account's saved address", pay_to != static, pay_to, f"!= {static}")
    derived = paychains.btc("deriveaddresses", _descriptor(), [0, 200])
    hv.log(case, "the fresh address comes from the seller's watch-only key", pay_to in derived,
           {"index": derived.index(pay_to) if pay_to in derived else None})
    atomic = int(round(float(t.trade_volume) * SAT))
    return tid, pay_to, atomic


def _wait_auto(case, alice, bob, tid, mine_to, blocks=0):
    """Mine one block at a time; the nodes must mark paid and release on their own. blocks: already mined on the payment."""
    paid = released = None
    end = time.time() + 900
    while time.time() < end:
        ta = alice.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
        tb = bob.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
        if paid is None and ta.is_payment_sent:
            paid = blocks
        if tb.is_payout_published:
            released = blocks
            break
        if blocks < 8:
            paychains.btc("generatetoaddress", 1, mine_to)
            blocks += 1
        time.sleep(12)
    hv.log(case, "buyer's node marked the payment sent by itself", paid is not None, {"after_blocks": paid}, ">= 1")
    hv.log(case, "seller's node released the VEY by itself after 3 confirmations", released is not None and released >= 3,
           {"after_blocks": released}, ">= 3")
    if released is None:
        raise RuntimeError("no automatic release")
    t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=900)
    facts = p5.fcmp_facts(t.payout_tx_id)
    hv.log(case, "VEY payout published in FCMP++ format", p5.is_fcmp(facts), {"payout": t.payout_tx_id[:16], "rct_type": facts.get("rct_type")})
    flow.payout_check(case, t)
    hv.log(case, "automatic VEY/BTC trade completes", True, flow.summary(t))


def trade(amount_vey, case):
    n = flow.nodes()
    tid, pay_to, atomic = _start(n, amount_vey, case)
    txid = paychains.pay(CODE, pay_to, atomic)
    hv.log(case, "buyer paid from her own wallet (nobody presses a button after this)", True, {"txid": txid, "sat": atomic})
    _wait_auto(case, n["alice"], n["bob"], tid, paychains.btc("getnewaddress", wallet="alice"))
    return tid


def trades(count, start=30):
    ok = 0
    for i in range(count):
        case = f"c2-btc-{i + 1}"
        try:
            trade(start + i, case)
            ok += 1
        except Exception as e:
            hv.log(case, "automatic VEY/BTC trade completes", False, str(e)[:400])
    hv.log("c2-summary", "automatic VEY/BTC trades completed", ok == count, ok, count)


def short(amount_vey=41):
    case = "c2-short"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid, pay_to, atomic = _start(n, amount_vey, case)
    first = atomic - 1000
    paychains.pay(CODE, pay_to, first)
    paychains.btc("generatetoaddress", 5, paychains.btc("getnewaddress", wallet="alice"))
    time.sleep(60)
    ta = alice.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    tb = bob.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    hv.log(case, "1000 sat short: buyer's node does not mark paid, seller's node does not release",
           not ta.is_payment_sent and not tb.is_payout_published, {"paid": ta.is_payment_sent, "released": tb.is_payout_published})
    paychains.pay(CODE, pay_to, 1000)
    hv.log(case, "buyer paid the missing 1000 sat", True)
    _wait_auto(case, alice, bob, tid, paychains.btc("getnewaddress", wallet="alice"))  # the top-up starts at 0 confirmations


def split(amount_vey=42):
    """The second Bitcoin node is cut off before the payment: the seller must not release on one node's word."""
    case = "c2-split"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid, pay_to, atomic = _start(n, amount_vey, case)
    btc2_cli("setnetworkactive", "false")
    paychains.pay(CODE, pay_to, atomic)
    paychains.btc("generatetoaddress", 5, paychains.btc("getnewaddress", wallet="alice"))
    time.sleep(60)
    tb = bob.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    hv.log(case, "second Bitcoin node does not see the payment: no release", not tb.is_payout_published,
           {"released": tb.is_payout_published, "btc2_height": btc2_cli("getblockcount"), "btc1_height": paychains.btc("getblockcount")})
    btc2_cli("setnetworkactive", "true")
    hv.log(case, "second Bitcoin node reconnected", True)
    _wait_auto(case, alice, bob, tid, paychains.btc("getnewaddress", wallet="alice"), blocks=5)


def _state():
    return json.load(open(os.path.join(os.environ["P5_DATA"], "bob", "cairnport-payment-watch-state.json")))


def prepaid(amount_vey=43):
    """A watch key whose next address already has a payment Cairnport did not ask for (another wallet uses the key):
    the seller's node must refuse the key, not skip the address (review 3 H-1, review 4 N-4)."""
    case = "c2-prepaid"
    keys_file = os.path.join(os.environ["P5_DATA"], "bob", "cairnport-payment-watch.json")
    saved = open(keys_file).read()
    try:
        paychains.btc("createwallet", "bobshop2")
    except Exception:
        pass
    desc = next(d["desc"] for d in paychains.btc("listdescriptors", wallet="bobshop2")["descriptors"] if d["desc"].startswith("wpkh") and not d["internal"])
    acct = stage1._accounts()["accounts"]["bob"][CODE]
    victim = paychains.btc("deriveaddresses", desc, [0, 0])[0]
    paychains.pay(CODE, victim, 5000)
    paychains.btc("generatetoaddress", 1, paychains.btc("getnewaddress", wallet="alice"))
    json.dump({acct: desc}, open(keys_file, "w"))
    try:
        n = flow.nodes()
        _start(n, amount_vey, case)
        hv.log(case, "a key another wallet already uses is refused", False, "trade started")
    except Exception as e:
        msg = getattr(e, "details", lambda: str(e))()
        hv.log(case, "a key another wallet already uses is refused (trade does not start, peer sees a generic message)",
               "could not make a fresh Bitcoin address" in msg and "tpub" not in msg, msg[-200:])
    finally:
        open(keys_file, "w").write(saved)


def thirdparty(amount_vey=44):
    """The seller (or anyone) pays the trade address: the buyer's node must not mark the buyer as paid (review 3 M-1)."""
    case = "c2-thirdparty"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid, pay_to, atomic = _start(n, amount_vey, case)
    paychains.btc("sendtoaddress", pay_to, f"{atomic / SAT:.8f}", wallet="bob")
    paychains.btc("generatetoaddress", 4, paychains.btc("getnewaddress", wallet="bob"))
    time.sleep(60)
    ta = alice.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    tb = bob.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    hv.log(case, "payment from someone else: buyer's node does not mark paid, seller's node does not release",
           not ta.is_payment_sent and not tb.is_payout_published, {"paid": ta.is_payment_sent, "released": tb.is_payout_published})
    paychains.pay(CODE, pay_to, atomic)
    # the seller counts what reached the address (here the third party's 4-confirmation payment as well); it still
    # waits for the buyer's own "paid" message, which needs the buyer's payment
    _wait_auto(case, alice, bob, tid, paychains.btc("getnewaddress", wallet="alice"), blocks=4)


def distinct():
    addrs = [v["address"] for v in _state()["trades"].values()]
    hv.log("c2-distinct", "every trade got its own address", len(addrs) == len(set(addrs)), {"trades": len(addrs), "distinct": len(set(addrs))})


def btc2_cli(*args):
    import subprocess
    pw = open(os.path.join(paychains.SECRETS, "btc-rpc.pw")).read().strip()
    out = subprocess.run(["/home/claude/chains/bitcoin/build/bin/bitcoin-cli", "-regtest", "-rpcport=18453", "-rpcuser=cairnport",
                          f"-rpcpassword={pw}", *args], capture_output=True, text=True, check=True).stdout.strip()
    return out


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "trades":
        trades(int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 30)
    elif what == "trade":
        print(trade(float(sys.argv[2]), "c2-btc-single"))
    elif what == "short":
        short()
    elif what == "split":
        split()
    elif what == "prepaid":
        prepaid()
    elif what == "thirdparty":
        thirdparty()
    elif what == "distinct":
        distinct()
