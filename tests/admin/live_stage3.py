#!/usr/bin/env python3
"""Live P2P check of admin stage 3 on a loopback VEY_TESTNET network (seed + alice + bob daemons), 2-of-3 root keys.

alice: admin with a software key. bob: admin whose key is on a "hardware wallet" (tests/admin/HwSign.java stands in for
the device's Sign message). Checks root approval, co-signatures across nodes, the pause, tiers, and that one root key
alone cannot revoke while two can.

Env: STUBS, JAR, ROOT1/ROOT2/ROOT3 (testnet root key dirs), CAIRNPORT_ROOT_PASSWORD, OUT (results json).
"""
import json, os, re, subprocess, sys, time
sys.path.insert(0, os.environ.get("STUBS", os.path.join(os.path.dirname(__file__), "../phase4/gen")))
import grpc, grpc_pb2 as g, grpc_pb2_grpc as gg

MD = [("password", "apitest")]
PW = "admin-password-live-test3"
HERE = os.path.dirname(os.path.abspath(__file__))
results = []

def check(name, ok, info=""):
    results.append({"check": name, "pass": bool(ok), "info": str(info)})
    print(("PASS " if ok else "FAIL ") + name + (" - " + str(info) if info else ""), flush=True)

def java(*args):
    out = subprocess.run(["java", "-Dcairnport.testHarness=true", "-cp", os.environ["JAR"], *args], capture_output=True, text=True, timeout=180)
    if out.returncode != 0: raise RuntimeError(out.stderr[-800:])
    return out

def tool(root, *args):
    out = java("haveno.core.cairnport.admin.CairnportAdminTool", *args, "--dir", os.environ[root])
    toks = re.findall(r"[A-Za-z0-9+/]{40,}={0,2}", out.stdout)
    return toks[-1]

def hw(*args):
    # The jar's logger writes coloured log lines to stdout; drop colour codes and log lines.
    text = re.sub(r"\x1b\[[0-9;]*m", "", java(os.path.join(HERE, "HwSign.java"), *args).stdout)
    return [l.strip() for l in text.splitlines() if l.strip() and " DEBUG " not in l and " INFO " not in l and " WARN " not in l][-1]

def wait(fn, secs=120):
    end = time.time() + secs
    while time.time() < end:
        try:
            v = fn()
            if v: return v
        except grpc.RpcError as e:
            print("  waiting:", e.details()[:140], flush=True)
        time.sleep(3)
    return None

alice = gg.CairnportAdminStub(grpc.insecure_channel("127.0.0.1:9999"))
bob = gg.CairnportAdminStub(grpc.insecure_channel("127.0.0.1:10000"))
pol = lambda s: s.GetAdminPolicies(g.GetAdminPoliciesRequest(), metadata=MD)
log = lambda s: s.GetAuditLog(g.GetAuditLogRequest(), metadata=MD).entries
def status_of(s, h):
    for e in log(s):
        if e.hash == h: return e.status
    return None
def relay(rec):
    return alice.RelayAdminRecord(g.RelayAdminRecordRequest(record_base64=rec), metadata=MD).record

# 1. alice: software key, certificate from root 1, approval from root 2
st = wait(lambda: alice.GetAdminStatus(g.GetAdminStatusRequest(), metadata=MD), 240)
check("alice API up", st is not None)
check("network asks for 2 root keys", st.root_threshold == 2, st.root_threshold)
if not st.has_key: alice.CreateAdminKey(g.CreateAdminKeyRequest(password=PW), metadata=MD)
apub = alice.GetAdminStatus(g.GetAdminStatusRequest(), metadata=MD).pub_key
alice.UnlockAdmin(g.UnlockAdminRequest(password=PW), metadata=MD)
acert = tool("ROOT1", "issue-cert", "--admin-pub", apub, "--label", "Alice (stage 3)", "--roles", "PRICING,FEES,SAFETY,MODERATION", "--days", "30")
def imp_a():
    return alice.ImportAdminCert(g.ImportAdminCertRequest(cert_base64=acert, admin_password=PW), metadata=MD)
try:
    wait(lambda: alice.GetAdminStatus(g.GetAdminStatusRequest(), metadata=MD), 5)
    imp_a(); check("unapproved certificate refused", False)
except grpc.RpcError as e:
    check("unapproved certificate refused (one root key is not enough)", "approved" in e.details(), e.details()[:100])
approval = tool("ROOT2", "approve-cert", "--cert", acert)
wait(lambda: relay(approval), 240)
r = wait(imp_a, 240)
check("alice certificate imported after the second root key approved it", r is not None and r.record.status == "LOGGED", r.record.status if r else "")

# 2. bob: hardware key (public key only on the node), certificate from root 1, approval from root 3
priv, bpub = hw("gen").split()
bob.ImportHardwareAdminKey(g.ImportHardwareAdminKeyRequest(pub_key=bpub), metadata=MD)
bst = bob.GetAdminStatus(g.GetAdminStatusRequest(), metadata=MD)
check("bob hardware key registered", bst.hardware_key and bst.pub_key == bpub)
bcert = tool("ROOT1", "issue-cert", "--admin-pub", bpub, "--label", "Bob (hardware)", "--roles", "PRICING,FEES,SAFETY", "--days", "30")
relay(tool("ROOT3", "approve-cert", "--cert", bcert))
wait(lambda: bob.ImportAdminCert(g.ImportAdminCertRequest(cert_base64=bcert), metadata=MD) or True, 240)
def hw_act(stub, typ, body):
    p = stub.PrepareAdminAction(g.PrepareAdminActionRequest(type=typ, body=body), metadata=MD)
    assert re.fullmatch(r"Cairnport admin v1 [0-9a-f]{64}", p.message), p.message
    sig = hw("sign", priv, p.message)
    return stub.SubmitSignedAdminAction(g.SubmitSignedAdminActionRequest(id=p.id, signature=sig), metadata=MD).record
ra = wait(lambda: hw_act(bob, "ADMIN_ACTIVATED", {"label": "Bob (hardware)"}), 240)
check("bob's appointment signed on the device and published", ra is not None and ra.status == "LOGGED", ra.status if ra else "")
try:
    p = bob.PrepareAdminAction(g.PrepareAdminActionRequest(type="NOTE", body={"text": "x"}), metadata=MD)
    bob.SubmitSignedAdminAction(g.SubmitSignedAdminActionRequest(id=p.id, signature=hw("sign", hw("gen").split()[0], p.message)), metadata=MD)
    check("signature from another key refused", False)
except grpc.RpcError as e:
    check("signature from another key refused", "base64" not in e.details(), e.details()[:80])

# 3. fee change: alice proposes, waits; bob co-signs on his node with the device
fee = alice.SetFeePolicy(g.SetFeePolicyRequest(market="BTC", maker_fee_pct="0.0015", taker_fee_pct="0.005", note="launch", admin_password=PW), metadata=MD).record
check("fee change waits for a second admin", fee.status == "PENDING", fee.status)
check("bob's node lists it as waiting", wait(lambda: any(p.record.hash == fee.hash for p in pol(bob).pending)) is not None)
co = hw_act(bob, "COSIGN", {"target": fee.hash, "reason": "agreed"})
check("bob co-signs with the hardware key", co.status == "LOGGED", co.status)
check("fee applies on alice's node after the co-signature", wait(lambda: len(pol(alice).fees) == 1 and status_of(alice, fee.hash) == "APPLIED") is not None)

# 4. first fixed price = switch from market price: needs two; later steps alone
fx = alice.SetMarketPolicy(g.SetMarketPolicyRequest(market="BTC", mode="FIXED", usd_price="10.00", admin_password=PW), metadata=MD).record
check("first fixed price waits (no policy counts as market price)", fx.status == "PENDING", fx.status)
wait(lambda: any(p.record.hash == fx.hash for p in pol(bob).pending))
hw_act(bob, "COSIGN", {"target": fx.hash, "reason": "launch price"})
check("fixed price applies after co-signature", wait(lambda: [m.usd_price for m in pol(alice).markets] == ["10.00"]) is not None)
fx2 = alice.SetMarketPolicy(g.SetMarketPolicyRequest(market="BTC", mode="FIXED", usd_price="11.00", admin_password=PW), metadata=MD).record
check("a later fixed price is a one-admin action", fx2.status == "APPLIED", fx2.status)

# 5. tiers
t1 = alice.AdminAction(g.AdminActionRequest(type="SET_CONFIRMATION_TIERS", body={"market": "BTC", "tiers": "10000000:3,100000000:6,*:12"}, admin_password=PW), metadata=MD).record
check("first tiers wait for a co-signature", t1.status == "PENDING", t1.status)
wait(lambda: any(p.record.hash == t1.hash for p in pol(bob).pending))
hw_act(bob, "COSIGN", {"target": t1.hash, "reason": "ok"})
check("tiers apply on both nodes", wait(lambda: [t.tiers for t in pol(bob).tiers] == ["10000000:3,100000000:6,*:12"] and len(pol(alice).tiers) == 1) is not None)

# 6. pause: alice alone pauses BTC; bob cannot end it alone; alice can
pz = alice.AdminAction(g.AdminActionRequest(type="PAUSE", body={"scope": "BTC", "minutes": "60", "reason": "live test"}, admin_password=PW), metadata=MD).record
check("one admin pauses BTC for 60 minutes", pz.status == "APPLIED", pz.status)
check("bob's node sees the pause", wait(lambda: [p.scope for p in pol(bob).pauses] == ["BTC"]) is not None)
try:
    alice.AdminAction(g.AdminActionRequest(type="PAUSE", body={"scope": "ALL", "minutes": "60", "reason": "again"}, admin_password=PW), metadata=MD)
    check("second pause by the same admin within 24 h refused", False)
except grpc.RpcError as e:
    check("second pause by the same admin within 24 h refused", True, e.details()[:80])
rb = hw_act(bob, "RESUME", {"scope": "BTC", "reason": "not mine"})
check("bob cannot end alice's pause alone", rb.status == "PENDING", rb.status)
ra2 = alice.AdminAction(g.AdminActionRequest(type="RESUME", body={"scope": "BTC", "reason": "all clear"}, admin_password=PW), metadata=MD).record
check("alice ends her own pause", ra2.status == "APPLIED", ra2.status)
check("pause gone on bob's node", wait(lambda: len(pol(bob).pauses) == 0) is not None)

# 7. revocation: one root key changes nothing, two undo bob's records
la = [(e.hash, e.status) for e in log(alice)]
check("audit logs identical on both nodes", wait(lambda: [(e.hash, e.status) for e in log(bob)] == [(e.hash, e.status) for e in log(alice)]) is not None, f"{len(la)} records")
relay(tool("ROOT1", "revoke", "--admin-pub", bpub, "--last-valid-hash", "none", "--reason", "live test"))
time.sleep(8)
s = bob.GetAdminStatus(g.GetAdminStatusRequest(), metadata=MD)
check("one root key alone does not revoke bob", not s.revoked and len(pol(alice).fees) == 1)
relay(tool("ROOT2", "revoke", "--admin-pub", bpub, "--last-valid-hash", "none", "--reason", "live test confirmed"))
check("two root keys revoke bob; his co-signed fee no longer counts", wait(lambda: len(pol(alice).fees) == 0 and len(pol(bob).fees) == 0) is not None)
check("bob refused after revocation", wait(lambda: bob.GetAdminStatus(g.GetAdminStatusRequest(), metadata=MD).revoked) is not None)

ok = all(r["pass"] for r in results)
json.dump(results, open(os.environ.get("OUT", "/tmp/live3/results.json"), "w"), indent=1)
print(f"{sum(r['pass'] for r in results)}/{len(results)} passed", flush=True)
sys.exit(0 if ok else 1)
