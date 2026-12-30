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


def name_of(key):
    return "n" + hashlib.sha256(bytes.fromhex(key)).hexdigest()[:40]


class W:
    def __init__(self, d, extra=()):
        self.d, self.port, self.extra, self.proc = d, free_port(), list(extra), None

    def start(self):
        self.proc = subprocess.Popen([sys.executable, "-I", os.path.join(REPO, "tools/witness/witness.py"), "--dir",
                                      os.path.join(self.d, "data"), "--port", str(self.port), "--open-enrolment",
                                      os.path.join(self.d, "enrolled.jsonl"), "--min-free-mb", "1"] + self.extra,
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

    def enrol(self, node, key):
        nonce = secrets.token_hex(16)
        body = json.dumps({"node": node, "key": key}).encode()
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
    w = W(d, ["--max-enrol-per-hour", "3", "--max-records", "2"])
    w.start()
    try:
        k1 = hashlib.sha256(secrets.token_hex(32).encode()).hexdigest()
        n1 = name_of(k1)
        st, ok = w.enrol(n1, k1)
        check("node enrols with its own key, answer authenticated", st == 200 and ok, st)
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
    finally:
        w.stop()
    print(f"{sum(RESULTS)}/{len(RESULTS)} passed")
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    main()
