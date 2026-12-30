#!/usr/bin/env python3
"""Cairnport website: live markets page.

Run every two minutes by cairnport-web-live.timer (deploy/website). Reads only loopback services on this
server, never the internet:
  - the Cairnport price node        http://127.0.0.1:8078/getAllMarketPrices  (it fetches prices over Tor)
  - the VEY node's RPC               http://127.0.0.1:58089/get_info, else 127.0.0.1:58081/get_info
                                     (read-only get_info only; optional)
  - Cairnport's market-data API      http://<onion>/api/v1/...  (optional, through this website's own Tor,
                                     SOCKS 127.0.0.1:9183, onion addresses only; set with
                                     `cairnport-website.sh market-api <onion>`)
It fills the <!--CAIRNPORT-LIVE--> marker in the published markets.html and writes the result to
/var/lib/cairnport-web-live/markets.html, which nginx serves in place of the static copy. Every value is
escaped; nothing from outside is ever inserted as markup. If a source is down, the page says so.
"""
import html
import json
import os
import sys
import re
import subprocess
import tempfile
import time
import urllib.request

TEMPLATE = os.environ.get("CP_TEMPLATE", "/var/www/cairnport-web/current/markets.html")
OUT = os.environ.get("CP_OUT", "/var/lib/cairnport-web-live/markets.html")
PRICE_URL = os.environ.get("CP_PRICE_URL", "http://127.0.0.1:8078/getAllMarketPrices")
# The restricted read-only port first; then the node's own loopback RPC, asked only the read-only get_info.
VEY_URLS = os.environ.get("CP_VEY_URLS", "http://127.0.0.1:58089/get_info http://127.0.0.1:58081/get_info").split()
MARKER = "<!--CAIRNPORT-LIVE-->"
SWAPS_FILE = os.environ.get("CP_SWAPS_FILE", "/var/www/cairnport-web/current/status/swaps.txt")
MARKET_API_FILE = os.environ.get("CP_MARKET_API_FILE", "/etc/cairnport/web/market-api.txt")
TOR_SOCKS = os.environ.get("CP_TOR_SOCKS", "127.0.0.1:9183")
ONION_RE = re.compile(r"^[a-z2-7]{56}\.onion(:[0-9]{1,5})?$")
MARKETS = [("VEY_BTC", "VEY/BTC"), ("VEY_XMR", "VEY/XMR")]
# Used only until the market-data API answers: the VEY price in USD (`cairnport-website.sh vey-price 5`).
VEY_USD_FILE = os.environ.get("CP_VEY_USD_FILE", "/etc/cairnport/web/vey-usd.txt")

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


def market_api_host():
    """The market-data API onion from market-api.txt, or None. Only a v3 onion address is accepted."""
    try:
        with open(MARKET_API_FILE, encoding="ascii") as f:
            host = f.read().strip().lower()
    except (OSError, UnicodeDecodeError):
        return None
    host = host.removeprefix("http://").split("/", 1)[0]
    return host if ONION_RE.match(host) else None


def fetch_onion_json(host, path, timeout=45):
    """GET http://<onion><path> through this website's Tor (onion addresses only), parsed as JSON."""
    out = subprocess.run(
        ["curl", "-s", "-f", "--proto", "=http", "--max-time", str(timeout), "--max-filesize", "4000000",
         "--socks5-hostname", TOR_SOCKS, "-H", "Accept: application/json", f"http://{host}{path}"],
        capture_output=True, timeout=timeout + 5, check=True)
    return json.loads(out.stdout)


def num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return f if f >= 0 and f == f and f != float("inf") else 0.0


def fmt_vey(v):
    return f"{v:,.0f} VEY" if v >= 100 else f"{v:,.2f} VEY"


def network_vey_usd(host):
    """The VEY price in USD that the network's markets use now (from /api/v1/markets), or None."""
    for m in fetch_onion_json(host, "/api/v1/markets"):
        if isinstance(m, dict) and m.get("price_mode") == "FIXED" and num(m.get("fixed_usd_price")) > 0:
            return num(m.get("fixed_usd_price"))
    return None


def file_vey_usd():
    try:
        with open(VEY_USD_FILE, encoding="ascii") as f:
            v = num(f.read().strip())
    except (OSError, UnicodeDecodeError):
        return None
    return v if 0 < v < 1_000_000 else None


def fmt_coin(v):
    return f"{v:.8f}".rstrip("0").rstrip(".") if v < 1 else f"{v:,.4f}"


def vey_price_table(usd, prices):
    rows = [("US dollar", fmt_usd(usd))]
    for c, name in (("BTC", "Bitcoin"), ("XMR", "Monero")):
        if c in prices and prices[c][0] > 0:
            rows.append((name, f"{fmt_coin(usd / prices[c][0])} {c}"))
    body = "".join(f"<tr><td>{html.escape(n)}</td><td style=\"text-align:right\"><strong>{html.escape(v)}</strong></td></tr>"
                   for n, v in rows)
    return ("<div class=\"table-wrap\"><table><thead><tr><th>1 VEY in</th><th style=\"text-align:right\">Price</th>"
            "</tr></thead><tbody>" + body + "</tbody></table></div>")


def market_activity(host, now):
    """Per market: open sell offers, open buy offers, VEY on offer, trades and VEY traded in 24 hours."""
    rows = []
    tickers = {str(t.get("ticker_id")): t for t in fetch_onion_json(host, "/api/v1/tickers") if isinstance(t, dict)}
    for tid, label in MARKETS:
        book = fetch_onion_json(host, f"/api/v1/orderbook?ticker_id={tid}&depth=500")
        asks = [a for a in book.get("asks", []) if isinstance(a, list) and len(a) >= 2]
        bids = [b for b in book.get("bids", []) if isinstance(b, list) and len(b) >= 2]
        trades = fetch_onion_json(host, f"/api/v1/historical_trades?ticker_id={tid}&limit=1000")
        day = [t for t in trades if isinstance(t, dict) and now * 1000 - int(num(t.get("trade_timestamp"))) <= 86_400_000]
        rows.append({
            "label": label,
            "sell": len(asks), "buy": len(bids),
            "on_offer": sum(num(a[1]) for a in asks) + sum(num(b[1]) for b in bids),
            "trades": len(day),
            "volume": num(tickers.get(tid, {}).get("base_volume")),
        })
    return rows


def activity_table(rows):
    body = "".join(
        f"<tr><td><strong>{html.escape(r['label'])}</strong></td>"
        f"<td style=\"text-align:right\">{r['sell']:,}</td><td style=\"text-align:right\">{r['buy']:,}</td>"
        f"<td style=\"text-align:right\">{html.escape(fmt_vey(r['on_offer']))}</td>"
        f"<td style=\"text-align:right\">{r['trades']:,}</td>"
        f"<td style=\"text-align:right\">{html.escape(fmt_vey(r['volume']))}</td></tr>" for r in rows)
    return ("<div class=\"table-wrap\"><table><thead><tr><th>Market</th><th style=\"text-align:right\">Offers to sell VEY</th>"
            "<th style=\"text-align:right\">Offers to buy VEY</th><th style=\"text-align:right\">VEY on offer</th>"
            "<th style=\"text-align:right\">Trades (24 h)</th><th style=\"text-align:right\">VEY traded (24 h)</th>"
            "</tr></thead><tbody>" + body + "</tbody></table></div>")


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
        info = None
        for url in VEY_URLS:
            try:
                info = fetch_json(url, timeout=15)
                if isinstance(info, dict) and "height" in info:
                    break
            except Exception:  # noqa: BLE001
                info = None
        if not isinstance(info, dict):
            raise ValueError("no answer")
        height = int(info.get("height", 0))
        diff = int(info.get("difficulty", 0))
        hashrate = diff / 120 if diff else 0
        synced = bool(info.get("synchronized", True))
        hr = f"{hashrate / 1e6:,.2f} MH/s" if hashrate >= 1e6 else f"{hashrate / 1e3:,.1f} kH/s"
        status.append(("VEY network", "up" if synced else "syncing", f"block {height:,}, about {hr} of mining"))
    except Exception:  # noqa: BLE001
        status.append(("VEY network", "unknown", "this server's VEY node is not answering right now"))

    # VEY price: the network's current price, from the market-data API, else the configured value
    host = market_api_host()
    vey_usd = None
    if host:
        try:
            vey_usd = network_vey_usd(host)
        except Exception:  # noqa: BLE001
            vey_usd = None
    if vey_usd is None:
        vey_usd = file_vey_usd()
    if vey_usd:
        vey_part = ("<h2>VEY price</h2>" + vey_price_table(vey_usd, prices) +
                    "<p class=\"muted small\" style=\"margin-top:10px\">Trades are at the current price on the network. "
                    "The Bitcoin and Monero figures are worked out from the coin prices below and move with them. "
                    "The app shows the exact total and every fee before you accept.</p>")
    else:
        vey_part = None

    # open offers and trades, from the market-data API (optional)
    activity = None
    if host:
        try:
            activity = market_activity(host, now)
        except Exception as e:  # noqa: BLE001
            status.append(("Market data", "down", f"the market-data service did not answer ({type(e).__name__})"))
    if activity is not None:
        offers = sum(r["sell"] + r["buy"] for r in activity)
        trades = sum(r["trades"] for r in activity)
        status.append(("Exchange markets", "up", f"VEY/BTC and VEY/XMR are open: {offers:,} open offers, "
                                                 f"{trades:,} trades in the last 24 hours"))
        parts.insert(0, "<h2>Open offers and trades</h2>" + activity_table(activity) +
                     "<p class=\"muted small\" style=\"margin-top:10px\">Counted from the offers and finished trades "
                     "the Cairnport network shares with every app. Open the Cairnport Exchange app to see each offer "
                     "and its price.</p>")
    else:
        status.append(("Exchange markets", "up", "VEY/BTC and VEY/XMR are open in the Cairnport Exchange app"))
        if host:
            parts.insert(0, "<h2>Open offers and trades</h2><p class=\"muted\">Offer and trade counts are not "
                            "available right now. Try again in a few minutes.</p>")
    try:
        with open(SWAPS_FILE, encoding="ascii") as f:
            swaps_live = f.read().strip() == "live"
    except (OSError, UnicodeDecodeError):
        swaps_live = False
    if swaps_live:
        status.append(("Atomic swaps", "up", "BTC → VEY swaps are on in Portwallet 5.1.0"))
    else:
        status.append(("Atomic swaps", "soon", "BTC → VEY swaps are in Portwallet 5.1.0 and open soon"))

    if vey_part:
        parts.insert(0, vey_part)
    pill = {"up": "pill-launch", "down": "pill-soon", "syncing": "pill-soon", "unknown": "pill-later", "later": "pill-later", "soon": "pill-soon"}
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
