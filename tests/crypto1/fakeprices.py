"""Test-only price feed on 127.0.0.1:8078 in Haveno's provider format (stage 4).

It serves Monero's USD price ("USD") and Bitcoin per Monero ("BTC"), the two entries Cairnport needs to turn the
admin's USD price per VEY into a BTC or XMR price. Values come from a JSON file so a test can move the price:
  {"USD": 150.0, "BTC": 0.0015}
A missing file or key means that entry is not served (the feed "has no price").

  python3 -I fakeprices.py [PRICES_FILE]
"""
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PRICES = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PRICES_FILE", "/home/claude/crypto1/prices.json")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not self.path.rstrip("/").endswith("getAllMarketPrices"):
            self.send_response(404)
            self.end_headers()
            return
        try:
            prices = json.load(open(PRICES))
        except (OSError, ValueError):
            prices = {}
        now = float(int(time.time() * 1000))
        data = [{"baseCurrencyCode": "XMR", "counterCurrencyCode": k, "price": float(v), "timestampMs": now}
                for k, v in prices.items() if v is not None]
        body = json.dumps({"data": data}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8078), Handler).serve_forever()
