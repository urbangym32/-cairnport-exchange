#!/usr/bin/env python3
"""Small client for a Cairnport daemon's API, used by cairnport-box.sh on the arbitrator server.

Holds no keys. Admin actions use hardware-style keys (Electrum "Sign message"): this tool prints the exact line to
sign and the Electrum console command, and the person pastes back only the signature.

Node folder layout (made by cairnport-box.sh): /etc/cairnport/nodes/<name>/{api-password,account-password,port,datadir}
"""
import argparse, json, os, re, sys, tempfile, time, base64

PROTO = r'''
syntax = "proto3";
package io.haveno.protobuffer;
service GetVersion { rpc GetVersion (GetVersionRequest) returns (GetVersionReply) {} }
message GetVersionRequest {}
message GetVersionReply { string version = 1; }
service Account {
  rpc AccountExists (AccountExistsRequest) returns (AccountExistsReply) {}
  rpc IsAccountOpen (IsAccountOpenRequest) returns (IsAccountOpenReply) {}
  rpc CreateAccount (CreateAccountRequest) returns (CreateAccountReply) {}
  rpc OpenAccount (OpenAccountRequest) returns (OpenAccountReply) {}
  rpc IsAppInitialized (IsAppInitializedRequest) returns (IsAppInitializedReply) {}
}
message AccountExistsRequest {}
message AccountExistsReply { bool account_exists = 1; }
message IsAccountOpenRequest {}
message IsAccountOpenReply { bool is_account_open = 1; }
message CreateAccountRequest { string password = 1; }
message CreateAccountReply {}
message OpenAccountRequest { string password = 1; }
message OpenAccountReply {}
message IsAppInitializedRequest {}
message IsAppInitializedReply { bool is_app_initialized = 1; }
service DisputeAgents { rpc RegisterDisputeAgent (RegisterDisputeAgentRequest) returns (RegisterDisputeAgentReply) {} }
message RegisterDisputeAgentRequest { string dispute_agent_type = 1; string registration_key = 2; }
message RegisterDisputeAgentReply {}
service CairnportAdmin {
  rpc GetAdminStatus (GetAdminStatusRequest) returns (GetAdminStatusReply) {}
  rpc ImportAdminCert (ImportAdminCertRequest) returns (ImportAdminCertReply) {}
  rpc RelayAdminRecord (RelayAdminRecordRequest) returns (AdminActionReply) {}
  rpc GetAdminPolicies (GetAdminPoliciesRequest) returns (GetAdminPoliciesReply) {}
  rpc ImportHardwareAdminKey (ImportHardwareAdminKeyRequest) returns (CreateAdminKeyReply) {}
  rpc PrepareAdminAction (PrepareAdminActionRequest) returns (PrepareAdminActionReply) {}
  rpc SubmitSignedAdminAction (SubmitSignedAdminActionRequest) returns (AdminActionReply) {}
}
message GetAdminStatusRequest {}
message GetAdminStatusReply { bool has_key = 1; bool unlocked = 2; string pub_key = 3; string label = 4; repeated string roles = 5;
  int64 cert_expires_at = 6; string cert_problem = 7; bool revoked = 8; bool hardware_key = 9; int64 cert_approved_at = 10;
  repeated string cert_root_keys = 11; int32 root_threshold = 12; }
message ImportAdminCertRequest { string cert_base64 = 1; string admin_password = 2; }
message ImportAdminCertReply { AdminAuditEntry record = 1; }
message RelayAdminRecordRequest { string record_base64 = 1; }
message AdminActionReply { AdminAuditEntry record = 1; }
message ImportHardwareAdminKeyRequest { string pub_key = 1; string password = 2; string signature = 3; string setup_token = 4; }
message CreateAdminKeyReply { string pub_key = 1; string text_to_sign = 2; }
message PrepareAdminActionRequest { string type = 1; map<string, string> body = 2; string admin_password = 3; }
message PrepareAdminActionReply { string id = 1; string message = 2; int64 expires_at = 3; string summary = 4; }
message SubmitSignedAdminActionRequest { string id = 1; string signature = 2; string admin_password = 3; }
message GetAdminPoliciesRequest {}
message AdminMarketPolicy { string market = 1; string mode = 2; string usd_price = 3; int64 effective_at = 4; string record_hash = 5; string admin_label = 6; }
message AdminPendingRecord { AdminAuditEntry record = 1; repeated string signers = 2; int64 expires_at = 3; }
message GetAdminPoliciesReply { repeated AdminMarketPolicy markets = 1; repeated AdminPendingRecord pending = 9; }
message AdminAuditEntry { string hash = 1; string signer = 2; string label = 3; int64 seq = 4; int64 created_at = 5; string type = 6;
  map<string, string> body = 7; string status = 8; string detail = 9; string prev_hash = 10; }
'''

# The three mainnet arbitrators pinned in the release (Haveno 0228): onion:port|sha256 of the signature key
PINNED = [
    "ygv4ox6szyscgcn4ie3c5egqst474yszqmffnd53wyoampl2lehxdayd.onion:9991|ea2c1c729ccb9485cc18d08a2ddc40f2c9e45bfe2ce793ad2e75f7df1942614f",
    "makmavqyklcp5eipxzom7m3wzwydb2swp2u2sihumsamy4grw24wwkyd.onion:9992|85f41335d3595ead44750847f39cadb9d5ccacac4bcc190d594072148b44597e",
    "jqs7r563f2rihv6pumqu2eyay6elu62uvoofregnpb6patshsfixp4ad.onion:9993|4ec255e4d14cf1b0cc35db0acc1d1abdf3248489cb7e75dae4029c9112875faa",
]
NODES = "/etc/cairnport/nodes"


def load_stubs():
    import grpc  # noqa: F401
    from grpc_tools import protoc
    d = tempfile.mkdtemp(prefix="cpctl-")
    with open(os.path.join(d, "cp.proto"), "w") as f:
        f.write(PROTO)
    if protoc.main(["protoc", "-I" + d, "--python_out=" + d, "--grpc_python_out=" + d, os.path.join(d, "cp.proto")]) != 0:
        sys.exit("protoc failed")
    sys.path.insert(0, d)
    import cp_pb2, cp_pb2_grpc
    return cp_pb2, cp_pb2_grpc


def read(path):
    with open(path) as f:
        return f.read().strip()


class Node:
    def __init__(self, name):
        import grpc
        self.name = name
        self.dir = os.path.join(NODES, name)
        self.port = read(os.path.join(self.dir, "port"))
        self.datadir = read(os.path.join(self.dir, "datadir"))
        self.api_pw = read(os.path.join(self.dir, "api-password"))
        self.pb, g = load_stubs()
        ch = grpc.insecure_channel("127.0.0.1:" + self.port, options=[("grpc.enable_http_proxy", 0)])
        self.md = [("password", self.api_pw)]
        self.ver = g.GetVersionStub(ch)
        self.acct = g.AccountStub(ch)
        self.agents = g.DisputeAgentsStub(ch)
        self.admin = g.CairnportAdminStub(ch)

    def call(self, fn, req, timeout=120):
        return fn(req, metadata=self.md, timeout=timeout)

    def wait_api(self, secs=600):
        import grpc
        end = time.time() + secs
        while True:
            try:
                return self.call(self.ver.GetVersion, self.pb.GetVersionRequest(), 10).version
            except grpc.RpcError as e:
                if time.time() > end:
                    sys.exit(f"{self.name}: the API on port {self.port} did not answer: {e.details() if hasattr(e, 'details') else e}")
                time.sleep(3)

    def admin_pw(self):
        return read(os.path.join(self.dir, "admin-password"))


def cmd_open(a):
    n = Node(a.node)
    n.wait_api()
    pw = read(os.path.join(n.dir, "account-password"))
    if not n.call(n.acct.IsAccountOpen, n.pb.IsAccountOpenRequest()).is_account_open:
        if n.call(n.acct.AccountExists, n.pb.AccountExistsRequest()).account_exists:
            n.call(n.acct.OpenAccount, n.pb.OpenAccountRequest(password=pw), 600)
        else:
            if a.no_create:
                sys.exit(f"{n.name}: no account in {n.datadir}; refusing to create a new one (its identity would change)")
            n.call(n.acct.CreateAccount, n.pb.CreateAccountRequest(password=pw), 600)
    end = time.time() + 1800
    while not n.call(n.acct.IsAppInitialized, n.pb.IsAppInitializedRequest()).is_app_initialized:
        if time.time() > end:
            sys.exit(f"{n.name}: the app did not finish starting within 30 minutes (see {n.datadir}/haveno.log)")
        time.sleep(5)
    print(f"{n.name}: account open, app started")


def identity(datadir):
    p = os.path.join(datadir, "cairnport-arbitrator-identity-VEY_MAINNET.txt")
    return read(p) if os.path.exists(p) else None


def cmd_register(a):
    import grpc
    n = Node(a.node)
    ident = identity(n.datadir)
    if ident not in PINNED:
        sys.exit(f"{n.name}: identity {ident!r} is not one of the pinned arbitrators; NOT registering")
    end = time.time() + 1800
    while True:
        try:
            n.call(n.agents.RegisterDisputeAgent, n.pb.RegisterDisputeAgentRequest(dispute_agent_type="arbitrator"), 300)
            break
        except grpc.RpcError as e:
            if time.time() > end:
                sys.exit(f"{n.name}: registering failed: {e.details()}")
            print(f"{n.name}: not yet ({e.details()}), trying again in 30 s", flush=True)
            time.sleep(30)
    print(f"{n.name}: REGISTERED as arbitrator ({ident.split('|')[0]})")


def ask_signature(wallet, line):
    print("\n" + "=" * 78)
    print(f"Sign this in Electrum wallet  {wallet}  (View > Show Console), paste this whole line there:\n")
    print("signmessage(wallet.get_receiving_addresses()[0], " + json.dumps(line) + ")")
    print("\nCheck the text in quotes says what you want. Then paste the signature Electrum shows (the part")
    print("between the quotes) here and press Enter:")
    sig = input("> ").strip().strip("'\"")
    try:
        if len(base64.b64decode(sig, validate=True)) != 65:
            raise ValueError
    except Exception:
        sys.exit("That is not an Electrum signature (65 bytes base64). Run the same command again.")
    return sig


def token_from_log(datadir, after):
    pat = re.compile(r"one-time admin setup token .*?: ([0-9a-f]{32})")
    tok = None
    for f in ("haveno.log",):
        p = os.path.join(datadir, f)
        if os.path.exists(p) and os.path.getmtime(p) >= after - 5:
            with open(p, errors="replace") as fh:
                for l in fh:
                    m = pat.search(l)
                    if m:
                        tok = m.group(1)
    return tok


def cmd_admin_setup(a):
    import grpc
    n = Node(a.node)
    pb = n.pb
    st = n.call(n.admin.GetAdminStatus, pb.GetAdminStatusRequest())
    apw = n.admin_pw()
    if not st.has_key:
        t0 = time.time()
        try:
            n.call(n.admin.ImportHardwareAdminKey, pb.ImportHardwareAdminKeyRequest(pub_key=a.pub, password=apw))
            sys.exit("unexpected: key accepted without a setup token")
        except grpc.RpcError as e:
            if "setup token" not in (e.details() or ""):
                sys.exit(f"{n.name}: {e.details()}")
        tok = None
        for _ in range(20):
            tok = token_from_log(n.datadir, t0)
            if tok:
                break
            time.sleep(1)
        if not tok:
            sys.exit(f"{n.name}: no setup token found in {n.datadir}/haveno.log")
        r = n.call(n.admin.ImportHardwareAdminKey, pb.ImportHardwareAdminKeyRequest(pub_key=a.pub, password=apw, setup_token=tok))
    else:
        if st.pub_key.lower() != a.pub.lower():
            sys.exit(f"{n.name}: this node already holds another admin key ({st.pub_key})")
        r = None
        if not os.path.exists(os.path.join(n.dir, "admin-password-set")):
            r = n.call(n.admin.ImportHardwareAdminKey, pb.ImportHardwareAdminKeyRequest(pub_key=a.pub, password=apw))
    if r is not None and r.text_to_sign:
        print("\nFirst signature: it lets this server send your admin actions (it moves no money).")
        sig = ask_signature(a.wallet, r.text_to_sign)
        n.call(n.admin.ImportHardwareAdminKey, pb.ImportHardwareAdminKeyRequest(pub_key=a.pub, password=apw, signature=sig))
        open(os.path.join(n.dir, "admin-password-set"), "w").close()
        print(f"{n.name}: admin key registered")
    # the second root key's approval, then the certificate
    rec = read(a.approval)
    try:
        n.call(n.admin.RelayAdminRecord, pb.RelayAdminRecordRequest(record_base64=rec))
    except grpc.RpcError as e:
        print(f"{n.name}: approval relay said: {e.details()} (fine if it was already there)")
    cert = read(a.cert)
    end = time.time() + 300
    while True:
        try:
            n.call(n.admin.ImportAdminCert, pb.ImportAdminCertRequest(cert_base64=cert, admin_password=apw))
            break
        except grpc.RpcError as e:
            if "not yet approved" in (e.details() or "") and time.time() < end:
                time.sleep(10)
                continue
            sys.exit(f"{n.name}: certificate refused: {e.details()}")
    st = n.call(n.admin.GetAdminStatus, pb.GetAdminStatusRequest())
    print(f"{n.name}: certificate imported: {st.label} roles {','.join(st.roles)}")
    if a.skip_activate or done(n, "activated"):
        return
    sign_and_submit(n, a.wallet, "ADMIN_ACTIVATED", {"label": st.label})
    mark(n, "activated")


def sign_and_submit(n, wallet, typ, body):
    import grpc
    pb = n.pb
    apw = n.admin_pw()
    try:
        p = n.call(n.admin.PrepareAdminAction, pb.PrepareAdminActionRequest(type=typ, body=body, admin_password=apw))
    except grpc.RpcError as e:
        sys.exit(f"{n.name}: {typ} refused: {e.details()}")
    print(f"\n{typ}: {p.summary}")
    sig = ask_signature(wallet, p.message)
    try:
        r = n.call(n.admin.SubmitSignedAdminAction, pb.SubmitSignedAdminActionRequest(id=p.id, signature=sig, admin_password=apw))
    except grpc.RpcError as e:
        sys.exit(f"{n.name}: {typ} refused: {e.details()}")
    print(f"{n.name}: {typ} published, status {r.record.status or 'OK'} {r.record.detail}")
    return r.record


def done(n, what):
    return os.path.exists(os.path.join(n.dir, "done-" + what))


def mark(n, what):
    open(os.path.join(n.dir, "done-" + what), "w").close()


def cmd_add_arbitrators(a):
    n = Node(a.node)
    for i, line in enumerate(PINNED, 1):
        addr, kh = line.split("|")
        if done(n, f"arbitrator-add-{i}"):
            continue
        sign_and_submit(n, a.wallet, "ARBITRATOR_ADD", {"nodeAddress": addr, "keyHash": kh, "name": f"Arbitrator {i}", "reason": "launch"})
        mark(n, f"arbitrator-add-{i}")


def cmd_cosign(a):
    n = Node(a.node)
    pb = n.pb
    me = n.call(n.admin.GetAdminStatus, pb.GetAdminStatusRequest()).pub_key
    todo = []
    end = time.time() + 600
    while time.time() < end:
        pol = n.call(n.admin.GetAdminPolicies, pb.GetAdminPoliciesRequest())
        todo = [p for p in pol.pending if p.record.type == a.type and me not in p.signers]
        if len(todo) >= a.expect:
            break
        print(f"waiting for {a.expect} pending {a.type} records to reach this node ({len(todo)} so far)...", flush=True)
        time.sleep(20)
    if not todo:
        sys.exit("nothing to co-sign")
    for p in todo:
        sign_and_submit(n, a.wallet, "COSIGN", {"target": p.record.hash, "reason": "launch"})


def cmd_set_price(a):
    n = Node(a.node)
    for m in a.markets.split(","):
        if done(n, f"price-{m}-{a.usd}"):
            continue
        sign_and_submit(n, a.wallet, "SET_MARKET_POLICY", {"market": m, "mode": "FIXED", "usdPrice": a.usd})
        mark(n, f"price-{m}-{a.usd}")


def cmd_status(a):
    n = Node(a.node)
    pb = n.pb
    st = n.call(n.admin.GetAdminStatus, pb.GetAdminStatusRequest())
    pol = n.call(n.admin.GetAdminPolicies, pb.GetAdminPoliciesRequest())
    print(f"admin key: {st.pub_key or 'none'} {st.label} roles={','.join(st.roles)} problem={st.cert_problem or '-'}")
    for m in pol.markets:
        print(f"market VEY/{m.market}: {m.mode} {m.usd_price} USD (by {m.admin_label})")
    for p in pol.pending:
        print(f"pending {p.record.type} {dict(p.record.body)} signers={len(p.signers)}")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("open"); s.add_argument("node"); s.add_argument("--no-create", action="store_true"); s.set_defaults(f=cmd_open)
    s = sp.add_parser("register"); s.add_argument("node"); s.set_defaults(f=cmd_register)
    s = sp.add_parser("admin-setup"); s.add_argument("node"); s.add_argument("--pub", required=True); s.add_argument("--wallet", required=True)
    s.add_argument("--cert", required=True); s.add_argument("--approval", required=True); s.add_argument("--skip-activate", action="store_true"); s.set_defaults(f=cmd_admin_setup)
    s = sp.add_parser("add-arbitrators"); s.add_argument("node"); s.add_argument("--wallet", required=True); s.set_defaults(f=cmd_add_arbitrators)
    s = sp.add_parser("cosign"); s.add_argument("node"); s.add_argument("--wallet", required=True); s.add_argument("--type", default="ARBITRATOR_ADD")
    s.add_argument("--expect", type=int, default=3); s.set_defaults(f=cmd_cosign)
    s = sp.add_parser("set-price"); s.add_argument("node"); s.add_argument("--wallet", required=True); s.add_argument("--usd", default="5")
    s.add_argument("--markets", default="BTC,XMRM"); s.set_defaults(f=cmd_set_price)
    s = sp.add_parser("status"); s.add_argument("node"); s.set_defaults(f=cmd_status)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
