"""Crypto payments stage 1 on the isolated test network: VEY in escrow, payment in Bitcoin (regtest) or Monero (regtest)
sent by the buyer from her own wallet to the address in the trade contract, confirmed by hand.

  python3 -I stage1.py setup
  python3 -I stage1.py trades BTC 10      # 10 VEY/BTC trades
  python3 -I stage1.py trades XMRM 10     # 10 VEY/XMR trades
  python3 -I stage1.py refusals           # other currencies and payment methods are refused

Reuses the Phase 4/5 client (tests/phase4/hv.py, flow.py via tests/phase5/p5.py). Results go to
evidence/crypto1/results.jsonl. Alice is the buyer, Bob the seller and maker."""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "phase5"))
import p5  # noqa: E402
import paychains  # noqa: E402

hv, pb, flow = p5.hv, p5.pb, p5.flow
hv.HERE = HERE  # .setup.json lives here
hv.RESULTS = os.path.join(p5.REPO, "evidence", "crypto1", "results.jsonl")
os.makedirs(os.path.dirname(hv.RESULTS), exist_ok=True)
PRICE = {"BTC": "0.005", "XMRM": "0.02"}  # fixed test prices: BTC or XMR per VEY
CONFS = {"BTC": 3, "XMRM": 10}
UNITS = {"BTC": paychains.SAT, "XMRM": paychains.PICO}


def setup():
    nodes = {n: hv.Node(n) for n in ("arbitrator", "alice", "bob")}
    for n in nodes.values():
        n.ready()
    try:
        nodes["arbitrator"].call("disputeagents", "UnregisterDisputeAgent", pb.UnregisterDisputeAgentRequest(dispute_agent_type="arbitrator"))
    except Exception as e:
        hv.log("c1-setup", "previous arbitrator registration dropped", None, str(e)[:160])
    nodes["arbitrator"].call("disputeagents", "RegisterDisputeAgent",
                             pb.RegisterDisputeAgentRequest(dispute_agent_type="arbitrator", registration_key=hv.DEV_PRIV_KEY))
    hv.log("c1-setup", "arbitrator registered with the Cairnport testnet privilege key", True)
    pay = paychains.setup()
    alice_pay = {"BTC": paychains.btc("getnewaddress", "cairnport-alice", "bech32", wallet="alice"),
                 "XMRM": paychains.xmrw("alice", "get_address")["address"]}
    addrs = {n: nodes[n].address() for n in ("alice", "bob")}
    for n in ("alice", "bob"):
        if int(nodes[n].balances().available_balance) < 300 * hv.ATOMIC:
            p5.vey.mine_blocks(12, addrs[n])
    p5.vey.mine_blocks(65, p5.MINER_ADDR)
    hv.wait(lambda: all(int(nodes[n].balances().available_balance) >= 300 * hv.ATOMIC for n in ("alice", "bob")),
            "funded balances", timeout=1200, every=6, mine_each=1)
    hv.log("c1-setup", "buyer and seller funded with VEY", True, {n: int(nodes[n].balances().available_balance) / hv.ATOMIC for n in ("alice", "bob")})
    accounts = {}
    for n, own in (("alice", alice_pay), ("bob", pay)):
        accounts[n] = {}
        existing = {a.selected_trade_currency.code: a.id for a in nodes[n].call("paymentaccounts", "GetPaymentAccounts", pb.GetPaymentAccountsRequest()).payment_accounts}
        for code in ("BTC", "XMRM"):
            if code in existing:
                accounts[n][code] = existing[code]
                continue
            acct = nodes[n].call("paymentaccounts", "CreateCryptoCurrencyPaymentAccount", pb.CreateCryptoCurrencyPaymentAccountRequest(
                account_name=f"{n} {code} (test)", currency_code=code, address=own[code], trade_instant=False)).payment_account
            accounts[n][code] = acct.id
    hv.log("c1-setup", "payment accounts: Bitcoin regtest and Monero regtest addresses of each trader's own wallet", True, accounts)
    json.dump({"accounts": accounts, "seller_addresses": pay, "buyer_addresses": alice_pay}, open(os.path.join(HERE, ".setup.json"), "w"))


def _accounts():
    return json.load(open(os.path.join(HERE, ".setup.json")))


def trade(code, amount_vey, case):
    n = flow.nodes()
    alice, bob = n["alice"], n["bob"]
    acc = _accounts()
    approval_b = flow.default_approval(bob, amount_vey)
    offer = bob.call("offers", "PostOffer", pb.PostOfferRequest(
        currency_code=code, direction="SELL", price=PRICE[code], use_market_based_price=False,
        amount=int(amount_vey * hv.ATOMIC), min_amount=int(amount_vey * hv.ATOMIC), security_deposit_pct=0.15,
        payment_account_id=acc["accounts"]["bob"][code], approved_max_deposit_fee=approval_b), timeout=600).offer
    hv.log(case, f"seller posted a VEY/{code} offer", True, {"id": offer.id, "amount": amount_vey, "price": PRICE[code]})
    hv.wait(lambda: any(o.id == offer.id for o in alice.call("offers", "GetOffers", pb.GetOffersRequest(direction="SELL", currency_code=code)).offers),
            "offer visible to buyer", timeout=300, every=5)
    r = alice.call("trades", "TakeOffer", pb.TakeOfferRequest(offer_id=offer.id, payment_account_id=acc["accounts"]["alice"][code],
                                                            approved_max_deposit_fee=flow.default_approval(alice, amount_vey)), timeout=900, retries=1)
    if r.HasField("failure_reason") and r.failure_reason.description:
        raise RuntimeError(f"take failed: {r.failure_reason.description}")
    tid = r.trade.trade_id
    hv.log(case, "buyer took the offer", True, {"trade": tid})
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    contract = t.contract
    pay_to = contract.maker_payment_account_payload.crypto_currency_account_payload.address
    hv.log(case, "payment address in the contract is the seller's own wallet address", pay_to == acc["seller_addresses"][code],
           pay_to[:16], acc["seller_addresses"][code][:16])
    volume = t.trade_volume
    atomic = int(round(float(volume) * UNITS[code]))
    expected = int(round(amount_vey * float(PRICE[code]) * UNITS[code]))
    hv.log(case, "trade volume is amount x fixed price", abs(atomic - expected) <= 1, {"volume": volume, "atomic": atomic}, expected)
    txid = paychains.pay(code, pay_to, atomic)
    paychains.confirm(code, CONFS[code])
    hv.log(case, f"buyer paid {volume} {'XMR' if code == 'XMRM' else code} from her own wallet and it confirmed", True, {"txid": txid, "confirmations": CONFS[code]})
    alice.call("trades", "ConfirmPaymentSent", pb.ConfirmPaymentSentRequest(trade_id=tid))
    flow.until(bob, tid, "is_payment_sent", "seller sees payment sent", timeout=600, mine_each=0)
    seen = paychains.wait_seen(code, txid, pay_to, atomic, CONFS[code])
    hv.log(case, "seller's own wallet shows the full payment at the required depth", seen["enough"] and seen["confirmations"] >= CONFS[code], seen,
           {"received": f">= {atomic}", "confirmations": f">= {CONFS[code]}"})
    if not seen["enough"]:
        raise RuntimeError("seller did not receive the full payment")
    bob.call("trades", "ConfirmPaymentReceived", pb.ConfirmPaymentReceivedRequest(trade_id=tid))
    t = flow.until(bob, tid, "is_payout_published", "payout published", timeout=900)
    facts = p5.fcmp_facts(t.payout_tx_id)
    hv.log(case, "VEY payout published in FCMP++ format", p5.is_fcmp(facts), {"payout": t.payout_tx_id[:16], "rct_type": facts.get("rct_type")})
    flow.payout_check(case, t)
    hv.log(case, f"VEY/{code} trade completes", True, flow.summary(t))
    return tid


def trades(code, count):
    ok = 0
    for i in range(count):
        case = f"c1-{code.lower()}-{i + 1}"
        try:
            trade(code, 10 + i + (0.5 if code == "XMRM" else 0), case)  # distinct amounts: Haveno refuses same-amount open trades
            ok += 1
        except Exception as e:
            hv.log(case, f"VEY/{code} trade completes", False, str(e)[:400])
    hv.log("c1-summary", f"VEY/{code} trades completed", ok == count, ok, count)


def refusals():
    """Markets outside BTC and XMRM, and non-crypto payment methods, are refused when an offer is made."""
    bob = hv.Node("bob")
    acc = _accounts()
    cases = [("LTC", "crypto payment coin other than Bitcoin or Monero"), ("USD", "fiat currency")]
    for code, what in cases:
        try:
            bob.call("offers", "PostOffer", pb.PostOfferRequest(currency_code=code, direction="SELL", price="1", use_market_based_price=False,
                     amount=10 * hv.ATOMIC, min_amount=10 * hv.ATOMIC, security_deposit_pct=0.15,
                     payment_account_id=acc["accounts"]["bob"]["BTC"]), timeout=300)
            hv.log("c1-refusal", f"offer for {code} ({what}) refused", False, "accepted")
        except hv.grpc.RpcError as e:
            hv.log("c1-refusal", f"offer for {code} ({what}) refused", True, e.details()[:200])
    try:
        bob.call("paymentaccounts", "CreateCryptoCurrencyPaymentAccount", pb.CreateCryptoCurrencyPaymentAccountRequest(
            account_name="bob LTC", currency_code="LTC", address="Lg3PX8wRWmApFCoCMAsPF5P9dPHYQHEWKW", trade_instant=False))
        hv.log("c1-refusal", "payment account for LTC refused", False, "created")
    except hv.grpc.RpcError as e:
        hv.log("c1-refusal", "payment account for LTC refused", True, e.details()[:200])
    try:
        bob.call("paymentaccounts", "CreateCryptoCurrencyPaymentAccount", pb.CreateCryptoCurrencyPaymentAccountRequest(
            account_name="bob XMRM to a VEY address", currency_code="XMRM", address=bob.address(), trade_instant=False))
        hv.log("c1-refusal", "Monero payment account with a VEY address refused", False, "created")
    except hv.grpc.RpcError as e:
        hv.log("c1-refusal", "Monero payment account with a VEY address refused", True, e.details()[:200])
    methods = [m.id for m in bob.call("paymentaccounts", "GetPaymentMethods", pb.GetPaymentMethodsRequest()).payment_methods]
    hv.log("c1-refusal", "only direct crypto payment methods are offered", set(methods) <= {"BLOCK_CHAINS", "BLOCK_CHAINS_INSTANT"}, methods)
    codes = [c.id for c in bob.call("paymentaccounts", "GetCryptoCurrencyPaymentMethods", pb.GetCryptoCurrencyPaymentMethodsRequest()).payment_methods] \
        if hasattr(pb, "GetCryptoCurrencyPaymentMethodsRequest") else None
    hv.log("c1-refusal", "payment method list", None, codes)


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "setup":
        setup()
    elif what == "trades":
        trades(sys.argv[2], int(sys.argv[3]))
    elif what == "trade":
        print(trade(sys.argv[2], float(sys.argv[3]), f"c1-{sys.argv[2].lower()}-single"))
    elif what == "refusals":
        refusals()
