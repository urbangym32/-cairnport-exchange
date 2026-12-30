#!/usr/bin/env python3
"""Checks for the witness's open enrolment (1.0.4): nodes join with their own key, names are bound to keys,
enrolments survive a restart, limits hold. Starts a private witness on 127.0.0.1; contacts nothing else.
Usage: python3 -I tests/test_witness_enrol.py"""
import hashlib
import hmac
import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail else ""), flush=True)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def work_for(node, key, challenge, bits):
    n = 0
    while True:
        d = int.from_bytes(hashlib.sha256(f"cairnport-witness-enrol|{node}|{key}|{challenge}|{n}".encode()).digest(), "big")
        if d >> (256 - bits) == 0:
            return str(n)
        n += 1


def name_of(key):
    return "n" + hashlib.sha256(bytes.fromhex(key)).hexdigest()[:40]


class W:
    def __init__(self, d, extra=()):
        self.d, self.port, self.extra, self.proc = d, free_port(), list(extra), None

    def start(self):
        self.proc = subprocess.Popen([sys.executable, "-I", os.path.join(REPO, "tools/witness/witness.py"), "--dir",
                                      os.path.join(self.d, "data"), "--port", str(self.port), "--open-enrolment",
                                      os.path.join(self.d, "enrolled.jsonl"), "--min-free-mb", "1", "--enrol-bits", "8"] + self.extra,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", self.port), 0.2).close()
                return
            except OSError:
                time.sleep(0.1)
        raise SystemExit("witness did not start")

    def stop(self):
        self.proc.terminate()
        self.proc.wait(5)

    def call(self, method, path, body=b"", headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body=body if method in ("PUT", "POST") else None, headers=headers or {})
        r = c.getresponse()
        data = r.read()
        hdr = dict(r.getheaders())
        c.close()
        return r.status, data, hdr

    def challenge(self):
        st, data, _ = self.call("GET", "/v2/challenge")
        c = json.loads(data)
        return c["challenge"], c["bits"]

    def enrol(self, node, key, work=True, reuse=None):
        nonce = secrets.token_hex(16)
        b = {"node": node, "key": key}
        if work:
            ch, bits = reuse or self.challenge()
            b["challenge"], b["work"] = ch, work_for(node, key, ch, bits)
        body = json.dumps(b).encode()
        st, data, hdr = self.call("POST", "/v2/enrol", body, {"X-Cairnport-Nonce": nonce, "Content-Type": "application/json"})
        want = hmac.new(bytes.fromhex(key), "|".join(["cairnport-witness-v2", "enrol", node, nonce, str(st),
                                                       hashlib.sha256(data).hexdigest()]).encode(), hashlib.sha256).hexdigest()
        return st, hdr.get("X-Cairnport-Mac") == want

    def signed(self, method, node, trade, key, body=b""):
        path = f"/v1/{node}/{trade}"
        ts, nonce = str(int(time.time())), secrets.token_hex(16)
        msg = "|".join(["cairnport-witness-v2", "req", method, path, ts, nonce, hashlib.sha256(body).hexdigest()])
        h = {"X-Cairnport-Time": ts, "X-Cairnport-Nonce": nonce,
             "X-Cairnport-Mac": hmac.new(bytes.fromhex(key), msg.encode(), hashlib.sha256).hexdigest()}
        return self.call(method, path, body, h)[0]


def put_body(base, seq, digest):
    return json.dumps({"base": base, "seq": seq, "digest": digest, "payouts": None}).encode()


def main():
    d = tempfile.mkdtemp(prefix="witness-enrol-")
    w = W(d, ["--max-enrol-per-hour", "3", "--max-records", "2", "--max-body", "2048"])
    w.start()
    try:
        k1 = hashlib.sha256(secrets.token_hex(32).encode()).hexdigest()
        n1 = name_of(k1)
        check("enrolment without proof of work refused", w.enrol(n1, k1, work=False)[0] == 403)
        st, ok = w.enrol(n1, k1)
        check("node enrols with its own key, answer authenticated", st == 200 and ok, st)
        check("known node re-enrols without new work", w.enrol(n1, k1, work=False)[0] == 200)
        kx = hashlib.sha256(b"x").hexdigest()
        ch = w.challenge()
        first = w.enrol(name_of(kx), kx, reuse=ch)[0]
        ky = hashlib.sha256(b"y").hexdigest()
        check("a challenge is used once", first == 200 and w.enrol(name_of(ky), ky, reuse=ch)[0] == 403)
        st, ok = w.enrol(n1, k1)
        check("repeat enrolment accepted", st == 200 and ok, st)
        check("enrolled node writes", w.signed("PUT", n1, "t1", k1, put_body(0, 1, "a")) == 200)
        check("enrolled node reads", w.signed("GET", n1, "t1", k1) == 200)
        k2 = hashlib.sha256(secrets.token_hex(32).encode()).hexdigest()
        check("name not bound to the key refused", w.enrol(n1, k2)[0] == 400)
        check("free-form name refused", w.enrol("Cairnport", k2)[0] == 400)
        check("another key cannot write under the node", w.signed("PUT", n1, "t1", k2, put_body(1, 2, "x")) == 401)
        check("unknown node refused", w.signed("GET", name_of(k2), "t1", k2) == 401)
        check("record limit per node", w.signed("PUT", n1, "t2", k1, put_body(0, 1, "b")) == 200
              and w.signed("PUT", n1, "t3", k1, put_body(0, 1, "c")) == 507)
        check("existing record still updates at the limit", w.signed("PUT", n1, "t1", k1, put_body(1, 2, "a2")) == 200)
        big = json.dumps({"base": 2, "seq": 3, "digest": "x" * 4000, "payouts": None}).encode()
        check("oversized record body refused", w.signed("PUT", n1, "t1", k1, big) == 413)
        w.stop()
        time.sleep(1.1)
        w.start()
        check("enrolment kept across a restart", w.signed("GET", n1, "t1", k1) == 200)
        check("rollback still refused after restart", w.signed("PUT", n1, "t1", k1, put_body(1, 2, "old")) == 409)
        sts = [w.enrol(name_of(k), k)[0] for k in (hashlib.sha256(secrets.token_bytes(8)).hexdigest() for _ in range(4))]
        check("new enrolments limited per hour", sts[:3] == [200, 200, 200] and sts[3] == 429, sts)
        check("known node re-enrols past the hourly limit", w.enrol(n1, k1)[0] == 200)
        check("wrong path refused", w.call("POST", "/v2/other", b"{}", {"X-Cairnport-Nonce": "0" * 32})[0] == 404)
        with open(os.path.join(d, "enrolled.jsonl"), "a") as f:
            f.write('{"node": "nbad", "key": "' + k2 + '"}\n{"broken')
        w.stop()
        time.sleep(1.1)
        w.start()
        check("forged or cut lines in the enrolment file ignored", w.signed("GET", name_of(k2), "t1", k2) == 401
              and w.signed("GET", n1, "t1", k1) == 200)
        k3 = hashlib.sha256(b"unused").hexdigest()
        with open(os.path.join(d, "enrolled.jsonl"), "a") as f:
            f.write(json.dumps({"node": name_of(k3), "key": k3, "at": 1000}) + "\n")
        w.stop()
        time.sleep(1.1)
        w.start()
        check("enrolment unused for days forgotten, used one kept", w.signed("GET", name_of(k3), "tx", k3) == 401
              and w.signed("GET", n1, "t1", k1) == 200)
        w.stop()
        w = W(d, ["--proxy-protocol", "--max-per-client", "2"])
        w.start()
        def held(circ):
            s = socket.create_connection(("127.0.0.1", w.port), 5)
            s.sendall(f"PROXY TCP6 fc00:dead:beef:4dad::0:{circ} ::1 {circ} 80\r\n".encode() + b"GET ")
            return s
        socks = [held(7) for _ in range(4)]
        time.sleep(0.5)
        closed = 0
        for s in socks:
            s.settimeout(0.3)
            try:
                closed += s.recv(10) == b""
            except socket.timeout:
                pass
        other = held(9)
        other.sendall(f"/v1/{n1}/t1 HTTP/1.1\r\nHost: x\r\n\r\n".encode())
        other.settimeout(5)
        ans = other.recv(30)
        for s in socks + [other]:
            s.close()
        check("one Tor circuit holds at most its share of connections", closed == 2, f"{closed} of 4 closed")
        check("another circuit is still served", b" 401 " in ans[:20], ans[:20])
        noproxy = socket.create_connection(("127.0.0.1", w.port), 5)
        noproxy.sendall(f"GET /v1/{n1}/t1 HTTP/1.1\r\n\r\n".encode())
        noproxy.settimeout(6)
        try:
            got = noproxy.recv(30)
        except socket.timeout:
            got = b"timeout"
        noproxy.close()
        check("connection without Tor's PROXY line refused", got == b"", got[:20])
    finally:
        w.stop()
    print(f"{sum(RESULTS)}/{len(RESULTS)} passed")
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    main()
