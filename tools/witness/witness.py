#!/usr/bin/env python3
"""Cairnport rollback witness: an external monotonic counter for the Haveno guard (testnet reference).

Run it on a host the trading node does not control. Each Haveno node writes its guard state for each trade as
PUT /v1/<node>/<trade> {"base": <seq it last saw acknowledged>, "seq": <new seq>, "digest": ..., "payouts": ...}.
The write is a compare-and-set: it is accepted only when the stored seq equals "base" (or the body repeats the
stored seq and digest), and then fsync'd before the reply. So a node restored from an old backup, or a copy of
it on another host, cannot overwrite a newer state: it gets 409 and the guard stops signing until recovery.
GET /v1/<node>/<trade> returns the stored entry (404 when none).
Authentication (0035, required): --node-tokens FILE (JSON {"<node>": "<sha256 of that node's token>"}) gives each
node its own key K = sha256(token); the witness keeps only K and the token never crosses the network. Each request
carries X-Cairnport-Time, X-Cairnport-Nonce and X-Cairnport-Mac = HMAC-SHA256(K, "cairnport-witness-v2|req|METHOD|
PATH|time|nonce|sha256(body)") for the node named in the path; a request for another node's records, a bad MAC, a
time more than 5 minutes off or a repeated nonce is refused (401). Every answer to an authenticated request carries
X-Cairnport-Mac = HMAC-SHA256(K, "cairnport-witness-v2|resp|METHOD|PATH|nonce|status|sha256(body)"), so the node can
tell its witness from anything else. The shared-token mode of earlier builds is removed.
Replay: nonces are remembered for the time window; a request timed before this process started is refused, so a
request captured before a restart cannot be replayed after it (security pass 2026-12-07, SEC-A3 L3).
Resource limits (SEC-A3 M1): the headers are checked (node, nonce, time) before any body is read, the body must
declare a length of at most 1 MB, a connection idle for 10 s is closed, and at most 64 connections are served at once.
Records are written readable by the witness's own user only (files 0600, directories 0700).
Payout records are append-only (0035, AppSec L1): a write that drops a stored payout record (same allocation, kind,
role, ruling date and time) is refused with 409.
Usage: witness.py --dir DATA --bind 0.0.0.0 --port 48100 --node-tokens FILE
"""
import argparse
import hashlib
import hmac
import json
import os
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NAME = re.compile(r"^/v1/([A-Za-z0-9._-]{1,64})/([A-Za-z0-9._-]{1,128})$")
LOCK = threading.Lock()
ARGS = None
NODE_TOKENS = {}
NONCES = {}  # nonce -> expiry (replay cache)
WINDOW = 300
STARTED = time.time()
MAX_BODY = 1_000_000
MAX_CONNECTIONS = 64
MAX_PER_CLIENT = 16  # review 9 N2: one address cannot take every slot
CONNECTION_DEADLINE = 15  # seconds a connection may last in total


def h(data):
    return hashlib.sha256(data).hexdigest()


def mac(key_hex, msg):
    return hmac.new(bytes.fromhex(key_hex), msg.encode(), hashlib.sha256).hexdigest()


def payout_ids(payouts):
    """Identity of each payout record (status and note may change, the record itself may not disappear)."""
    if isinstance(payouts, str):
        try:
            payouts = json.loads(payouts)
        except ValueError:
            return None
    if payouts is None:
        return set()
    if not isinstance(payouts, list):
        return None
    return {json.dumps([p.get("allocation"), p.get("kind"), p.get("role"), p.get("rulingCloseDate"), p.get("at")]) for p in payouts}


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
    os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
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
    key = None
    nonce = None
    timeout = 10  # seconds a connection may stay silent (slow or stalled senders)

    def parse_request(self):
        self.key = self.nonce = None  # per request (a kept-alive connection reuses this handler)
        return super().parse_request()

    def reply(self, code, body=None):
        data = json.dumps(body if body is not None else {}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        if self.key and self.nonce:
            self.send_header("X-Cairnport-Mac", mac(self.key, "|".join(
                ["cairnport-witness-v2", "resp", self.command, self.path, self.nonce, str(code), h(data)])))
        self.end_headers()
        self.wfile.write(data)

    def precheck(self):
        """Everything that can be checked before reading a body: path, node, header shapes and the time window."""
        m = NAME.match(self.path)
        if not m:
            self.reply(404, {"error": "not found"})
            return None
        key = NODE_TOKENS.get(m.group(1))
        ts, nonce, got = (self.headers.get(k, "") for k in ("X-Cairnport-Time", "X-Cairnport-Nonce", "X-Cairnport-Mac"))
        if not key or not re.fullmatch(r"[0-9a-f]{32}", nonce) or not re.fullmatch(r"[0-9]{1,12}", ts) \
                or not re.fullmatch(r"[0-9a-f]{64}", got):
            self.reply(401, {"error": "unauthorised"})
            return None
        now = time.time()
        if abs(now - int(ts)) > WINDOW or int(ts) < STARTED - 1:
            self.reply(401, {"error": "stale or repeated request"})
            return None
        return m, key, ts, nonce, got

    def target(self, body=b"", pre=None):
        pre = pre or self.precheck()
        if pre is None:
            return None
        m, key, ts, nonce, got = pre
        want = mac(key, "|".join(["cairnport-witness-v2", "req", self.command, self.path, ts, nonce, h(body)]))
        if not hmac.compare_digest(want, got):
            self.reply(401, {"error": "unauthorised"})
            return None
        now = time.time()
        with LOCK:
            for k in [k for k, exp in NONCES.items() if exp < now]:
                del NONCES[k]
            replay = nonce in NONCES
            if not replay:
                NONCES[nonce] = now + 2 * WINDOW
        if abs(now - int(ts)) > WINDOW or int(ts) < STARTED - 1 or replay:
            self.reply(401, {"error": "stale or repeated request"})
            return None
        self.key, self.nonce = key, nonce  # answers from here on are authenticated
        return m.group(1), m.group(2)

    def do_GET(self):
        t = self.target()
        if t is None:
            return
        with LOCK:
            e = load(*t)
        self.reply(200, e) if e else self.reply(404, {"error": "no entry"})

    def do_PUT(self):
        pre = self.precheck()  # no body is read for a request that cannot be authentic
        if pre is None:
            return
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,7}", length):
            return self.reply(411 if not length else 400, {"error": "a body length is required"})
        n = int(length)
        if n > MAX_BODY:
            return self.reply(413, {"error": "too large"})
        raw = self.rfile.read(n)
        if len(raw) != n:
            return self.reply(400, {"error": "short body"})
        t = self.target(raw, pre)
        if t is None:
            return
        try:
            body = json.loads(raw)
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
            old_ids, new_ids = payout_ids(cur.get("payouts") if cur else None), payout_ids(body.get("payouts"))
            if new_ids is None or (old_ids and not old_ids <= new_ids):
                return self.reply(409, {"error": "payout records are append-only", "stored_seq": cur_seq})
            entry = {"seq": seq, "digest": digest, "payouts": body.get("payouts")}
            store(*t, entry)
        self.reply(200, entry)

    def log_message(self, fmt, *a):
        print("witness", self.address_string(), fmt % a, flush=True)


class Server(ThreadingHTTPServer):
    """At most MAX_CONNECTIONS connections are served at once, and at most MAX_PER_CLIENT from one address; more are
    closed straight away. Each connection is closed after CONNECTION_DEADLINE seconds in total (review 9 N2: the
    per-read timeout alone restarts on every byte, so a slow sender could hold a slot for ever)."""
    daemon_threads = True
    slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
    per_client = {}
    per_client_lock = threading.Lock()

    def _take(self, host):
        with self.per_client_lock:
            n = self.per_client.get(host, 0)
            if n >= MAX_PER_CLIENT:
                return False
            self.per_client[host] = n + 1
            return True

    def _give(self, host):
        with self.per_client_lock:
            n = self.per_client.get(host, 1) - 1
            if n <= 0:
                self.per_client.pop(host, None)
            else:
                self.per_client[host] = n

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        if not self._take(client_address[0]):
            self.slots.release()
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._give(client_address[0])
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        def cut():
            try:
                request.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        deadline = threading.Timer(CONNECTION_DEADLINE, cut)
        deadline.daemon = True
        deadline.start()
        try:
            super().process_request_thread(request, client_address)
        finally:
            deadline.cancel()
            self._give(client_address[0])
            self.slots.release()


def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=48100)
    ap.add_argument("--node-tokens", required=True)
    ARGS = ap.parse_args()
    with open(ARGS.node_tokens) as f:
        NODE_TOKENS.update({str(k): str(v).lower() for k, v in json.load(f).items()})
    if not NODE_TOKENS or not all(re.fullmatch(r"[0-9a-f]{64}", v) for v in NODE_TOKENS.values()):
        raise SystemExit("--node-tokens must map each node to the sha256 (hex) of its token")
    os.umask(0o077)  # records: files 0600, directories 0700
    Server((ARGS.bind, ARGS.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
