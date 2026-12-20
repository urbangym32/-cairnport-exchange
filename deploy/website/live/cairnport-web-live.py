#!/usr/bin/env python3
"""Cairnport website: live markets page.

Run every two minutes by cairnport-web-live.timer (deploy/website). Reads only loopback services on this
server, never the internet:
  - the Cairnport price node        http://127.0.0.1:8078/getAllMarketPrices  (it fetches prices over Tor)
  - the VEY node's restricted RPC    http://127.0.0.1:58089/get_info            (optional)
It fills the <!--CAIRNPORT-LIVE--> marker in the published markets.html and writes the result to
/var/lib/cairnport-web-live/markets.html, which nginx serves in place of the static copy. Every value is
escaped; nothing from outside is ever inserted as markup. If a source is down, the page says so.
"""
import html
import json
import os
import sys
import tempfile
import time
import urllib.request

TEMPLATE = os.environ.get("CP_TEMPLATE", "/var/www/cairnport-web/current/markets.html")
OUT = os.environ.get("CP_OUT", "/var/lib/cairnport-web-live/markets.html")
PRICE_URL = os.environ.get("CP_PRICE_URL", "http://127.0.0.1:8078/getAllMarketPrices")
VEY_URL = os.environ.get("CP_VEY_URL", "http://127.0.0.1:58089/get_info")
MARKER = "<!--CAIRNPORT-LIVE-->"

# Coins shown first, in this order; any other coin the price node knows is listed after them.
FIRST = ["BTC", "XMR", "ETH", "LTC", "BCH", "DOGE", "SOL", "ADA", "DOT", "TRX", "XRP", "USDT", "USDC", "DAI"]
FIAT = {"USD", "EUR", "GBP", "CHF", "JPY", "CAD", "AUD", "CNY", "BRL", "RUB", "INR", "KRW", "SEK", "NOK",
        "DKK", "PLN", "CZK", "HUF", "TRY", "MXN", "ARS", "ZAR", "NZD", "SGD", "HKD", "ILS", "THB", "PHP",
        "IDR", "MYR", "VND", "NGN", "KES", "UAH", "AED", "SAR", "CLP", "COP", "PEN", "TWD", "BGN", "RON"}
NAMES = {"BTC": "Bitcoin", "XMR": "Monero", "ETH": "Ether", "LTC": "Litecoin", "BCH": "Bitcoin Cash",
         "DOGE": "Dogecoin", "SOL": "Solana", "ADA": "Cardano", "DOT": "Polkadot", "TRX": "Tron",
         "XRP": "XRP", "USDT": "Tether", "USDC": "USD Coin", "DAI": "Dai"}
MAX_COINS = 24


def fetch_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # loopback only (systemd IPAddressAllow=localhost)
        return json.loads(r.read(4_000_000))


def usd_prices(data):
    """Price in USD per coin, from the price node's XMR-based rates."""
    rows = [d for d in data if isinstance(d, dict)]
    usd_per_xmr = None
    for d in rows:
        if d.get("baseCurrencyCode") == "XMR" and d.get("counterCurrencyCode") == "USD":
            usd_per_xmr = float(d["price"])
    if not usd_per_xmr or usd_per_xmr <= 0:
        return {}, None
    out = {"XMR": (usd_per_xmr, None)}
    newest = 0
    for d in rows:
        try:
            base, counter, p = str(d["baseCurrencyCode"]), str(d["counterCurrencyCode"]), float(d["price"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (base.isalnum() and counter.isalnum() and len(base) <= 10 and len(counter) <= 10):
            continue
        ts = int(d.get("timestampSec") or 0)
        newest = max(newest, ts)
        if p <= 0:
            continue
        if base == "XMR" and counter not in FIAT and counter != "XMR":
            out[counter] = (usd_per_xmr / p, ts)       # p = coin per XMR
        elif counter == "XMR" and base not in FIAT and base != "XMR":
            out[base] = (p * usd_per_xmr, ts)          # p = XMR per coin
    return out, newest or None


def fmt_usd(v):
    if v >= 1000:
        return f"${v:,.0f}"
    if v >= 1:
        return f"${v:,.2f}"
    return f"${v:.4f}"


def coin_table(prices):
    order = [c for c in FIRST if c in prices] + sorted(c for c in prices if c not in FIRST)
    order = [c for c in order if c.isalnum() and len(c) <= 10][:MAX_COINS]
    rows = []
    for c in order:
        name = NAMES.get(c, c)
        rows.append(f"<tr><td><strong>{html.escape(c)}</strong> <span class=\"muted\">{html.escape(name)}</span></td>"
                    f"<td style=\"text-align:right\">{html.escape(fmt_usd(prices[c][0]))}</td></tr>")
    return ("<div class=\"table-wrap\"><table><thead><tr><th>Coin</th><th style=\"text-align:right\">Price (USD)</th>"
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")


def build():
    now = int(time.time())
    stamp = time.strftime("%d %b %Y, %H:%M UTC", time.gmtime(now))
    parts = []

    # coin prices
    try:
        prices, newest = usd_prices(fetch_json(PRICE_URL).get("data", []))
    except Exception as e:  # noqa: BLE001 (any failure: say the source is down)
        prices, newest, err = {}, None, type(e).__name__
    else:
        err = None
    status = []
    if prices:
        age = f"{max(0, (now - newest) // 60)} min old" if newest else "age unknown"
        status.append(("Price node", "up", f"{len(prices)} coins, newest price {age}"))
        parts.append("<h2>Coin prices</h2>" + coin_table(prices) +
                     "<p class=\"muted small\" style=\"margin-top:10px\">From Cairnport's own price nodes, which ask many "
                     "exchanges over Tor and use the ones that agree. For information only; trades use the price "
                     "shown in the app when you accept.</p>")
    else:
        status.append(("Price node", "down", "no prices right now" + (f" ({err})" if err else "")))
        parts.append("<h2>Coin prices</h2><p class=\"muted\">Prices are not available right now. Try again in a few minutes.</p>")

    # VEY network
    try:
        info = fetch_json(VEY_URL, timeout=8)
        height = int(info.get("height", 0))
        diff = int(info.get("difficulty", 0))
        hashrate = diff / 120 if diff else 0
        synced = bool(info.get("synchronized", True))
        hr = f"{hashrate / 1e6:,.2f} MH/s" if hashrate >= 1e6 else f"{hashrate / 1e3:,.1f} kH/s"
        status.append(("VEY network", "up" if synced else "syncing", f"block {height:,}, about {hr} of mining"))
    except Exception:  # noqa: BLE001
        status.append(("VEY network", "unknown", "this server's VEY node is not answering on its public read-only port"))

    status.append(("Exchange markets", "up", "VEY/BTC and VEY/XMR are open in the Cairnport Exchange app"))
    status.append(("Atomic swaps", "later", "switched off on mainnet until a later release"))

    pill = {"up": "pill-launch", "down": "pill-soon", "syncing": "pill-soon", "unknown": "pill-later", "later": "pill-later"}
    srows = "".join(
        f"<tr><td>{html.escape(n)}</td><td><span class=\"pill {pill.get(s, 'pill-later')}\">{html.escape(s)}</span></td>"
        f"<td>{html.escape(t)}</td></tr>" for n, s, t in status)
    parts.insert(0, "<h2>Network status</h2><div class=\"table-wrap\"><table><thead><tr><th>Part</th><th>Status</th>"
                    "<th>Detail</th></tr></thead><tbody>" + srows + "</tbody></table></div>")
    parts.insert(0, f"<p class=\"muted\">Updated {html.escape(stamp)}. This page refreshes on the server every two "
                    f"minutes; reload to see the newest figures.</p>")
    return "\n".join(f"<div style=\"margin-bottom:32px\">{p}</div>" for p in parts)


def main():
    with open(TEMPLATE, encoding="utf-8") as f:
        page = f.read()
    if page.count(MARKER) != 1:
        sys.exit(f"{TEMPLATE}: needs exactly one {MARKER}")
    page = page.replace(MARKER, build())
    d = os.path.dirname(OUT)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".markets.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(page)
    os.chmod(tmp, 0o644)
    os.replace(tmp, OUT)


if __name__ == "__main__":
    main()
