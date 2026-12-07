"""Phase 5 (FCMP++) test environment: reuses the Phase 4 client (tests/phase4/hv.py, flow.py) against the loopback
stack of tests/phase5/stack.sh and the isolated QA-height Veylorah FCMP++ node on 127.0.0.1:38081.
Adds the FCMP++ checks on transaction data (rct type, FCMP++ proof, no ring members, Carrot outputs)."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "gen"))
sys.path.insert(0, os.path.join(REPO, "tests", "phase4"))
sys.path.insert(0, os.path.join(REPO, "tests"))

import vey  # noqa: E402

vey.NODE = vey.NODE_B = "http://127.0.0.1:38081"
vey.daemon = lambda method, params=None, url=vey.NODE: vey.call(url, method, params)  # default arg was bound to the Phase 4 IP
import hv  # noqa: E402
import flow  # noqa: E402

DATA = os.environ.get("P5_DATA", "/home/claude/p5/t1/haveno")
MINER_ADDR = os.environ.get("P5_MINER_ADDR") or open("/home/claude/p5/miner.addr").read().strip()
hv.HOST = "127.0.0.1"
hv.HERE = HERE  # .setup.json lives here
hv.RESULTS = os.path.join(REPO, "evidence", "phase5", "results.jsonl")
pb = hv.pb


def _local(cmd, user=None):
    return subprocess.run(["bash", "-c", cmd.replace("/home/vey/haveno", DATA)], capture_output=True, text=True).stdout


hv.hexec = _local
hv.miner_address = lambda: MINER_ADDR


def safety_state(node, trade_id):
    p = os.path.join(DATA, ".cairnport-anchor", node, trade_id + ".json")
    if not os.path.exists(p):
        for root, _, files in os.walk(DATA):
            if trade_id + ".json" in files and ".cairnport-anchor" in root and root.rstrip("/").endswith(node):
                p = os.path.join(root, trade_id + ".json")
                break
    return json.load(open(p)) if os.path.exists(p) else None


hv.safety_state = safety_state


def fund(address, vey_amount, outputs=4):
    """Fund by mining blocks to the address (coinbase), then the caller mines past the coinbase unlock."""
    vey.mine_blocks(outputs, address)
    return None


hv.fund = fund


def node_cmd(action, node, opts=""):
    env = dict(os.environ)
    if opts:
        env["CAIRNPORT_JAVA_OPTS"] = (env.get("CAIRNPORT_JAVA_OPTS", "") + " " + opts).strip()
    subprocess.run(["bash", os.path.join(HERE, "stack.sh"), action, node], env=env, check=True)


hv.node_cmd = node_cmd


def tx_json(txid):
    r = vey.other(vey.NODE, "get_transactions", {"txs_hashes": [txid], "decode_as_json": True})
    txs = r.get("txs") or []
    if not txs:
        return None, r
    return json.loads(txs[0]["as_json"]), txs[0]


def fcmp_facts(txid):
    """What the transaction data says about the format: tx version, rct type, whether an FCMP++ proof is present,
    ring members per input (key_offsets), output target types, block height."""
    j, meta = tx_json(txid)
    if j is None:
        return {"found": False}
    rs = j.get("rct_signatures") or {}
    prunable = j.get("rctsig_prunable") or {}
    vins = j.get("vin") or []
    ring_sizes = [len((v.get("key") or {}).get("key_offsets") or []) for v in vins]
    out_types = sorted({next(iter((o.get("target") or {}).keys()), "?") for o in (j.get("vout") or [])})
    return {
        "found": True,
        "version": j.get("version"),
        "rct_type": rs.get("type"),
        "fcmp_pp_proof": any("fcmp" in k.lower() for k in prunable.keys()),
        "prunable_keys": sorted(prunable.keys()),
        "clsag_present": "CLSAGs" in prunable,
        "inputs": len(vins),
        "ring_sizes": ring_sizes,
        "output_target_types": out_types,
        "block_height": meta.get("block_height"),
        "in_pool": meta.get("in_pool"),
    }


def is_fcmp(facts):
    return bool(facts.get("found") and facts.get("rct_type") == 7 and facts.get("fcmp_pp_proof")
                and not facts.get("clsag_present") and all(n == 0 for n in facts.get("ring_sizes", [])))


# Each Node gets its own gRPC subchannel pool, so a node restarted by a test is reached on a fresh connection instead
# of the shared, broken one to the old server (pilot trade 9: "alice not initialised" while alice was up).
_insecure_channel = hv.grpc.insecure_channel


def _own_pool_channel(target, options=None, *a, **k):
    return _insecure_channel(target, list(options or []) + [("grpc.use_local_subchannel_pool", 1)], *a, **k)


hv.grpc.insecure_channel = _own_pool_channel
