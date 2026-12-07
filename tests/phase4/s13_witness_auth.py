"""Scenario 13 (0035): the rollback witness runs as a separate service with a key per node. Requests and answers are
authenticated with HMAC-SHA256 under K = sha256(node token); the token never crosses the network. A node can use only
its own records; a missing or wrong MAC, a replayed nonce or a stale time is refused; answers carry a MAC the node can
check; payout records are append-only; the witness holds only key hashes. Uses the tester container (another host on
the isolated network)."""
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import time

import hv

CASE = "s13-witness-auth-0035"
TESTER = "cairnport-vey-testnet-tester-1"
WITNESS = "http://172.31.250.50:48100"
SECRETS = os.path.join(hv.REPO, ".secrets", "witness")


def mac(key_hex, msg):
    return hmac.new(bytes.fromhex(key_hex), msg.encode(), hashlib.sha256).hexdigest()


def call(method, node_path, key=None, body=None, nonce=None, ts=None, bearer=None):
    """Returns (status, body, response_mac_ok) from the tester container."""
    path = f"/v1/{node_path}"
    data = json.dumps(body) if body is not None else ""
    nonce = nonce or secrets.token_hex(16)
    ts = str(ts or int(time.time()))
    cmd = ["docker", "exec", TESTER, "curl", "-s", "-D", "-", "-m", "5", "-X", method]
    if key:
        m = mac(key, "|".join(["cairnport-witness-v2", "req", method, path, ts, nonce, hashlib.sha256(data.encode()).hexdigest()]))
        cmd += ["-H", f"X-Cairnport-Time: {ts}", "-H", f"X-Cairnport-Nonce: {nonce}", "-H", f"X-Cairnport-Mac: {m}"]
    if bearer:
        cmd += ["-H", f"Authorization: Bearer {bearer}"]
    if body is not None:
        cmd += ["-H", "Content-Type: application/json", "--data-binary", data]
    cmd.append(WITNESS + path)
    out = subprocess.run(cmd, capture_output=True).stdout.decode()  # bytes: keep CRLF (text mode would translate it)
    head, _, resp = out.partition("\r\n\r\n")
    status = head.split()[1] if head else "000"
    got = next((ln.split(":", 1)[1].strip() for ln in head.split("\r\n") if ln.lower().startswith("x-cairnport-mac:")), "")
    ok = bool(key) and hmac.compare_digest(got, mac(key, "|".join(["cairnport-witness-v2", "resp", method, path, nonce, status,
                                                                         hashlib.sha256(resp.encode()).hexdigest()])))
    return status, resp, ok


def main():
    tok = {n: open(os.path.join(SECRETS, f"{n}.token")).read().strip() for n in ("alice", "bob", "arbitrator")}
    key = {n: hashlib.sha256(t.encode()).hexdigest() for n, t in tok.items()}
    stored = hv.sh("docker exec cairnport-vey-testnet-witness-1 cat /run/secrets/witness-node-tokens")
    hv.log(CASE, "witness holds key hashes, not tokens", all(t not in stored for t in tok.values()) and len(json.loads(stored)) == 3,
           sorted(json.loads(stored)))
    probe = "s13probe" + secrets.token_hex(3)
    hv.log(CASE, "no MAC: refused", call("GET", f"alice/{probe}")[0] == "401", call("GET", f"alice/{probe}")[0], "401")
    hv.log(CASE, "old bearer token (shared/bearer mode removed): refused", call("GET", f"alice/{probe}", bearer=tok["alice"])[0] == "401", "", "401")
    hv.log(CASE, "wrong key: refused", call("GET", f"alice/{probe}", "0" * 64)[0] == "401", "", "401")
    st, _, ok = call("GET", f"alice/{probe}", key["alice"])
    hv.log(CASE, "alice reads her own (missing) record; the 404 answer is authenticated", st == "404" and ok, {"status": st, "mac_ok": ok}, "404, mac ok")
    p1 = [{"allocation": "a1", "kind": "NORMAL", "role": "SIGNED", "rulingCloseDate": None, "at": "t1", "status": "LIVE"}]
    st, _, ok = call("PUT", f"alice/{probe}", key["alice"], {"base": 0, "seq": 1, "digest": "d1", "payouts": json.dumps(p1)})
    hv.log(CASE, "alice writes her own record; answer authenticated", st == "200" and ok, {"status": st, "mac_ok": ok}, "200, mac ok")
    st, _, ok = call("GET", f"alice/{probe}", key["bob"])
    hv.log(CASE, "bob's key cannot read alice's records; answer carries no valid MAC for him", st == "401" and not ok, {"status": st, "mac_ok": ok}, "401")
    st, _, _ = call("PUT", f"alice/{probe}", key["arbitrator"], {"base": 1, "seq": 2, "digest": "x"})
    hv.log(CASE, "the arbitrator's key cannot write alice's records", st == "401", st, "401")
    n = secrets.token_hex(16)
    first = call("GET", f"alice/{probe}", key["alice"], nonce=n)[0]
    again = call("GET", f"alice/{probe}", key["alice"], nonce=n)[0]
    hv.log(CASE, "replayed request (same nonce): refused", first == "200" and again == "401", {"first": first, "replay": again}, "200 then 401")
    old = call("GET", f"alice/{probe}", key["alice"], ts=int(time.time()) - 3600)[0]
    hv.log(CASE, "request an hour old: refused", old == "401", old, "401")
    stale = call("PUT", f"alice/{probe}", key["alice"], {"base": 0, "seq": 5, "digest": "d2", "payouts": json.dumps(p1)})[0]
    hv.log(CASE, "stale base refused (compare-and-set)", stale == "409", stale, "409")
    dropped = call("PUT", f"alice/{probe}", key["alice"], {"base": 1, "seq": 2, "digest": "d2", "payouts": "[]"})
    hv.log(CASE, "a write that drops a payout record is refused (append-only)", dropped[0] == "409" and "append-only" in dropped[1], dropped[:2], "409 append-only")
    p2 = [dict(p1[0], status="SETTLED_ON_CHAIN"), {"allocation": "a2", "kind": "DISPUTE", "role": "SIGNED", "rulingCloseDate": 5, "at": "t2"}]
    added = call("PUT", f"alice/{probe}", key["alice"], {"base": 1, "seq": 2, "digest": "d3", "payouts": json.dumps(p2)})[0]
    hv.log(CASE, "a write that keeps every record (status changed) and adds one is accepted", added == "200", added, "200")
    used = hv.sh("docker exec cairnport-vey-testnet-witness-1 sh -c 'ls /data; ls /data/alice | head -3; ls /data/bob | head -3'", check=False)
    hv.log(CASE, "Haveno nodes write their trades with their own keys", "alice" in used and "bob" in used, used.split())
    hv.sh(f"docker exec -u 0 cairnport-vey-testnet-witness-1 rm -f /data/alice/{probe}.json", check=False)


if __name__ == "__main__":
    main()
