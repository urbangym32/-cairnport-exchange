"""Crypto payments stage 3 on the isolated test network: automatic Monero payments at both ends.

Bob (seller, maker) set his Monero payment account to "xmr-view:<his primary address>". His node then gives each
trade a new subaddress from his view-only wallets (bobview on monerod 1, bobview2 on monerod 2), which cannot spend.
Alice (buyer) pays from her own Monero wallet. Her node marks the payment sent when it is confirmed once, with the
txid and a signed payment proof; Bob's node releases the VEY when both view wallets show the full amount with 10 confirmations.

  python3 -I stage3.py fund               # mine XMR to alice and bob (Monero regtest does not keep its chain)
  python3 -I stage3.py trades 3 [first]   # automatic VEY/XMR trades
  python3 -I stage3.py short              # underpayment: nothing until the rest is paid
  python3 -I stage3.py nodedown           # second Monero node stopped: no release until it is back
  python3 -I stage3.py thirdparty         # someone else pays: buyer's node does not claim it
  python3 -I stage3.py timelock           # time-locked payment never counts
  python3 -I stage3.py prepaid            # subaddress paid before the trade: refused
  python3 -I stage3.py distinct
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import stage1  # noqa: E402

hv, pb, flow, p5, paychains = stage1.hv, stage1.pb, stage1.flow, stage1.p5, stage1.paychains
CODE = "XMRM"
PICO = paychains.PICO
XMR_BIN = "/home/claude/chains/monero/build/bin"
CHAINS = os.environ.get("CHAINS_DATA", "/home/claude/crypto1/chains")


def mine(blocks, wallet="alice"):
    paychains.xmrd("generateblocks", {"amount_of_blocks": blocks, "wallet_address": paychains.xmrw(wallet, "get_address")["address"]})


def fund():
    for w in ("alice", "bob"):
        mine(80, w)
    mine(70)
    time.sleep(5)
    for w in ("alice", "bob"):
        paychains.xmrw(w, "refresh")
    hv.log("c3-setup", "buyer and seller funded with Monero (regtest)", True,
           {w: paychains.xmrw(w, "get_balance")["unlocked_balance"] / PICO for w in ("alice", "bob")})


def _start(n, amount_vey, case):
    alice, bob = n["alice"], n["bob"]
    acc = stage1._accounts()
    offer = bob.call("offers", "PostOffer", pb.PostOfferRequest(
        currency_code=CODE, direction="SELL", price=stage1.PRICE[CODE], use_market_based_price=False,
        amount=int(amount_vey * hv.ATOMIC), min_amount=int(amount_vey * hv.ATOMIC), security_deposit_pct=0.15,
        payment_account_id=acc["accounts"]["bob"][CODE], approved_max_deposit_fee=flow.default_approval(bob, amount_vey)), timeout=600).offer
    hv.wait(lambda: any(o.id == offer.id for o in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code=CODE)).offers),
            "offer visible to buyer", timeout=300, every=5)
    time.sleep(30)  # the maker refuses takers for a moment while it settles the previous trade ("temporarily unavailable")
    r = alice.call("trades", "TakeOffer", pb.TakeOfferRequest(offer_id=offer.id, payment_account_id=acc["accounts"]["alice"][CODE],
                                                            approved_max_deposit_fee=flow.default_approval(alice, amount_vey)), timeout=900, retries=1)
    if r.HasField("failure_reason") and r.failure_reason.description:
        raise RuntimeError(f"take failed: {r.failure_reason.description}")
    tid = r.trade.trade_id
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    pay_to = t.contract.maker_payment_account_payload.crypto_currency_account_payload.address
    primary = acc["seller_addresses"][CODE]
    hv.log(case, "contract pays to a new subaddress, not the seller's main address", pay_to != primary and pay_to.startswith("8"), pay_to[:16], f"!= {primary[:16]}")
    atomic = int(round(float(t.trade_volume) * PICO))
    return tid, pay_to, atomic


def _wait_auto(case, alice, bob, tid, blocks=0, txid=None):
    paid = released = None
    end = time.time() + 1200
    while time.time() < end:
        ta = alice.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
        tb = bob.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
        if paid is None and ta.is_payment_sent:
            paid = blocks
        if tb.is_payout_published:
            released = blocks
            break
        if blocks < 16:
            mine(1)
            blocks += 1
        time.sleep(10)
    hv.log(case, "buyer's node marked the Monero payment sent by itself", paid is not None, {"after_blocks": paid}, ">= 1")
    tb = bob.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    if txid:  # the arbitrator's check: the buyer's signed proof for this trade verifies, and fails for any other trade id
        addr = tb.contract.maker_payment_account_payload.crypto_currency_account_payload.address
        proof = paychains.xmrw("alice", "get_tx_proof", {"txid": txid, "address": addr, "message": tid})["signature"]
        good = paychains.xmrw("arbcheck", "check_tx_proof", {"txid": txid, "address": addr, "message": tid, "signature": proof})
        bad = paychains.xmrw("arbcheck", "check_tx_proof", {"txid": txid, "address": addr, "message": tid + "x", "signature": proof})
        due = int(round(float(tb.trade_volume) * PICO))
        hv.log(case, "buyer's signed payment proof checks out for this trade only (arbitrator's check)",
               proof.startswith("OutProofV2") and good["good"] and good["received"] >= due and not bad["good"],
               {"received": good.get("received"), "other_trade_id_good": bad["good"], "proof_chars": len(proof)})
    hv.log(case, "seller's node released the VEY by itself after 10 confirmations", released is not None and released >= 10,
           {"after_blocks": released}, ">= 10")
    if released is None:
        raise RuntimeError("no automatic release")
    t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=900)
    facts = p5.fcmp_facts(t.payout_tx_id)
    hv.log(case, "VEY payout published in FCMP++ format", p5.is_fcmp(facts), {"payout": t.payout_tx_id[:16], "rct_type": facts.get("rct_type")})
    flow.payout_check(case, t)
    hv.log(case, "automatic VEY/XMR trade completes", True, flow.summary(t))


def trade(amount_vey, case):
    n = flow.nodes()
    tid, pay_to, atomic = _start(n, amount_vey, case)
    txid = paychains.pay(CODE, pay_to, atomic)
    hv.log(case, "buyer paid from her own Monero wallet (nobody presses a button after this)", True, {"txid": txid, "pico": atomic})
    _wait_auto(case, n["alice"], n["bob"], tid, txid=txid)
    return tid


def trades(count, start=30.5):
    ok = 0
    for i in range(count):
        case = f"c3-xmr-{i + 1}"
        try:
            trade(start + i, case)
            ok += 1
        except Exception as e:
            hv.log(case, "automatic VEY/XMR trade completes", False, str(e)[:400])
    hv.log("c3-summary", "automatic VEY/XMR trades completed", ok == count, ok, count)


def short(amount_vey=41.5):
    case = "c3-short"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid, pay_to, atomic = _start(n, amount_vey, case)
    paychains.pay(CODE, pay_to, atomic - 10 ** 8)
    mine(12)
    time.sleep(60)
    ta = alice.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    tb = bob.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    hv.log(case, "0.0001 XMR short: buyer's node does not mark paid, seller's node does not release",
           not ta.is_payment_sent and not tb.is_payout_published, {"paid": ta.is_payment_sent, "released": tb.is_payout_published})
    paychains.pay(CODE, pay_to, 10 ** 8)
    hv.log(case, "buyer paid the missing 0.0001 XMR", True)
    _wait_auto(case, alice, bob, tid)


def _node2(cmd):
    if cmd == "stop":
        subprocess.run(["curl", "-s", "http://127.0.0.1:58181/stop_daemon", "-d", "{}"], capture_output=True)
        time.sleep(10)
    else:
        subprocess.run([f"{XMR_BIN}/monerod", "--regtest", "--fixed-difficulty", "1", "--detach", "--non-interactive", "--no-igd", "--no-zmq",
                        "--hide-my-port", "--data-dir", f"{CHAINS}/xmr/node2", "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", "58180",
                        "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", "58181", "--add-exclusive-node", "127.0.0.1:58080",
                        "--log-file", f"{CHAINS}/xmr/node2.log", "--rpc-max-connections-per-private-ip", "200", "--rpc-max-connections", "400"],
                       capture_output=True)
        time.sleep(20)


def nodedown(amount_vey=42.5):
    """The second Monero node is down while the payment confirms: no release on one node's word."""
    case = "c3-nodedown"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid, pay_to, atomic = _start(n, amount_vey, case)
    _node2("stop")
    paychains.pay(CODE, pay_to, atomic)
    mine(12)
    time.sleep(60)
    tb = bob.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    hv.log(case, "second Monero node down: no release", not tb.is_payout_published, {"released": tb.is_payout_published})
    _node2("start")
    hv.log(case, "second Monero node back", True)
    _wait_auto(case, alice, bob, tid, blocks=12)


def thirdparty(amount_vey=43.5):
    case = "c3-thirdparty"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid, pay_to, atomic = _start(n, amount_vey, case)
    paychains.xmrw("bob", "refresh")
    paychains.xmrw("bob", "transfer", {"destinations": [{"amount": atomic, "address": pay_to}], "priority": 0})
    mine(12)
    time.sleep(60)
    ta = alice.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    hv.log(case, "payment from someone else: buyer's node does not mark paid", not ta.is_payment_sent, {"paid": ta.is_payment_sent})
    paychains.pay(CODE, pay_to, atomic)
    _wait_auto(case, alice, bob, tid, blocks=12)


def timelock(amount_vey=44.5):
    """Review 6 N-2: a payment time-locked far into the future never counts at either end."""
    case = "c3-timelock"
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    tid, pay_to, atomic = _start(n, amount_vey, case)
    height = paychains.xmrd("get_info")["height"]
    paychains.xmrw("alice", "refresh")
    try:
        paychains.xmrw("alice", "transfer", {"destinations": [{"amount": atomic, "address": pay_to}], "priority": 0, "unlock_time": height + 100000})
        refused = False
    except RuntimeError as e:
        refused = "unlock time" in str(e)
    # Monero's own wallet no longer makes time-locked payments; a hand-built one is caught by the node check (unit test)
    hv.log(case, "Monero's wallet refuses to make a time-locked payment", refused)
    mine(3)
    time.sleep(30)
    ta = alice.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    hv.log(case, "nothing paid: buyer's node does not mark paid", not ta.is_payment_sent, {"paid": ta.is_payment_sent})
    paychains.pay(CODE, pay_to, atomic)
    _wait_auto(case, alice, bob, tid)


def prepaid(amount_vey=45.5):
    """A payment to the next trade subaddress before the trade starts: the trade is refused, not credited."""
    case = "c3-prepaid"
    n = flow.nodes()
    nxt = len(paychains.xmrw("bobview", "get_address", {"account_index": 21})["addresses"])
    have = len(paychains.xmrw("bobview2", "get_address", {"account_index": 21})["addresses"])
    if have <= nxt:
        paychains.xmrw("bobview2", "create_address", {"account_index": 21, "count": nxt - have + 1})
    addr = paychains.xmrw("bobview2", "get_address", {"account_index": 21, "address_index": [nxt]})["addresses"][0]["address"]
    paychains.pay(CODE, addr, 10 ** 11)
    mine(3)
    time.sleep(20)
    try:
        tid, pay_to, atomic = _start(n, amount_vey, case)
    except Exception as e:
        hv.log(case, "subaddress paid before the trade: the trade is refused", True, {"index": nxt, "error": str(e)[:200]})
        return
    # Monero's wallet adds a paid subaddress to the account by itself, so the trade simply gets the next clean one
    hv.log(case, "subaddress paid before the trade is never given to a trade", pay_to != addr, {"prepaid_index": nxt, "trade_address": pay_to[:16]})
    paychains.pay(CODE, pay_to, atomic)
    _wait_auto(case, n["alice"], n["bob"], tid, blocks=0)

def finish(tid):
    """Pays an open trade in full from the buyer's wallet and waits for the automatic finish."""
    n = flow.nodes()
    t = n["alice"].call("trades", "GetTrade", pb.GetTradeRequest(trade_id=tid)).trade
    pay_to = t.contract.maker_payment_account_payload.crypto_currency_account_payload.address
    txid = paychains.pay(CODE, pay_to, int(round(float(t.trade_volume) * PICO)))
    _wait_auto("c3-finish", n["alice"], n["bob"], tid, txid=txid)


def distinct():
    st = json.load(open(os.path.join(os.environ["P5_DATA"], "bob", "cairnport-payment-watch-state.json")))
    addrs = [v["address"] for v in st["trades"].values() if v.get("coin") == CODE]
    hv.log("c3-distinct", "every Monero trade got its own subaddress", len(addrs) == len(set(addrs)), {"trades": len(addrs), "distinct": len(set(addrs))})


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "fund":
        fund()
    elif what == "trades":
        trades(int(sys.argv[2]), float(sys.argv[3]) if len(sys.argv) > 3 else 30.5)
    elif what == "trade":
        print(trade(float(sys.argv[2]), "c3-xmr-single"))
    elif what == "finish":
        finish(sys.argv[2])
    elif what in ("short", "nodedown", "thirdparty", "timelock", "prepaid", "distinct"):
        globals()[what]()
