#!/usr/bin/env python3
"""Crypto payments stage 5 pilot: 50 automatic trades on the isolated testnet, mixed across the two markets and the two
price modes, with the market-data API checked along the way.

    pilot5.py FIRST LAST     run trades FIRST..LAST (1-based); results go to evidence/crypto1/results.jsonl

Trade n (1..50), on fixed-price markets (switching to the open market needs a second admin's co-signature since the
admin build's stage 3; the switch itself is covered by stage4.py):
    n % 5 in (1, 2, 4)  fixed VEY/BTC at $10 per VEY (quantity-only offer, priced from the feed)
    n % 5 in (3, 0)     fixed VEY/XMR at $3 per VEY
Amounts are 10.0 + n * 0.25 VEY, so no two trades share a volume. Buyer pays from its own wallet; the nodes mark the
payment sent and release by themselves (default confirmation tiers: 3 BTC / 10 XMR at these sizes).
Env as for stage4.py (P5_DATA, JAR, ROOT_DIR, CAIRNPORT_ROOT_PASSWORD, PYTHONPATH with the gRPC stubs).
"""
import json
import os
import sys
import time
import urllib.request
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stage4 as s4  # noqa: E402

hv, pb, flow, paychains, stage1, stage2, stage3 = s4.hv, s4.pb, s4.flow, s4.paychains, s4.stage1, s4.stage2, s4.stage3
API = os.environ.get("MARKET_API", "http://127.0.0.1:18999/api/v1/")


def api(path):
    with urllib.request.urlopen(API + path, timeout=10) as r:
        return json.loads(r.read())


def kind(n):
    r = n % 5
    return {1: ("BTC", "FIXED"), 2: ("BTC", "FIXED"), 3: ("XMRM", "FIXED"), 4: ("BTC", "FIXED"), 0: ("XMRM", "FIXED")}[r]


def ensure_policy(code, mode):
    want = {("BTC", "FIXED"): "10", ("XMRM", "FIXED"): "3"}.get((code, mode))
    cur = api("markets")
    tid = "VEY_BTC" if code == "BTC" else "VEY_XMR"
    m = next(x for x in cur if x["ticker_id"] == tid)
    if m["price_mode"] == mode and (want is None or Decimal(m["fixed_usd_price"] or "0") == Decimal(want)):
        return
    if want:
        s4.policy(code, mode, want)
    else:
        s4.policy(code, mode)


def top_up(nodes):
    bob = nodes["bob"]
    if int(bob.balances().available_balance) >= 150 * hv.ATOMIC:
        return
    stage1.p5.vey.mine_blocks(12, bob.address())
    stage1.p5.vey.mine_blocks(65, stage1.p5.MINER_ADDR)
    hv.wait(lambda: int(bob.balances().available_balance) >= 150 * hv.ATOMIC, "seller topped up", timeout=1200, every=6, mine_each=1)


def one(n):
    case = f"c5-pilot-{n:02d}"
    code, mode = kind(n)
    amount = 10.0 + n * 0.25
    nodes = flow.nodes()
    alice, bob = nodes["alice"], nodes["bob"]
    top_up(nodes)
    ensure_policy(code, mode)
    if mode == "FIXED":
        offer = s4.post(bob, code, amount, True)
        want = s4.expected("10" if code == "BTC" else "3", code)
    else:
        own = stage1.PRICE[code]
        offer = s4.post(bob, code, amount, False, own)
        want = Decimal(own)
    tid = s4.take(alice, code, offer, amount)
    t = flow.until(alice, tid, "is_deposits_unlocked", "deposits unlocked", timeout=1800)
    hv.log(case, f"{mode.lower()} {'VEY/BTC' if code == 'BTC' else 'VEY/XMR'} {amount} VEY priced as expected",
           Decimal(t.price) == want, t.price, str(want))
    pay_to = t.contract.maker_payment_account_payload.crypto_currency_account_payload.address
    if code == "BTC":
        paychains.pay(code, pay_to, int(round(Decimal(t.trade_volume) * s4.SAT)))
        stage2._wait_auto(case, alice, bob, tid, paychains.btc("getnewaddress", wallet="alice"))
    else:
        txid = paychains.pay(code, pay_to, int(round(Decimal(t.trade_volume) * stage3.PICO)))
        stage3._wait_auto(case, alice, bob, tid, txid=txid)


def check_api(n):
    tick = api("tickers")
    book = api("orderbook?ticker_id=VEY_BTC&depth=10")
    trades = api("historical_trades?ticker_id=VEY_BTC&limit=5")
    ok = len(tick) == 2 and all("last_price" in t for t in tick) and "bids" in book and isinstance(trades, list)
    hv.log(f"c5-pilot-api-{n:02d}", "market-data API answers (tickers, order book, trades)", ok,
           {"tickers": [(t["ticker_id"], t["last_price"], t["base_volume"]) for t in tick], "recent_btc_trades": len(trades)})


def main(first, last):
    ok = 0
    for n in range(first, last + 1):
        try:
            one(n)
            ok += 1
        except Exception as e:  # noqa: BLE001
            hv.log(f"c5-pilot-{n:02d}", "trade completes automatically", False, str(e)[:400])
        if n % 10 == 0:
            try:
                check_api(n)
            except Exception as e:  # noqa: BLE001
                hv.log(f"c5-pilot-api-{n:02d}", "market-data API answers", False, str(e)[:300])
    hv.log("c5-pilot-summary", f"trades {first}-{last} completed automatically", ok == last - first + 1, ok, last - first + 1)


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
