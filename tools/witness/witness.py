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
Open enrolment (mainnet, 1.0.4): with --open-enrolment FILE any node may join by itself. It sends
POST /v2/enrol {"node": N, "key": K} once (over the witness's onion, which is encrypted and authenticated by its
address). It is accepted only when N = "n" + the first 40 hex characters of sha256(K bytes), so a node's name is bound to
its own key and no one can enrol, read or write under another node's name. Accepted keys are appended to FILE (fsync'd)
and kept across restarts; a repeat of the same enrolment is accepted again. The answer carries
X-Cairnport-Mac = HMAC-SHA256(K, "cairnport-witness-v2|enrol|N|nonce|status|sha256(body)") for the request's
X-Cairnport-Nonce. Limits: --max-enrol-per-hour new nodes an hour in all, --max-nodes nodes, --max-records records per node,
and no new record while the data disk has less than --min-free-mb free. Behind Tor every client is 127.0.0.1, so the
per-address connection limit is the overall one in this mode.
Usage: witness.py --dir DATA --bind 0.0.0.0 --port 48100 --node-tokens FILE
       witness.py --dir DATA --bind 127.0.0.1 --port 48100 --open-enrolment FILE
"""
import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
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
ENROLLED = set()  # nodes that joined by open enrolment
ENROL_TIMES = []  # times of new enrolments in the last hour
OPEN_NAME = re.compile(r"^n[0-9a-f]{40}$")


def open_name(key_hex):
    return "n" + hashlib.sha256(bytes.fromhex(key_hex)).hexdigest()[:40]


def records(node):
    if node in RECORD_COUNT:
        return RECORD_COUNT[node]
    try:
        n = len([f for f in os.listdir(os.path.join(ARGS.dir, node)) if f.endswith(".json")])
    except FileNotFoundError:
        n = 0
    RECORD_COUNT[node] = n
    return n


def free_mb(new_file=True):
    """Free space in MB. A new file also needs free inodes (review H3); an update of an existing record writes a
    temporary file too, so it keeps a smaller inode reserve that new records cannot use (re-review N3)."""
    os.makedirs(ARGS.dir, mode=0o700, exist_ok=True)
    st = os.statvfs(ARGS.dir)
    if st.f_files and st.f_favail < (100_000 if new_file else 1_000):
        return 0
    return st.f_bavail * st.f_frsize // (1024 * 1024)


RECORD_COUNT = {}  # node -> records stored (re-review N4: kept in memory, not listed under the lock)
FIRST_RECORDS = []  # times of first records of a node, last hour (re-review H3: global budgets)
OTHER_NEW_RECORDS = []
CHALLENGES = {}  # challenge -> (expiry, bits) (re-review H2: proof of work bound to a fresh server challenge)


def enrol_bits(now):
    """Base difficulty, one more bit for each doubling of recent enrolments over 60 an hour."""
    recent = len([t for t in ENROL_TIMES if t > now - 3600])
    extra = 0
    while recent >= 60 * (2 ** extra) and extra < 8:
        extra += 1
    return ARGS.enrol_bits + extra


NEW_RECORDS = {}  # node -> times of new records in the last hour (review H3/H4)
LAST_PURGE = [0.0]


def pow_ok(node, key, challenge, nonce, bits):
    """Review H2: an enrolment carries a proof of work over a fresh, single-use server challenge,
    sha256("cairnport-witness-enrol|node|key|challenge|nonce") with `bits` leading zero bits, so it cannot be made
    in advance and stockpiled; the difficulty rises with recent enrolments (enrol_bits)."""
    if not re.fullmatch(r"[0-9]{1,20}", nonce):
        return False
    d = int.from_bytes(hashlib.sha256(f"cairnport-witness-enrol|{node}|{key}|{challenge}|{nonce}".encode()).digest(), "big")
    return d >> (256 - bits) == 0


def forget_unused():
    """Review H2: an enrolled node that stored nothing for --unused-days is forgotten (it can enrol again)."""
    if not ARGS.open_enrolment or not os.path.exists(ARGS.open_enrolment):
        return
    cutoff = time.time() - ARGS.unused_days * 86400
    keep, dropped = [], 0
    with open(ARGS.open_enrolment) as f:
        lines = f.read().splitlines()
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        node, at = e.get("node", ""), e.get("at", time.time())
        if records(node) == 0 and at < cutoff and node in ENROLLED:
            NODE_TOKENS.pop(node, None)
            ENROLLED.discard(node)
            dropped += 1
            continue
        keep.append(json.dumps(e))
    if dropped:
        tmp = ARGS.open_enrolment + ".tmp"
        with open(tmp, "w") as f:
            f.write("\n".join(keep) + ("\n" if keep else ""))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, ARGS.open_enrolment)
        print(f"witness forgot {dropped} unused enrolments", flush=True)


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
            if now - LAST_PURGE[0] > 10:  # review M4: not a full scan on every request
                LAST_PURGE[0] = now
                for k in [k for k, exp in NONCES.items() if exp < now]:
                    del NONCES[k]
                for k in [k for k, v in NEW_RECORDS.items() if not v or v[-1] < now - 3600]:
                    del NEW_RECORDS[k]
            replay = nonce in NONCES
            if not replay:
                NONCES[nonce] = now + 2 * WINDOW
        if abs(now - int(ts)) > WINDOW or int(ts) < STARTED - 1 or replay:
            self.reply(401, {"error": "stale or repeated request"})
            return None
        self.key, self.nonce = key, nonce  # answers from here on are authenticated
        return m.group(1), m.group(2)

    def do_GET(self):
        if self.path == "/v2/challenge" and ARGS.open_enrolment:
            now = time.time()
            with LOCK:
                if len(CHALLENGES) > 10000:
                    for k in [k for k, v in CHALLENGES.items() if v[0] < now]:
                        del CHALLENGES[k]
                if len(CHALLENGES) > 10000:
                    return self.reply(429, {"error": "busy; try again later"})
                c, bits = secrets.token_hex(16), enrol_bits(now)
                CHALLENGES[c] = (now + 600, bits)
            return self.reply(200, {"challenge": c, "bits": bits, "expiresIn": 600})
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
            if ARGS.open_enrolment:
                # review H3: every write checks the disk (an existing record may grow), new ones also the node's limits
                if free_mb(new_file=cur is None) < (ARGS.min_free_mb // 4 if cur is not None else ARGS.min_free_mb):
                    return self.reply(507, {"error": "witness disk full"})
                if cur is None:
                    n_records = records(t[0])
                    if n_records >= ARGS.max_records:
                        return self.reply(507, {"error": "this node has too many records"})
                    now = time.time()
                    times = [x for x in NEW_RECORDS.get(t[0], []) if x > now - 3600]
                    if len(times) >= ARGS.max_new_records_per_hour:
                        return self.reply(429, {"error": "too many new trades from this node this hour"})
                    # re-review H3: global budgets an hour; a node's first record has its own, smaller budget, so nodes
                    # that already trade keep theirs when new names flood in
                    budget, cap = (FIRST_RECORDS, ARGS.max_first_records_per_hour) if n_records == 0 else (OTHER_NEW_RECORDS, ARGS.max_global_new_records_per_hour)
                    budget[:] = [x for x in budget if x > now - 3600]
                    if len(budget) >= cap:
                        return self.reply(429, {"error": "the witness is busy; try again later"})
                    budget.append(now)
                    times.append(now)
                    NEW_RECORDS[t[0]] = times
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
            if cur is None and t[0] in RECORD_COUNT:
                RECORD_COUNT[t[0]] += 1
        self.reply(200, entry)

    def do_POST(self):
        """Open enrolment: a node joins with its own key; its name must be bound to that key."""
        if self.path != "/v2/enrol" or not ARGS.open_enrolment:
            return self.reply(404, {"error": "not found"})
        nonce = self.headers.get("X-Cairnport-Nonce", "")
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9a-f]{32}", nonce) or not re.fullmatch(r"[0-9]{1,4}", length) or int(length) > 1024:
            return self.reply(400, {"error": "bad enrolment"})
        raw = self.rfile.read(int(length))
        try:
            body = json.loads(raw)
            node, key = str(body["node"]), str(body["key"]).lower()
            work, challenge = str(body.get("work", "")), str(body.get("challenge", ""))
        except Exception:
            return self.reply(400, {"error": "bad enrolment"})
        if not re.fullmatch(r"[0-9a-f]{64}", key) or not OPEN_NAME.match(node) or node != open_name(key):
            return self.reply(400, {"error": "the node name is not bound to this key"})
        if node not in NODE_TOKENS:
            with LOCK:
                ch = CHALLENGES.pop(challenge, None) if re.fullmatch(r"[0-9a-f]{32}", challenge) else None
            if ch is None or ch[0] < time.time() or not pow_ok(node, key, challenge, work, ch[1]):
                return self.reply(403, {"error": "enrolment proof of work missing, too weak or for an old challenge"})
        now = time.time()
        with LOCK:
            known = NODE_TOKENS.get(node)
            if known is None:
                ENROL_TIMES[:] = [t for t in ENROL_TIMES if t > now - 3600]
                if len(ENROL_TIMES) >= ARGS.max_enrol_per_hour:
                    return self.reply(429, {"error": "too many new nodes this hour; try again later"})
                if len(NODE_TOKENS) >= ARGS.max_nodes or free_mb() < ARGS.min_free_mb:
                    return self.reply(507, {"error": "witness full"})
                with open(ARGS.open_enrolment, "ab+") as f:
                    f.seek(0, os.SEEK_END)
                    lead = b""
                    if f.tell() > 0:  # review: a line cut by a crash must not swallow this one
                        f.seek(-1, os.SEEK_END)
                        lead = b"" if f.read(1) == b"\n" else b"\n"
                    f.write(lead + json.dumps({"node": node, "key": key, "at": int(now)}).encode() + b"\n")
                    f.flush()
                    os.fsync(f.fileno())
                NODE_TOKENS[node] = key
                ENROLLED.add(node)
                ENROL_TIMES.append(now)
            elif not hmac.compare_digest(known, key):  # cannot happen for a bound name; refused all the same
                return self.reply(409, {"error": "node already enrolled with another key"})
        self.key, self.nonce = key, nonce
        data = json.dumps({"node": node}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Cairnport-Mac", mac(key, "|".join(["cairnport-witness-v2", "enrol", node, nonce, "200", h(data)])))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *a):
        print("witness", self.address_string(), fmt % a, flush=True)


PROXY_LINE = re.compile(rb"^PROXY TCP[46] (\S+) \S+ \d+ \d+\r\n$")


def read_proxy_circuit(sock):
    """The circuit named in Tor's PROXY v1 line (HiddenServiceExportCircuitID haproxy), or None."""
    line = b""
    sock.settimeout(5)
    while not line.endswith(b"\r\n") and len(line) < 108:
        b = sock.recv(1)
        if not b:
            return None
        line += b
    m = PROXY_LINE.match(line)
    return m.group(1).decode() if m else None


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
        try:
            super().process_request(request, client_address)
        except Exception:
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
        who = None
        try:
            deadline.start()  # re-review N1: inside the try, so a failed thread start still gives the slot back
            # review (H1): behind Tor every client is 127.0.0.1; with HiddenServiceExportCircuitID haproxy Tor names
            # the circuit in a PROXY line first, so the per-client limit applies per Tor circuit
            who = read_proxy_circuit(request) if ARGS.proxy_protocol else client_address[0]
            if who is None or not self._take(who):
                who = None
                self.shutdown_request(request)
                return
            self.finish_request(request, client_address)
        except Exception:
            self.handle_error(request, client_address)
        finally:
            deadline.cancel()
            if who is not None:
                self._give(who)
            self.shutdown_request(request)
            self.slots.release()


def main():
    global ARGS, MAX_PER_CLIENT, MAX_BODY, MAX_CONNECTIONS
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=48100)
    ap.add_argument("--node-tokens")
    ap.add_argument("--open-enrolment", help="file of nodes that joined by themselves (created if missing)")
    ap.add_argument("--max-enrol-per-hour", type=int, default=600)
    ap.add_argument("--max-nodes", type=int, default=200000)
    ap.add_argument("--max-records", type=int, default=20000)
    ap.add_argument("--max-new-records-per-hour", type=int, default=120, help="new trade records per node an hour")
    ap.add_argument("--min-free-mb", type=int, default=1024)
    ap.add_argument("--enrol-bits", type=int, default=22, help="proof-of-work bits an enrolment must carry")
    ap.add_argument("--max-body", type=int, default=524288, help="largest record body in open-enrolment mode")
    ap.add_argument("--max-first-records-per-hour", type=int, default=600)
    ap.add_argument("--max-global-new-records-per-hour", type=int, default=6000)
    ap.add_argument("--unused-days", type=int, default=7, help="forget enrolled nodes that stored nothing for this long")
    ap.add_argument("--proxy-protocol", action="store_true", help="Tor sends a PROXY line per connection (HiddenServiceExportCircuitID haproxy)")
    ap.add_argument("--max-connections", type=int, default=None)
    ap.add_argument("--max-per-client", type=int, default=None)
    ARGS = ap.parse_args()
    if not ARGS.node_tokens and not ARGS.open_enrolment:
        raise SystemExit("give --node-tokens FILE, --open-enrolment FILE, or both")
    os.umask(0o077)  # records: files 0600, directories 0700
    if ARGS.node_tokens:
        with open(ARGS.node_tokens) as f:
            NODE_TOKENS.update({str(k): str(v).lower() for k, v in json.load(f).items()})
        if not NODE_TOKENS or not all(re.fullmatch(r"[0-9a-f]{64}", v) for v in NODE_TOKENS.values()):
            raise SystemExit("--node-tokens must map each node to the sha256 (hex) of its token")
    if ARGS.open_enrolment:
        if os.path.exists(ARGS.open_enrolment):
            with open(ARGS.open_enrolment) as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue  # a line cut by a crash before its fsync was never acknowledged
                    if re.fullmatch(r"[0-9a-f]{64}", e.get("key", "")) and e.get("node") == open_name(e["key"]):
                        NODE_TOKENS.setdefault(e["node"], e["key"])
                        ENROLLED.add(e["node"])
        MAX_BODY = min(MAX_BODY, ARGS.max_body)
        if not ARGS.proxy_protocol:
            MAX_PER_CLIENT = MAX_CONNECTIONS  # behind Tor without circuit ids every client is 127.0.0.1
        forget_unused()

        def forget_loop():
            while True:
                time.sleep(6 * 3600)
                try:
                    with LOCK:
                        forget_unused()
                except Exception as ex:  # keep serving; report
                    print("witness: forgetting unused enrolments failed:", ex, flush=True)
        threading.Thread(target=forget_loop, daemon=True).start()
    if ARGS.max_connections:
        MAX_CONNECTIONS = ARGS.max_connections
    if ARGS.max_per_client:
        MAX_PER_CLIENT = ARGS.max_per_client
    Server.slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
    Server((ARGS.bind, ARGS.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
