#!/usr/bin/env python3
"""Client for the always-on seller's Cairnport daemon and its two Bitcoin nodes (see cairnport-seller-box.sh)."""
from decimal import Decimal
import base64, hashlib, json, os, re, secrets, socket, struct, sys, tempfile, time, urllib.error, urllib.request

NODE = "/etc/cairnport/nodes/seller"
CONF = "/etc/cairnport/seller.json"
DATA = "/var/lib/cpseller/app"
ACCOUNT = "Always-on seller BTC"
VEY = 10 ** 12
COOLING = 24 * 3600
PROTO = r'''
syntax = "proto3";
package io.haveno.protobuffer;
service GetVersion { rpc GetVersion (E) returns (VersionReply) {} }
message E {}
message VersionReply { string version = 1; }
service Account {
  rpc AccountExists (E) returns (B) {}
  rpc IsAccountOpen (E) returns (B) {}
  rpc CreateAccount (S) returns (E) {}
  rpc OpenAccount (S) returns (E) {}
  rpc IsAppInitialized (E) returns (B) {}
}
message B { bool v = 1; }
message S { string v = 1; }
service CairnportUser {
  rpc GetDeclaration (E) returns (Declaration) {}
  rpc AcceptDeclaration (S) returns (E) {}
  rpc GetPaymentStatus (S) returns (PaymentStatusReply) {}
}
message Declaration { string text = 1; string text_sha256 = 2; bool accepted = 3; }
message TradePaymentStatus { string trade_id = 1; string code = 2; string text = 3; }
message PaymentStatusReply { repeated TradePaymentStatus trades = 1; }
service PaymentAccounts {
  rpc GetPaymentAccounts (E) returns (PaymentAccountsReply) {}
  rpc CreateCryptoCurrencyPaymentAccount (NewCrypto) returns (PaymentAccountReply) {}
}
message PaymentAccount { string id = 1; string account_name = 4; }
message PaymentAccountsReply { repeated PaymentAccount payment_accounts = 1; }
message PaymentAccountReply { PaymentAccount payment_account = 1; }
message NewCrypto { string account_name = 1; string currency_code = 2; string address = 3; bool trade_instant = 4; }
service Wallets {
  rpc GetBalances (S) returns (BalancesReply) {}
  rpc GetXmrSeed (E) returns (S) {}
  rpc GetXmrPrimaryAddress (E) returns (S) {}
  rpc CreateXmrSweepTxs (S) returns (Txs) {}
  rpc RelayXmrTxs (Relay) returns (Hashes) {}
}
message BalancesReply { Balances balances = 1; }
message Balances { XmrBalance xmr = 2; }
message XmrBalance { uint64 balance = 1; uint64 available = 2; uint64 pending = 3; uint64 offers = 4; uint64 trades = 5; }
message Tx { string hash = 1; string fee = 2; string metadata = 9; }
message Txs { repeated Tx txs = 1; }
message Relay { repeated string metadatas = 1; }
message Hashes { repeated string hashes = 2; }
service Offers {
  rpc GetMyOffers (OffersRequest) returns (OffersReply) {}
  rpc PostOffer (PostOfferRequest) returns (OfferReply) {}
  rpc CancelOffer (S) returns (E) {}
}
message OffersRequest { string direction = 1; string currency_code = 2; }
message Offer { string id = 1; string price = 3; uint64 amount = 6; string volume = 13; string state = 22; bool is_activated = 23; }
message OffersReply { repeated Offer offers = 1; }
message OfferReply { Offer offer = 1; }
message PostOfferRequest { string currency_code = 1; string direction = 2; string price = 3; bool use_market_based_price = 4;
  double market_price_margin_pct = 5; uint64 amount = 6; uint64 min_amount = 7; double security_deposit_pct = 8; bool reserve_exact_amount = 10;
  string payment_account_id = 11; uint64 approved_max_deposit_fee = 17; }
service Trades {
  rpc GetTrades (TradesRequest) returns (TradesReply) {}
  rpc GetDepositFeeQuote (QuoteRequest) returns (S) {}
  rpc CompleteTrade (S) returns (E) {}
  rpc ConfirmPaymentReceived (S) returns (E) {}
}
message TradesRequest { oneof o { int32 category = 1; } }
message Trade { string trade_id = 2; string short_id = 3; uint64 date = 4; string role = 5; uint64 amount = 6; string phase = 21; string dispute_state = 24;
  bool is_payment_received = 29; bool is_payout_published = 30; bool is_payout_unlocked = 32; bool is_completed = 33; string trade_volume = 36; }
message TradesReply { repeated Trade trades = 1; }
message QuoteRequest { uint64 amount = 1; bool as_seller = 2; double security_deposit_pct = 3; }
'''


def read(p):
    with open(p) as f:
        return f.read().strip()


def write(p, text, like=None):
    fd, t = tempfile.mkstemp(dir=os.path.dirname(p))
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(t, 0o644 if like is None else 0o600)
    if like:
        s = os.stat(like)
        os.chown(t, s.st_uid, s.st_gid)
    os.replace(t, p)


class Daemon:
    def __init__(self):
        import grpc
        from grpc_tools import protoc
        d = tempfile.mkdtemp(prefix="cpseller-")
        write(d + "/cs.proto", PROTO)
        if protoc.main(["protoc", "-I" + d, "--python_out=" + d, "--grpc_python_out=" + d, d + "/cs.proto"]):
            sys.exit("protoc failed")
        sys.path.insert(0, d)
        import cs_pb2, cs_pb2_grpc
        self.grpc, self.pb, self.g = grpc, cs_pb2, cs_pb2_grpc
        self.ch = grpc.insecure_channel("127.0.0.1:" + read(NODE + "/port"), options=[("grpc.enable_http_proxy", 0)])
        self.md = [("password", read(NODE + "/api-password"))]

    def __call__(self, service, method, req=None, timeout=180):
        stub = getattr(self.g, service + "Stub")(self.ch)
        for wait in (1.2, 2, 5, 25, 40, None):
            try:
                return getattr(stub, method)(req if req is not None else self.pb.E(), metadata=self.md, timeout=timeout)
            except self.grpc.RpcError as e:  # the app allows one call of a kind per second, some only 3 per minute
                if wait is None or "maximum allowed number" not in (e.details() or ""):
                    raise
                time.sleep(wait)

    def s(self, v):
        return self.pb.S(v=v)


def why(e):
    return e.details() if hasattr(e, "details") and callable(e.details) else str(e)


# ---- nodes
class RpcError(Exception):
    pass


def btc(port, method, *params, timeout=60):
    auth = base64.b64encode(("cairnport:" + read("/etc/cairnport/btc-rpc-password")).encode()).decode()
    r = urllib.request.Request(f"http://127.0.0.1:{port}/", json.dumps({"method": method, "params": params}).encode(),
                               {"Authorization": "Basic " + auth, "Content-Type": "application/json"})
    try:
        body = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=timeout).read()
    except urllib.error.HTTPError as e:
        body = e.read()
    out = json.loads(body)
    if out.get("error"):
        raise RpcError(out["error"].get("message", str(out["error"])))
    return out["result"]


def vey_info():
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:58081/get_info", timeout=20) as r:
        return json.loads(r.read())


def btc_problem():
    """Why the two Bitcoin nodes are not ready for sales yet, or None."""
    tips = []
    for name, port in (("1", 8332), ("2", 8342)):
        try:
            i = btc(port, "getblockchaininfo")
        except Exception as e:
            waiting = name == "2" and not os.path.exists("/var/lib/cpnodes/.btc-ready")
            return "Bitcoin node 2 starts when node 1 has finished its first sync" if waiting and isinstance(e, OSError) else f"Bitcoin node {name} does not answer ({e})"
        if i["initialblockdownload"] or i["blocks"] != i["headers"]:
            return f"Bitcoin node {name} is syncing: {i['verificationprogress'] * 100:.1f}%"
        tips.append(i["blocks"])
    h = min(tips)
    return None if btc(8332, "getblockhash", h) == btc(8342, "getblockhash", h) else "the two Bitcoin nodes disagree"


# ---- start
def cmd_wait_vey():
    end, shown = time.time() + 6 * 3600, 0
    while time.time() < end:
        try:
            i = vey_info()
            if i.get("synchronized") and i["height"] >= i.get("target_height", 0) and i["height"] > 1:
                return print(f"VEY node is in sync at block {i['height']}")
            if time.time() - shown > 60:
                shown = time.time()
                print(f"  block {i['height']} of {i.get('target_height') or '?'}", flush=True)
        except (OSError, ValueError):
            pass
        time.sleep(5)
    sys.exit("the VEY node is not in sync after 6 hours")


def cmd_open():
    d = Daemon()
    end = time.time() + 900
    while True:
        try:
            v = d("GetVersion", "GetVersion", timeout=10).version
            break
        except d.grpc.RpcError as e:
            if time.time() > end:
                sys.exit("the app's API did not answer: " + why(e))
            time.sleep(3)
    pw = d.s(read(NODE + "/account-password"))
    if not d("Account", "IsAccountOpen").v:
        d("Account", "OpenAccount" if d("Account", "AccountExists").v else "CreateAccount", pw, 900)
    end = time.time() + 6600  # a wallet that has much to catch up must not be cut off, it would start over
    while not d("Account", "IsAppInitialized").v:
        if time.time() > end:
            sys.exit("the app did not finish starting (see " + DATA + "/haveno.log)")
        time.sleep(5)
    print("Cairnport", v, "is running")


# ---- Bitcoin payout wallet
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58check(s):
    n = 0
    for c in s:
        n = n * 58 + B58.index(c)
    raw = n.to_bytes(82, "big")
    if hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4] != raw[-4:]:
        raise ValueError
    return raw[:-4]


def b58enc(raw):
    raw += hashlib.sha256(hashlib.sha256(raw).digest()).digest()[:4]
    n, out = int.from_bytes(raw, "big"), ""
    while n:
        n, r = divmod(n, 58)
        out = B58[r] + out
    return out


def descriptor_keys(master, regtest=False):
    """zpub (Electrum, native segwit) -> the same key as xpub/tpub, which Bitcoin Core reads."""
    try:
        raw = b58check(master)
    except ValueError:
        raise SystemExit("the first part is not a complete public key; copy the whole line from Electrum again")
    if raw[:4] != bytes.fromhex("04b24746"):
        raise SystemExit("that is not a native segwit wallet key (it must start with zpub); make a new standard Electrum wallet and use that one")
    return b58enc(bytes.fromhex("043587cf" if regtest else "0488b21e") + raw[4:])


def check_line(line, message, chain="main"):
    """The line from Electrum -> (watch descriptor, account address). Same three checks as the desktop app:
    a public key only, a signature by its first address, and its third address as the seller's own wallet shows it."""
    p = line.strip().strip("'\"").split()
    if len(p) != 4 or not re.fullmatch(r"zpub[1-9A-HJ-NP-Za-km-z]{107}", p[0]):
        raise SystemExit("that is not the line Electrum shows (zpub..., signature, 8 characters, True)")
    master, sig, tail, unused = p
    if unused != "True":
        raise SystemExit("this Electrum wallet was already used; make a new one that only this server gives out addresses from")
    x = descriptor_keys(master, chain != "main")
    desc = btc(8332, "getdescriptorinfo", f"wpkh({x}/0/*)")
    if desc["hasprivatekeys"]:
        raise SystemExit("that holds a private key; nothing was saved")
    desc = desc["descriptor"]
    if len(tail) != 8 or not btc(8332, "deriveaddresses", desc, [2, 2])[0].endswith(tail):
        raise SystemExit("the third address does not match this key; copy the whole line again")
    try:
        raw = bytearray(base64.b64decode(sig, validate=True))
    except ValueError:
        raw = b""
    if len(raw) != 65:
        raise SystemExit("the signature is not complete; copy the whole line again")
    raw[0] -= 8 if 39 <= raw[0] <= 42 else 4 if 35 <= raw[0] <= 38 else 0
    legacy = btc(8332, "deriveaddresses", btc(8332, "getdescriptorinfo", f"pkh({x}/0/*)")["descriptor"], [0, 0])[0]  # verifymessage knows only this form
    if not btc(8332, "verifymessage", legacy, base64.b64encode(raw).decode(), message):
        raise SystemExit("the signature is not from this wallet's first address, or the text was changed")
    change = btc(8332, "deriveaddresses", btc(8332, "getdescriptorinfo", f"wpkh({x}/1/*)")["descriptor"], [0, 0])[0]
    return desc, change


def console_line(message):
    return ("(lambda a: ' '.join([getmpk(), signmessage(a[0], " + json.dumps(message) + "), a[2][-8:], "
            "str(not any(wallet.adb.is_used(x) for x in a))]))(wallet.get_receiving_addresses())")


def ask_yes(q):
    return input(q + " Type yes and press Enter: ").strip().lower() == "yes"


def watch_file():
    return DATA + "/cairnport-payment-watch.json"


def linked():
    try:
        return json.loads(read(watch_file()))
    except OSError:
        return {}


def cmd_link_wallet():
    d = Daemon()
    dec = d("CairnportUser", "GetDeclaration")
    if not dec.accepted:
        print("\nCairnport asks every trader to confirm this:\n\n" + dec.text + "\n")
        if not ask_yes("Is this true for you?"):
            sys.exit("not confirmed, so this server cannot trade")
        d("CairnportUser", "AcceptDeclaration", d.s(dec.text_sha256))
    if linked():
        return print("The Bitcoin payout wallet is already linked")
    chain = btc(8332, "getblockchaininfo")["chain"]
    message = "Cairnport always-on seller payout wallet, " + secrets.token_hex(16) + ". Sign this only in your own wallet; never send it to anyone"
    print("\n" + "=" * 70 + "\nOn your PC, open Electrum and make a NEW standard wallet for these sales\n"
          "(File > New/Restore, write its words down on paper). Then View > Show Console,\npaste this whole line there and press Enter:\n\n"
          + console_line(message) + "\n\nIt answers with one line that starts with zpub. That line holds no secret.")
    while True:
        try:
            desc, address = check_line(input("Paste that line here: "), message, chain)
            break
        except SystemExit as e:
            print("Not accepted:", e)
    if chain != "main":  # only this kit's own test: the app takes real Bitcoin addresses only
        address = "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"
    acct = next((a.id for a in d("PaymentAccounts", "GetPaymentAccounts").payment_accounts if a.account_name == ACCOUNT), None) or \
        d("PaymentAccounts", "CreateCryptoCurrencyPaymentAccount", d.pb.NewCrypto(account_name=ACCOUNT, currency_code="BTC", address=address)).payment_account.id
    write(watch_file(), json.dumps({acct: desc}), like=DATA)
    write("/etc/cairnport/seller-linked-at", str(int(time.time())))
    print("Payout wallet linked. Its first address is", btc(8332, "deriveaddresses", desc, [0, 0])[0], "- check that Electrum's Receive list shows the same one.")


# ---- offers
def conf():
    return json.loads(read(CONF))


def committed(d):
    """VEY on offer, in open sales and already sold, in atomic units."""
    offers = list(d("Offers", "GetMyOffers", d.pb.OffersRequest(direction="SELL", currency_code="BTC")).offers)
    trades = [t for c in (0, 1) for t in d("Trades", "GetTrades", d.pb.TradesRequest(category=c)).trades]
    # an offer that was just taken can show in both lists for a moment: count it once
    ids = {t.trade_id for t in trades}
    offers = [o for o in offers if o.id not in ids]
    return offers, trades, sum(o.amount for o in offers) + sum({t.trade_id: t.amount for t in trades}.values())


def not_ready(d):
    if not linked():
        return "the Bitcoin payout wallet is not linked yet"
    p = btc_problem()
    if p:
        return p
    left = int(read("/etc/cairnport/seller-linked-at")) + COOLING + 600 - time.time()
    if left > 0:
        return f"the payout wallet is used {left / 3600:.1f} hours from now (24-hour safety wait)"
    i = vey_info()
    if not i.get("synchronized"):
        return "the VEY node is catching up"
    return None


def step(d, log):
    for t in d("Trades", "GetTrades", d.pb.TradesRequest(category=0)).trades:
        if t.is_payout_unlocked and not t.is_completed:
            d("Trades", "CompleteTrade", d.s(t.trade_id))
            log(f"sale {t.short_id} finished, {t.amount / VEY:g} VEY sold for {t.trade_volume} BTC")
    c = conf()
    if not c["enabled"]:
        return "selling is off"
    p = not_ready(d)
    if p:
        return "waiting: " + p
    offers, trades, used = committed(d)
    # the app takes only one open sale per exact Bitcoin amount (it could not tell two equal payments apart), so offers
    # up at the same time differ a little: 100, 99, 98...
    taken = {o.amount for o in offers} | {t.amount for t in trades if not t.is_completed}
    size = next(z for z in (int(round(c["size"] * (100 - k) / 100 * 10 ** 4)) * 10 ** 8 for k in range(60)) if z not in taken)
    # RESERVED without a sale is left over from a purchase that failed half-way; it must not block new offers
    up = sum(o.state != "RESERVED" for o in offers)
    if up >= c["open"]:
        return f"{up} offers up"
    if used + size > int(round(c["total"] * VEY)):
        return "the agreed total is on offer or sold"
    fee = int(json.loads(d("Trades", "GetDepositFeeQuote", d.pb.QuoteRequest(amount=size, as_seller=True, security_deposit_pct=0.15)).v)["configured_limit"])
    free = d("Wallets", "GetBalances", d.s("")).balances.xmr.available
    if free < size * 115 // 100 + fee:
        return f"waiting: {free / VEY:g} VEY free, one more offer needs {(size * 115 // 100 + fee) / VEY:.2f}"
    o = d("Offers", "PostOffer", d.pb.PostOfferRequest(currency_code="BTC", direction="SELL", use_market_based_price=True, amount=size, min_amount=size,
          security_deposit_pct=0.15, reserve_exact_amount=True, payment_account_id=next(iter(linked())), approved_max_deposit_fee=fee), 900).offer
    log(f"offer {o.id[:8]} placed: {size / VEY:g} VEY for {o.volume} BTC")
    return f"{up + 1} offers up"


def cmd_offers_loop():
    log = lambda m: print(m, flush=True)
    d, last = Daemon(), None
    while True:
        try:
            now = step(d, log)
        except Exception as e:
            now = "trying again: " + why(e)[:300].replace("Must provide fixed price", "no VEY price yet, at least two price nodes must answer")
        if re.sub(r"[\d.]+", "", now) != re.sub(r"[\d.]+", "", last or ""):
            log(now)
        last = now
        time.sleep(120)


def cmd_sell(size, count, total):
    size, count, total = float(size), int(count), float(total)
    if not (size > 0 and 1 <= count <= 20 and size * count <= total):
        sys.exit("give SIZE OPEN TOTAL, for example: sell 100 2 500")
    write(CONF, json.dumps({"enabled": True, "size": size, "open": count, "total": total}))
    print(f"Selling is on: {count} offers of about {size:g} VEY at a time, {total:g} VEY in total, at Cairnport's fixed price, paid in Bitcoin")


def cmd_stop():
    c = conf()
    c["enabled"] = False
    write(CONF, json.dumps(c))
    d = Daemon()
    time.sleep(2)
    for _ in range(2):  # a second pass catches an offer that was being placed just now
        for o in d("Offers", "GetMyOffers", d.pb.OffersRequest(direction="SELL", currency_code="BTC")).offers:
            try:
                d("Offers", "CancelOffer", d.s(o.id), 300)
                print("offer", o.id[:8], "taken down")
            except d.grpc.RpcError as e:
                print("offer", o.id[:8], "stays:", why(e))
        time.sleep(5)
    print("Selling is off. Open sales still finish by themselves.")


def by_hand(trade_id):
    """True when the app leaves this sale's release to the seller (the paying transaction moves more than 15 BTC in all)."""
    try:
        return json.loads(read(DATA + "/cairnport-payment-watch-state.json"))["trades"][trade_id].get("confirmations", 0) > 100
    except (OSError, ValueError, KeyError):
        return False


def cmd_release(short):
    """Release one sale by hand, but only when both Bitcoin nodes show its full payment."""
    d = Daemon()
    t = next((t for t in d("Trades", "GetTrades", d.pb.TradesRequest(category=0)).trades if t.short_id == short), None)
    if not t:
        sys.exit("no open sale " + short)
    if t.is_payout_published:
        sys.exit("this sale is already released")
    if t.dispute_state not in ("", "NO_DISPUTE"):
        sys.exit("this sale is with the arbitrator (" + t.dispute_state + ")")
    address = json.loads(read(DATA + "/cairnport-payment-watch-state.json"))["trades"][t.trade_id]["address"]
    due = Decimal(t.trade_volume)
    print(f"Looking for {due} BTC on {address}, on both Bitcoin nodes (a few minutes)...", flush=True)
    for name, port in (("1", 8332), ("2", 8342)):
        r = btc(port, "scantxoutset", "start", [f"addr({address})"], timeout=1800)
        got = sum(Decimal(str(u["amount"])) for u in r["unspents"] if r["height"] - u["height"] + 1 >= 6)
        print(f"  Bitcoin node {name}: {got} BTC with 6 or more confirmations")
        if got < due:
            sys.exit("not released: the full payment is not there yet")
    if not ask_yes(f"Release {t.amount / VEY:g} VEY to the buyer? It cannot be undone."):
        sys.exit("nothing released")
    d("Trades", "ConfirmPaymentReceived", d.s(t.trade_id), 900)
    print("Released.")


def cmd_withdraw(address):
    if conf()["enabled"]:
        sys.exit("run 'cairnport-seller stop' first")
    if not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{90,200}", address):
        sys.exit("that is not a VEY address")
    d = Daemon()
    txs = d("Wallets", "CreateXmrSweepTxs", d.s(address), 900).txs
    if not txs:
        sys.exit("there is no free VEY to send")
    free = d("Wallets", "GetBalances", d.s("")).balances.xmr.available
    print(f"This sends every free VEY ({free / VEY:g}, less {sum(int(t.fee) for t in txs) / VEY:g} network fee) to\n{address}\nIt cannot be undone.")
    if not ask_yes("Send it?"):
        sys.exit("nothing sent")
    print("Sent:", *d("Wallets", "RelayXmrTxs", d.pb.Relay(metadatas=[t.metadata for t in txs]), 600).hashes)


def cmd_nodes():
    try:
        i = vey_info()
        print(f"VEY node: block {i['height']} of {max(i.get('target_height') or 0, i['height'])}, in sync: {'yes' if i.get('synchronized') else 'not yet'}")
    except (OSError, ValueError) as e:
        print(f"VEY node: does not answer yet ({e})")
    print("Bitcoin nodes:", btc_problem() or "both in sync and agree")


def cmd_status():
    cmd_nodes()
    d = Daemon()
    try:
        b = d("Wallets", "GetBalances", d.s("")).balances.xmr
        offers, trades, used = committed(d)
        print("Address to fund:", d("Wallets", "GetXmrPrimaryAddress").v)
        print(f"VEY: {b.available / VEY:g} free, {b.pending / VEY:g} waiting for confirmations, {b.offers / VEY:g} in offers, {b.trades / VEY:g} in sales")
        c = conf()
        print("Selling:", f"on, {c['open']} offers of about {c['size']:g} VEY, {c['total']:g} in total" if c["enabled"] else "off")
        for o in offers:
            print(f"  offer {o.id[:8]}: {o.amount / VEY:g} VEY for {o.volume} BTC, {o.state}")
        st = {t.trade_id: t.text or t.code for t in d("CairnportUser", "GetPaymentStatus", d.s("")).trades}
        for t in trades:
            print(f"  sale {t.short_id}: {t.amount / VEY:g} VEY, {'finished' if t.is_completed else st.get(t.trade_id, t.phase)}")
            if not t.is_payout_published and by_hand(t.trade_id):
                print(f"    This one needs you: the buyer paid from a very large Bitcoin transaction. Run: cairnport-seller release {t.short_id}")
        print("Ready to sell:", not_ready(d) or "yes")
    except d.grpc.RpcError as e:
        print("Cairnport does not answer yet:", why(e))


def cmd_seed():
    print(Daemon()("Wallets", "GetXmrSeed").v)


def cmd_onion_check(host, port):
    if not re.fullmatch(r"[a-z2-7]{56}\.onion", host):
        sys.exit("no onion name")
    s = socket.create_connection(("127.0.0.1", 9050), 90)
    s.settimeout(90)
    s.sendall(b"\x05\x01\x00")
    s.recv(2)
    s.sendall(b"\x05\x01\x00\x03" + bytes([len(host)]) + host.encode() + struct.pack(">H", int(port)))
    sys.exit(0 if s.recv(10)[1:2] == b"\x00" else 1)


if __name__ == "__main__":
    cmds = {k[4:].replace("_", "-"): f for k, f in globals().items() if k.startswith("cmd_")}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        sys.exit("usage: cpseller.py " + "|".join(cmds))
    cmds[sys.argv[1]](*sys.argv[2:])
