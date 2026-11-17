#!/usr/bin/env python3
"""Cairnport rollback witness: an external monotonic counter for the Haveno guard (testnet reference).

Run it on a host the trading node does not control. Each Haveno node writes its guard state for each trade as
PUT /v1/<node>/<trade> {"base": <seq it last saw acknowledged>, "seq": <new seq>, "digest": ..., "payouts": ...}.
The write is a compare-and-set: it is accepted only when the stored seq equals "base" (or the body repeats the
stored seq and digest), and then fsync'd before the reply. So a node restored from an old backup, or a copy of
it on another host, cannot overwrite a newer state: it gets 409 and the guard stops signing until recovery.
GET /v1/<node>/<trade> returns the stored entry (404 when none).
Authentication: --node-tokens FILE (JSON {"<node>": "<sha256 of that node's token>"}) gives each node its
own credential, and a node may read and write only its own records (403 otherwise); the witness keeps only
hashes. --token-file (one shared token) is the older testnet mode.
Usage: witness.py --dir DATA --bind 0.0.0.0 --port 48100 [--node-tokens FILE | --token-file FILE]
"""
import argparse
import hashlib
import hmac
import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NAME = re.compile(r"^/v1/([A-Za-z0-9._-]{1,64})/([A-Za-z0-9._-]{1,128})$")
LOCK = threading.Lock()
ARGS = None
TOKEN = ""
NODE_TOKENS = {}


def path_for(node, trade):
    return os.path.join(ARGS.dir, node, trade + ".json")


def load(node, trade):
    try:
        with open(path_for(node, trade)) as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def store(node, trade, entry):
    p = path_for(node, trade)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(entry, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)
    fd = os.open(os.path.dirname(p), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body=None):
        data = json.dumps(body if body is not None else {}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def target(self):
        auth = self.headers.get("Authorization", "")
        if TOKEN and not hmac.compare_digest(auth, "Bearer " + TOKEN):
            self.reply(401, {"error": "unauthorised"})
            return None
        m = NAME.match(self.path)
        if not m:
            self.reply(404, {"error": "not found"})
            return None
        if NODE_TOKENS:
            presented = hashlib.sha256(auth[len("Bearer "):].encode()).hexdigest() if auth.startswith("Bearer ") else ""
            owner = next((n for n, h in NODE_TOKENS.items() if hmac.compare_digest(h, presented)), None)
            if owner is None:
                self.reply(401, {"error": "unauthorised"})
                return None
            if owner != m.group(1):
                self.reply(403, {"error": "a node may only use its own records"})
                return None
        return m.group(1), m.group(2)

    def do_GET(self):
        t = self.target()
        if t is None:
            return
        with LOCK:
            e = load(*t)
        self.reply(200, e) if e else self.reply(404, {"error": "no entry"})

    def do_PUT(self):
        t = self.target()
        if t is None:
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if n > 1_000_000:
                return self.reply(413, {"error": "too large"})
            body = json.loads(self.rfile.read(n))
            base, seq, digest = int(body["base"]), int(body["seq"]), str(body["digest"])
        except Exception as ex:  # malformed request
            return self.reply(400, {"error": str(ex)})
        with LOCK:
            cur = load(*t)
            cur_seq = cur["seq"] if cur else 0
            if cur and cur_seq == seq and cur.get("digest") == digest:
                return self.reply(200, cur)  # repeat of the stored state
            if base != cur_seq or seq <= cur_seq:
                return self.reply(409, {"error": "stale or forked write", "stored_seq": cur_seq, "base": base, "seq": seq})
            entry = {"seq": seq, "digest": digest, "payouts": body.get("payouts")}
            store(*t, entry)
        self.reply(200, entry)

    def log_message(self, fmt, *a):
        print("witness", self.address_string(), fmt % a, flush=True)


def main():
    global ARGS, TOKEN
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=48100)
    ap.add_argument("--token-file")
    ap.add_argument("--node-tokens")
    ARGS = ap.parse_args()
    if ARGS.node_tokens:
        with open(ARGS.node_tokens) as f:
            NODE_TOKENS.update({str(k): str(v).lower() for k, v in json.load(f).items()})
    if ARGS.token_file:
        with open(ARGS.token_file) as f:
            TOKEN = f.read().strip()
    ThreadingHTTPServer((ARGS.bind, ARGS.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
