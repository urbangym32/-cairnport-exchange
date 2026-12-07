"""Phase 4 test client: drives the Haveno daemons (seed, arbitrator, buyer "alice", seller "bob")
running in the `haveno` container of the isolated VEY testnet, over their gRPC APIs, plus the
testnet daemons/miner over JSON-RPC (tests/vey.py). Runs on the host, which can reach the internal
bridge network; nothing here can reach any public network.

Every check is appended to a JSONL results file with a run id, so failing runs are kept next to
passing ones (evidence/phase4/results.jsonl).
"""
import json
import shlex
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "gen"))
sys.path.insert(0, os.path.join(HERE, ".."))

import grpc  # noqa: E402
import grpc_pb2 as pb  # noqa: E402
import grpc_pb2_grpc as rpc  # noqa: E402
import pb_pb2  # noqa: E402

os.environ.setdefault("WALLET_PASSWORD", open(os.path.join(HERE, "..", "..", ".secrets", "wallet-password")).read().strip())
import vey  # noqa: E402

HOST = "172.31.250.40"
PORTS = {"arbitrator": 9998, "alice": 9999, "bob": 10000}
CONTAINER = "cairnport-vey-testnet-haveno-1"
# Security pass (SEC-A4 M1): VEY_TESTNET trusts only Cairnport's own privilege key, never Haveno's public dev key.
# The private key stays outside the repository: CAIRNPORT_PRIVILEGE_KEY_FILE (default /home/claude/p5/secrets/...).
def _privilege_key():
    path = os.environ.get("CAIRNPORT_PRIVILEGE_KEY_FILE", "/home/claude/p5/secrets/cairnport-testnet-privilege.key")
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


DEV_PRIV_KEY = _privilege_key()  # name kept for the existing scripts
ATOMIC = 10 ** 12
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
RESULTS = os.path.join(REPO, "evidence", "phase4", "results.jsonl")
RUN = os.environ.get("RUN_ID", time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))


class Node:
    def __init__(self, name):
        self.name = name
        self.ch = grpc.insecure_channel(f"{HOST}:{PORTS[name]}", options=[("grpc.max_receive_message_length", 64 << 20)])
        self.md = [("password", "apitest")]
        for svc in ("GetVersion", "Account", "DisputeAgents", "Disputes", "Offers", "PaymentAccounts", "Trades", "Wallets", "ShutdownServer"):
            setattr(self, svc.lower(), getattr(rpc, svc + "Stub")(self.ch))

    def call(self, stub, method, req, timeout=180, retries=8):
        last = None
        for i in range(retries):
            try:
                return getattr(getattr(self, stub), method)(req, metadata=self.md, timeout=timeout)
            except grpc.RpcError as e:
                last = e
                code = e.code()
                details = (e.details() or "").lower()
                if code in (grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.RESOURCE_EXHAUSTED) or "rate" in details \
                        or "maximum allowed number" in details:
                    time.sleep(3 + i * 2)
                    continue
                raise
        raise last

    def ready(self, timeout=600):
        t = time.time()
        while time.time() - t < timeout:
            try:
                if self.call("account", "IsAppInitialized", pb.IsAppInitializedRequest(), timeout=10, retries=1).is_app_initialized:
                    return True
            except grpc.RpcError:
                pass
            time.sleep(5)
        raise TimeoutError(f"{self.name} not initialised")

    def address(self):
        return self.call("wallets", "GetXmrPrimaryAddress", pb.GetXmrPrimaryAddressRequest()).primary_address

    def balances(self):
        return self.call("wallets", "GetBalances", pb.GetBalancesRequest()).balances.xmr

    def trade(self, trade_id):
        return self.call("trades", "GetTrade", pb.GetTradeRequest(trade_id=trade_id)).trade

    def trade_or_none(self, trade_id):
        try:
            return self.trade(trade_id)
        except grpc.RpcError:
            return None


def log(case, check, ok, actual=None, expected=None, note=None):
    # ok="refusal": a safety limit refused the action as designed (not a successful trade, not a failure)
    res = "EXPECTED_REFUSAL" if ok == "refusal" else "PASS" if ok else ("OBSERVED" if ok is None else "FAIL")
    row = {"run": RUN, "case": case, "check": check, "result": res,
           "actual": actual, "expected": expected, "note": note, "at": time.strftime("%FT%TZ", time.gmtime())}
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    with open(RESULTS, "a") as f:
        f.write(json.dumps(row, default=str) + "\n")
    print(f"{row['result']:8} {case}: {check} actual={actual!r}" + (f" expected={expected!r}" if expected is not None else ""), flush=True)
    return ok


def sh(cmd, check=True):
    return subprocess.run(cmd, shell=True, check=check, capture_output=True, text=True).stdout


def hexec(cmd, user="vey"):
    return sh(f"docker exec -u {user} {CONTAINER} bash -c {shlex.quote(cmd)}")


def tool_pw_env():
    """0035: tools/recover_trapped.py has no default password. On this testnet the Haveno wallets use Haveno's default
    password; it is kept in a 0600 file in the container and handed to the tool through its environment variable."""
    hexec("f=/home/vey/haveno/tools/.wallet-pw; [ -f $f ] || (umask 077; printf password > $f); chmod 600 $f")
    return 'CAIRNPORT_WALLET_PASSWORD="$(cat /home/vey/haveno/tools/.wallet-pw)"'


def safety_state(node, trade_id):
    """The Cairnport trade-safety anchor record (outside the node's data dir)."""
    out = hexec(f"cat /home/vey/haveno/.cairnport-anchor/{node}/{trade_id}.json 2>/dev/null || true")
    return json.loads(out) if out.strip() else None


def miner_address():
    vey.use("miner", "main")
    return vey.w("miner", "get_address")["address"]


def mine(n):
    vey.mine_blocks(n, miner_address())


def fund(address, vey_amount, outputs=4):
    vey.use("miner", "main")
    vey.w("miner", "refresh")
    each = int(vey_amount * ATOMIC) // outputs
    r = vey.w("miner", "transfer", {"destinations": [{"address": address, "amount": each}] * outputs, "priority": 0})
    return r["tx_hash"]


def wait(pred, what, timeout=900, every=4, mine_each=0):
    t = time.time()
    last = None
    while time.time() - t < timeout:
        try:
            last = pred()
            if last:
                return last
        except grpc.RpcError as e:
            last = f"rpc error: {e.details()}"
        if mine_each:
            mine(mine_each)
        time.sleep(every)
    raise TimeoutError(f"timed out waiting for {what}; last={last}")


def node_cmd(action, node, opts=""):
    """Start or kill one Haveno node inside the container (crash tests)."""
    if action == "kill":
        hexec(f"kill -9 $(cat /home/vey/haveno/{node}.pid) 2>/dev/null; pkill -9 -f '[a]ppDataDir=/home/vey/haveno/{node} ' || true; "
              f"pkill -9 -f '[w]allet-dir /home/vey/haveno/{node}/' || true; true")  # [x] so pkill does not match this shell
    elif action == "stop":
        hexec(f"kill $(cat /home/vey/haveno/{node}.pid) 2>/dev/null; true")
    elif action == "start":
        spec = {"arbitrator": "arbitrator daemon 4444 9998 38090", "alice": "alice daemon 5555 9999 38091", "bob": "bob daemon 6666 10000 38092"}[node]
        # opts are appended to the container's CAIRNPORT_JAVA_OPTS (witness and nudge settings stay)
        hexec((f'CAIRNPORT_JAVA_OPTS="$CAIRNPORT_JAVA_OPTS {opts}" ' if opts else "") + f"bash /opt/haveno/haveno-stack.sh start {spec}")


def wallet_rpc_binaries():
    """For every running monero-wallet-rpc process in the container: pid, the executable path from its
    command line, that file's sha256, and the data dir it serves. (/proc/<pid>/exe is not readable
    without CAP_SYS_PTRACE, so the path comes from argv[0] and the inode is checked to match. From haveno-monero
    0003 the process is non-dumpable and /proc/<pid>/exe cannot be read at all (inode "na"); then the file's
    change time must be before the process started, i.e. the file was not replaced after launch.)"""
    out = hexec("for p in $(pgrep -f '^[^ ]*monero-wallet-rpc '); do exe=$(tr '\\0' '\\n' < /proc/$p/cmdline | head -1); "
                "wd=$(tr '\\0' '\\n' < /proc/$p/cmdline | grep -A1 -- --wallet-dir | tail -1); "
                "echo $p $exe $(sha256sum $exe | cut -d' ' -f1) $(stat -c %i $exe) $(stat -L -c %i /proc/$p/exe 2>/dev/null || echo na) $wd "
                "$(stat -c %Z $exe) $(stat -c %Y /proc/$p); done")
    return [line.split() for line in out.strip().splitlines() if line.strip()]
