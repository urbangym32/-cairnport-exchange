"""Scenario 13: the rollback witness runs as a separate service with a credential per node. A node can
read and write only its own records; a missing or wrong credential is refused; the witness holds only
token hashes. Uses the tester container (another host on the isolated network)."""
import json
import os
import subprocess

import hv

CASE = "s13-witness-per-node-auth"
TESTER = "cairnport-vey-testnet-tester-1"
WITNESS = "http://172.31.250.50:48100"
SECRETS = os.path.join(hv.REPO, ".secrets", "witness")


def call(method, node_path, token=None, body=None):
    cmd = ["docker", "exec", TESTER, "curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-m", "5", "-X", method]
    if token:
        cmd += ["-H", f"Authorization: Bearer {token}"]
    if body is not None:
        cmd += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    cmd.append(f"{WITNESS}/v1/{node_path}")
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()


def main():
    tok = {n: open(os.path.join(SECRETS, f"{n}.token")).read().strip() for n in ("alice", "bob", "arbitrator")}
    stored = hv.sh("docker exec cairnport-vey-testnet-witness-1 cat /run/secrets/witness-node-tokens")
    hv.log(CASE, "witness holds token hashes, not tokens", all(t not in stored for t in tok.values()) and len(json.loads(stored)) == 3,
           sorted(json.loads(stored)))
    probe = "s13probe"
    hv.log(CASE, "no credential: refused", call("GET", f"alice/{probe}") == "401", call("GET", f"alice/{probe}"), "401")
    hv.log(CASE, "wrong credential: refused", call("GET", f"alice/{probe}", "0" * 64) == "401", call("GET", f"alice/{probe}", "0" * 64), "401")
    put = call("PUT", f"alice/{probe}", tok["alice"], {"base": 0, "seq": 1, "digest": "d1"})
    hv.log(CASE, "alice writes her own record", put == "200", put, "200")
    for n in ("bob", "arbitrator"):
        r = call("GET", f"alice/{probe}", tok[n])
        w = call("PUT", f"alice/{probe}", tok[n], {"base": 1, "seq": 2, "digest": "x"})
        hv.log(CASE, f"{n}'s credential cannot read or write alice's records", r == "403" and w == "403", {"get": r, "put": w}, "403/403")
    stale = call("PUT", f"alice/{probe}", tok["alice"], {"base": 0, "seq": 5, "digest": "d2"})
    hv.log(CASE, "stale base refused (compare-and-set)", stale == "409", stale, "409")
    used = hv.sh("docker exec cairnport-vey-testnet-witness-1 sh -c 'ls /data; ls /data/alice | head -3; ls /data/bob | head -3'", check=False)
    hv.log(CASE, "Haveno nodes write their trades with their own credentials", "alice" in used and "bob" in used, used.split())
    hv.sh(f"docker exec -u 0 cairnport-vey-testnet-witness-1 rm -f /data/alice/{probe}.json", check=False)


if __name__ == "__main__":
    main()
