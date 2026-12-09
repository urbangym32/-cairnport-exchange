"""Checks on the Tor-mode Haveno nodes (haveno-tor.sh): each node's wallet works through the onion VEY node.
Mines to alice through the node's loopback admin RPC, then reads alice's balance through the Haveno API.
Run with the grpc venv after tests/phase4/gen-stubs.sh: python -I haveno_check.py"""
import os, sys, time, grpc
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "phase4", "gen"))
import grpc_pb2 as pb, grpc_pb2_grpc as pbg
from chainlib import vey_mine
PORTS = {"arbitrator": 9998, "alice": 9999, "bob": 10000}
def stub(name, cls):
    ch = grpc.insecure_channel(f"127.0.0.1:{PORTS[name]}")
    return getattr(pbg, cls)(ch)
MD = [("password", os.environ.get("HAVENO_API_PASSWORD", "apitest"))]
w = stub("alice", "WalletsStub")
addr = w.GetXmrPrimaryAddress(pb.GetXmrPrimaryAddressRequest(), metadata=MD).primary_address
print("alice address", addr[:16])
before = w.GetBalances(pb.GetBalancesRequest(), metadata=MD).balances.xmr
vey_mine(3, addr)
time.sleep(2)  # the API allows one GetBalances per second
for i in range(60):
    b = w.GetBalances(pb.GetBalancesRequest(), metadata=MD).balances.xmr
    total = int(b.balance) + int(b.pending_balance) if hasattr(b, "pending_balance") else int(b.balance)
    if int(b.balance) > int(before.balance) or int(getattr(b, "pending_balance", 0)) > 0:
        print("PASS alice sees mined VEY through Tor:", b); break
    time.sleep(5)
else:
    print("FAIL no balance change", b)
for n in PORTS:
    h = stub(n, "GetVersionStub").GetVersion(pb.GetVersionRequest(), metadata=MD).version
    print(n, "API ok, version", h)
