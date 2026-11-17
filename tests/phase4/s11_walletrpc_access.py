"""Scenario 11: direct wallet-rpc access on the host cannot bypass the guard.

Haveno starts every monero-wallet-rpc with a random per-instance rpc-login (32 random bytes, hex),
passed through a 0600 config file that is deleted right after start, and binds it to 127.0.0.1.
For every running Haveno wallet-rpc this checks:
  - the config file named on its command line is gone, and the command line holds no rpc-login;
  - JSON-RPC get_version with no credentials, and with wrong credentials, is refused (401);
  - another uid (nobody) cannot read /proc/<pid>/environ or /proc/<pid>/mem;
  - the port is not reachable from another host on the testnet network (tester container).
Residual risk, recorded as OBSERVED: root, or code running as the Haveno user, can still read the
login from the process memory. That is the same trust boundary as the Haveno process itself.
"""
import json
import re

import hv

CASE = "s11-walletrpc-access"
TESTER = "cairnport-vey-testnet-tester-1"
BODY = json.dumps({"jsonrpc": "2.0", "id": "0", "method": "get_version"})


def procs():
    out = hv.hexec("for p in $(pgrep -f '^/home/vey/haveno/.*/monero-wallet-rpc'); do "
                   "echo \"$p $(tr '\\0' ' ' </proc/$p/cmdline)\"; done")
    rows = []
    for line in out.splitlines():
        pid, cmd = line.split(" ", 1)
        port = re.search(r"--rpc-bind-port (\d+)", cmd)
        conf = re.search(r"--config-file (\S+)", cmd)
        ip = re.search(r"--rpc-bind-ip (\S+)", cmd)
        rows.append({"pid": pid, "cmd": cmd, "port": port and port.group(1), "conf": conf and conf.group(1),
                     "ip": ip and ip.group(1)})
    return rows


def http_code(port, auth=""):
    return hv.hexec(f"curl -s -o /dev/null -w '%{{http_code}}' -m 5 {auth} -H 'Content-Type: application/json' "
                    f"-d '{BODY}' http://127.0.0.1:{port}/json_rpc || true").strip()


def main():
    rows = procs()
    hv.log(CASE, "Haveno wallet-rpc processes found", len(rows) > 0, len(rows))
    for r in rows:
        tag = f"pid {r['pid']} port {r['port']}"
        hv.log(CASE, f"{tag}: bound to 127.0.0.1 only", r["ip"] == "127.0.0.1", r["ip"])
        hv.log(CASE, f"{tag}: no rpc-login on the command line", "rpc-login" not in r["cmd"], None)
        gone = hv.hexec(f"test -e {r['conf']} && echo present || echo gone").strip()
        gone_root = hv.hexec(f"test -e {r['conf']} && echo present || echo gone", user="root").strip()
        hv.log(CASE, f"{tag}: login config file deleted after start", gone == "gone" and gone_root == "gone",
               {"conf": r["conf"], "as_vey": gone, "as_root": gone_root})
        none = http_code(r["port"])
        hv.log(CASE, f"{tag}: get_version without credentials refused", none == "401", none, "401")
        wrong = http_code(r["port"], "--digest -u haveno:" + "0" * 64)
        hv.log(CASE, f"{tag}: get_version with wrong credentials refused", wrong == "401", wrong, "401")
        env = hv.hexec(f"cat /proc/{r['pid']}/environ >/dev/null 2>&1 && echo read || echo denied", user="nobody").strip()
        mem = hv.hexec(f"python3 -c \"open('/proc/{r['pid']}/mem','rb')\" >/dev/null 2>&1 && echo read || echo denied",
                       user="nobody").strip()
        hv.log(CASE, f"{tag}: another uid cannot read its environment or memory", env == "denied" and mem == "denied",
               {"environ": env, "mem": mem})
        remote = hv.sh(f"docker exec {TESTER} sh -c \"curl -s -o /dev/null -w '%{{http_code}}' -m 5 "
                       f"http://{hv.HOST}:{r['port']}/json_rpc; echo \\\" rc=\\$?\\\"\"", check=False).strip()
        hv.log(CASE, f"{tag}: not reachable from another host on the network", remote.startswith("000") and "rc=7" in remote,
               remote, "connection refused (000 rc=7)")
    ports = hv.hexec("ss -ltnH 2>/dev/null | awk '{print $4}' || netstat -ltn | awk 'NR>2{print $4}'")
    exposed = [p for p in ports.split() if not p.startswith(("127.0.0.1:", "[::1]:", "::1:"))]
    hv.log(CASE, "listening sockets in the Haveno container not bound to loopback (Haveno P2P/API only)", None, exposed)
    hv.log(CASE, "residual risk: root, or code running as the Haveno user, can read the login from process memory",
           None, None, note="same trust boundary as the Haveno daemon itself; not testable as a refusal")


if __name__ == "__main__":
    main()
