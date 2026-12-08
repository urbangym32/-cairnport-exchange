#!/usr/bin/env python3
"""Live P2P check of the Cairnport admin section on a loopback VEY_TESTNET network (seed + alice + bob daemons).

alice becomes an admin (key, root certificate, import), publishes a fixed price, a fee policy and a ban; bob, a
plain node, must show the same policies and audit log. bob (no admin key) must be refused. Then the root key revokes
alice at her second record: her later records stop counting on both nodes, earlier ones stay.

Env: STUBS (dir with grpc_pb2*.py), JAR (daemon-all.jar), ROOT_DIR (testnet root key dir), CAIRNPORT_ROOT_PASSWORD.
"""
import json, os, subprocess, sys, time
sys.path.insert(0, os.environ.get("STUBS", os.path.join(os.path.dirname(__file__), "../phase4/gen")))
import grpc, grpc_pb2 as g, grpc_pb2_grpc as gg

MD = [("password", os.environ.get("API_PASSWORD", "apitest"))]
PW = "admin-password-live-test"
results = []

def stub(port):
    ch = grpc.insecure_channel(f"127.0.0.1:{port}")
    return gg.CairnportAdminStub(ch)

def check(name, ok, info=""):
    results.append({"check": name, "pass": bool(ok), "info": info})
    print(("PASS " if ok else "FAIL ") + name + (" - " + str(info) if info else ""), flush=True)

def tool(*args):
    env = dict(os.environ)
    out = subprocess.run(["java", "-Dcairnport.testHarness=true", "-cp", os.environ["JAR"], "haveno.core.cairnport.admin.CairnportAdminTool",
                          *args, "--dir", os.environ["ROOT_DIR"]], capture_output=True, text=True, env=env, timeout=180)
    if out.returncode != 0: raise RuntimeError(out.stderr[-800:])
    import re
    toks = re.findall(r"[A-Za-z0-9+/]{40,}={0,2}", out.stdout)
    if not toks: raise RuntimeError("no output from the tool: " + out.stdout[-300:])
    return toks[-1]

def wait(fn, secs=90):
    end = time.time() + secs
    while time.time() < end:
        try:
            v = fn()
            if v: return v
        except grpc.RpcError:
            pass
        time.sleep(3)
    return None

def policies(s):
    return s.GetAdminPolicies(g.GetAdminPoliciesRequest(), metadata=MD)

def log(s):
    return s.GetAuditLog(g.GetAuditLogRequest(), metadata=MD).entries

alice, bob = stub(9999), stub(10000)

# 1. alice creates an admin key and gets a certificate from the root key tool
st = wait(lambda: alice.GetAdminStatus(g.GetAdminStatusRequest(), metadata=MD), 180)
check("alice API up", st is not None)
if not st.has_key:
    alice.CreateAdminKey(g.CreateAdminKeyRequest(password=PW), metadata=MD)
st = alice.GetAdminStatus(g.GetAdminStatusRequest(), metadata=MD)
check("alice admin key created", st.has_key and len(st.pub_key) == 66, st.pub_key[:16])
cert = tool("issue-cert", "--admin-pub", st.pub_key, "--label", "Alice (live test)", "--roles", "PRICING,FEES,MODERATION", "--days", "30")
alice.UnlockAdmin(g.UnlockAdminRequest(password=PW), metadata=MD)

# the API asks for the admin password again on every action
try:
    alice.ImportAdminCert(g.ImportAdminCertRequest(cert_base64=cert, admin_password="wrong-password-123"), metadata=MD)
    check("API action with wrong admin password refused", False)
except grpc.RpcError as e:
    check("API action with wrong admin password refused", True, e.details()[:80])
def imp():
    try:
        return alice.ImportAdminCert(g.ImportAdminCertRequest(cert_base64=cert, admin_password=PW), metadata=MD)
    except grpc.RpcError as e:
        print("  import not yet:", e.details()[:120], flush=True); raise
r = wait(imp, 240)
check("certificate imported (ADMIN_ACTIVATED published)", r is not None and r.record.type == "ADMIN_ACTIVATED", r.record.status if r else "")

# 2. alice publishes a price, a fee and a ban
r1 = alice.SetMarketPolicy(g.SetMarketPolicyRequest(market="BTC", mode="FIXED", usd_price="10.00", note="launch price", admin_password=PW), metadata=MD)
check("fixed price published", r1.record.status == "APPLIED", r1.record.status)
r2 = alice.SetFeePolicy(g.SetFeePolicyRequest(market="BTC", maker_fee_pct="0.0015", taker_fee_pct="0.005", note="launch fees", admin_password=PW), metadata=MD)
check("fee policy published", r2.record.status == "APPLIED", r2.record.status)
r3 = alice.AdminAction(g.AdminActionRequest(type="BAN_PAYMENT_ADDRESS", body={"address": "TB1QW508D6QEJXTDG4Y5R3ZARVARY0C5XW7KXPJZSX", "reason": "live test"}, admin_password=PW), metadata=MD)
check("payment address ban published", r3.record.status == "APPLIED", r3.record.status)
try:
    alice.SetMarketPolicy(g.SetMarketPolicyRequest(market="BTC", mode="FIXED", usd_price="1000", admin_password=PW), metadata=MD)
    check("price jump over 10x refused", False)
except grpc.RpcError as e:
    check("price jump over 10x refused", True, e.details()[:80])

# 3. bob sees the same state
def same():
    pa, pb = policies(alice), policies(bob)
    return pb if [ (m.market, m.usd_price, m.record_hash) for m in pb.markets ] == [ (m.market, m.usd_price, m.record_hash) for m in pa.markets ] \
        and len(pb.fees) == 1 and len(pb.banned_payment_addresses) == 1 else None
pb = wait(same, 120)
check("bob shows alice's fixed price", pb is not None and pb.markets[0].usd_price in ("10.00", "10", "10.0"), pb.markets[0].usd_price if pb else "")
check("bob shows the fee policy", pb is not None and abs(pb.fees[0].maker_fee_pct - 0.0015) < 1e-12)
check("bob shows the ban, normalised", pb is not None and pb.banned_payment_addresses[0] == "tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsx")
la, lb = log(alice), log(bob)
check("audit logs identical on both nodes", [(e.hash, e.status) for e in la] == [(e.hash, e.status) for e in lb], f"{len(la)} records")

# 4. bob is not an admin
for name, call in [("SetMarketPolicy", lambda: bob.SetMarketPolicy(g.SetMarketPolicyRequest(market="BTC", mode="MARKET", admin_password=PW), metadata=MD)),
                   ("AdminAction", lambda: bob.AdminAction(g.AdminActionRequest(type="NOTE", body={"text": "hi"}, admin_password=PW), metadata=MD))]:
    try:
        call(); check(f"non-admin {name} refused", False)
    except grpc.RpcError as e:
        check(f"non-admin {name} refused", True, e.details()[:80])

# 5. the root key revokes alice at her price record; the later fee and ban stop counting everywhere
rev = tool("revoke", "--admin-pub", st.pub_key, "--last-valid-hash", r1.record.hash, "--reason", "live test")
bob.RelayAdminRecord(g.RelayAdminRecordRequest(record_base64=rev), metadata=MD)
def revoked():
    pa, pb = policies(alice), policies(bob)
    return (pa, pb) if len(pa.fees) == 0 and len(pb.fees) == 0 and len(pa.markets) == 1 and len(pb.markets) == 1 \
        and not pa.banned_payment_addresses and not pb.banned_payment_addresses else None
rv = wait(revoked, 120)
check("revocation: price kept, later fee and ban void on both nodes", rv is not None)
try:
    alice.SetMarketPolicy(g.SetMarketPolicyRequest(market="BTC", mode="MARKET", admin_password=PW), metadata=MD)
    check("revoked admin refused", False)
except grpc.RpcError as e:
    check("revoked admin refused", True, e.details()[:80])
st2 = alice.GetAdminStatus(g.GetAdminStatusRequest(), metadata=MD)
check("alice status shows revoked", st2.revoked)
lb = log(bob)
check("bob's audit log lists the revocation and REVOKED records",
      any(e.type == "ROOT_REVOKE" and e.status == "APPLIED" for e in lb) and sum(e.status == "REVOKED" for e in lb) == 2,
      [(e.type, e.status) for e in lb])

out = os.environ.get("OUT", "/tmp/live/results.json")
json.dump(results, open(out, "w"), indent=1)
print(f"{sum(r['pass'] for r in results)}/{len(results)} passed")
sys.exit(0 if all(r["pass"] for r in results) else 1)
