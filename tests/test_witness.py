#!/usr/bin/env python3
"""Regression checks for tools/witness/witness.py (security pass 2026-12-07, SEC-A3 M1, L3, L4).
Starts a private witness on 127.0.0.1 with a throwaway token; contacts nothing else.
Usage: python3 -I tests/test_witness.py"""
import hashlib
import hmac
import http.client
import json
import os
import secrets
import socket
import stat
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


class Witness:
    def __init__(self, d, port, key):
        self.d, self.port, self.key = d, port, key
        self.proc = None

    def start(self):
        self.proc = subprocess.Popen([sys.executable, "-I", os.path.join(REPO, "tools/witness/witness.py"), "--dir",
                                      os.path.join(self.d, "data"), "--port", str(self.port), "--node-tokens",
                                      os.path.join(self.d, "tokens.json")], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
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

    def headers(self, method, path, body, ts=None, nonce=None):
        ts = str(int(time.time()) if ts is None else ts)
        nonce = nonce or secrets.token_hex(16)
        msg = "|".join(["cairnport-witness-v2", "req", method, path, ts, nonce, hashlib.sha256(body).hexdigest()])
        return {"X-Cairnport-Time": ts, "X-Cairnport-Nonce": nonce,
                "X-Cairnport-Mac": hmac.new(bytes.fromhex(self.key), msg.encode(), hashlib.sha256).hexdigest()}

    def request(self, method, path, body=b"", headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = headers if headers is not None else self.headers(method, path, body)
        c.request(method, path, body=body if method == "PUT" else None, headers=h)
        r = c.getresponse()
        r.read()
        c.close()
        return r.status


def raw(port, data, read=True):
    s = socket.create_connection(("127.0.0.1", port), 5)
    s.sendall(data)
    out = s.recv(200) if read else b""
    s.close()
    return out


def main():
    d = tempfile.mkdtemp(prefix="witness-test-")
    token = secrets.token_hex(32)
    key = hashlib.sha256(token.encode()).hexdigest()
    with open(os.path.join(d, "tokens.json"), "w") as f:
        json.dump({"alice": key}, f)
    w = Witness(d, free_port(), key)
    w.start()
    try:
        path = "/v1/alice/trade1"
        body = json.dumps({"base": 0, "seq": 1, "digest": "d1", "payouts": None}).encode()
        check("authentic PUT accepted", w.request("PUT", path, body) == 200)
        captured = w.headers("GET", path, b"")
        check("authentic GET accepted", w.request("GET", path, headers=captured) == 200)
        check("same nonce refused", w.request("GET", path, headers=captured) == 401)

        mode = stat.S_IMODE(os.stat(os.path.join(d, "data", "alice", "trade1.json")).st_mode)
        dmode = stat.S_IMODE(os.stat(os.path.join(d, "data", "alice")).st_mode)
        check("record written 0600 in a 0700 directory", mode == 0o600 and dmode == 0o700, f"{oct(mode)} {oct(dmode)}")

        neg = raw(w.port, b"PUT /v1/alice/trade1 HTTP/1.1\r\nHost: x\r\nContent-Length: -1\r\n\r\n" + b"A" * 1000)
        check("negative Content-Length refused before reading", b" 401 " in neg[:20] or b" 400 " in neg[:20], neg[:20])
        h = w.headers("PUT", path, b"x")
        hdr = "".join(f"{k}: {v}\r\n" for k, v in h.items())
        neg2 = raw(w.port, f"PUT {path} HTTP/1.1\r\nHost: x\r\n{hdr}Content-Length: -1\r\n\r\n".encode())
        check("negative Content-Length refused with valid headers", b" 400 " in neg2[:20], neg2[:20])
        nolen = raw(w.port, f"PUT {path} HTTP/1.1\r\nHost: x\r\n{hdr}\r\n".encode())
        check("missing Content-Length refused", b" 411 " in nolen[:20], nolen[:20])
        big = raw(w.port, b"PUT /v1/alice/trade1 HTTP/1.1\r\nHost: x\r\nContent-Length: 50000000\r\n\r\n")
        check("unauthenticated large body refused without reading it", b" 401 " in big[:20], big[:20])

        stalled = socket.create_connection(("127.0.0.1", w.port), 5)
        stalled.sendall(b"PUT /v1/alice/trade1 HTTP/1.1\r\n")
        stalled.settimeout(15)
        t0 = time.time()
        try:
            got = stalled.recv(100)
        except socket.timeout:
            got = None
        check("stalled connection closed by the server", got is not None and time.time() - t0 < 14, f"{time.time() - t0:.1f}s")
        stalled.close()

        # review 9 N2: a sender that drips one byte every 2 s resets the read timeout; the total deadline still cuts it
        drip = socket.create_connection(("127.0.0.1", w.port), 5)
        t0 = time.time()
        closed_at = None
        for ch in b"PUT /v1/alice/trade1 HTTP/1.1\r\nX-Pad: " + b"a" * 40:
            try:
                drip.sendall(bytes([ch]))
            except OSError:
                closed_at = time.time() - t0
                break
            time.sleep(2)
            if time.time() - t0 > 30:
                break
        drip.close()
        check("slow drip sender cut by the total deadline", closed_at is not None and closed_at < 25,
              "never" if closed_at is None else f"{closed_at:.1f}s")

        socks = []
        for _ in range(80):
            s = socket.create_connection(("127.0.0.1", w.port), 5)
            s.sendall(b"GET ")
            socks.append(s)
        time.sleep(0.5)
        closed = 0
        for s in socks:
            s.settimeout(0.2)
            try:
                if s.recv(10) == b"":
                    closed += 1
            except socket.timeout:
                pass
            except OSError:
                closed += 1
        for s in socks:
            s.close()
        check("connections beyond the limit are closed", closed >= 16, f"{closed} of 80 closed at once")
        time.sleep(11)  # held ones time out
        check("witness still answers after the flood", w.request("GET", path) == 200)

        put2 = json.dumps({"base": 1, "seq": 2, "digest": "d2", "payouts": None}).encode()
        old_put = w.headers("PUT", path, put2)
        old_get = w.headers("GET", path, b"")
        w.stop()
        time.sleep(1.1)
        w.start()
        check("GET captured before a restart refused after it", w.request("GET", path, headers=old_get) == 401)
        check("PUT captured before a restart refused after it", w.request("PUT", path, put2, headers=old_put) == 401)
        check("fresh requests work after a restart", w.request("PUT", path, put2) == 200)
    finally:
        w.stop()
    print(f"{sum(RESULTS)}/{len(RESULTS)} passed")
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    main()
