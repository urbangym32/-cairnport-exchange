"""Crypto payments stage 1: clients for the Bitcoin and Monero regtest payment chains (tests/crypto1/chains.sh).

The buyer (alice) pays from her own wallet on the payment chain; the seller (bob) checks his own wallet. Nothing here
touches the VEY escrow: that stays in the Haveno nodes."""
import base64
import json
import os
import time
import urllib.error
import urllib.request

SECRETS = os.environ.get("CHAINS_SECRETS", "/home/claude/crypto1/secrets")
BTC_URL = "http://127.0.0.1:18443"
XMRD_URL = "http://127.0.0.1:58081"
XMR_WALLET = {"alice": "http://127.0.0.1:58091", "bob": "http://127.0.0.1:58092"}
SAT = 10 ** 8
PICO = 10 ** 12
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # loopback only, never the outside proxy


def _post(url, payload, auth=None):
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    if auth:
        req.add_header("Authorization", "Basic " + base64.b64encode(auth.encode()).decode())
    try:
        with _opener.open(req, timeout=120) as r:
            out = json.loads(r.read())
    except urllib.error.HTTPError as e:  # bitcoind reports RPC errors with HTTP 500 and a JSON body
        out = json.loads(e.read() or b"{}") or {"error": str(e)}
    if out.get("error"):
        raise RuntimeError(f"{url} {payload.get('method')}: {out['error']}")
    return out["result"]


def btc(method, *params, wallet=None):
    url = BTC_URL + (f"/wallet/{wallet}" if wallet else "")
    pw = open(os.path.join(SECRETS, "btc-rpc.pw")).read().strip()
    return _post(url, {"jsonrpc": "1.0", "id": "c", "method": method, "params": list(params)}, "cairnport:" + pw)


def xmrd(method, params=None):
    return _post(XMRD_URL + "/json_rpc", {"jsonrpc": "2.0", "id": "0", "method": method, "params": params or {}})


def xmrw(who, method, params=None):
    return _post(XMR_WALLET[who] + "/json_rpc", {"jsonrpc": "2.0", "id": "0", "method": method, "params": params or {}})


def setup():
    """Wallets for alice (buyer, funded) and bob (seller) on both chains. Returns bob's receive addresses."""
    loaded = btc("listwallets")
    for w in ("alice", "bob"):
        if w not in loaded:
            try:
                btc("loadwallet", w)
            except RuntimeError:
                btc("createwallet", w)
    if btc("getbalance", wallet="alice") < 10:
        btc("generatetoaddress", 110, btc("getnewaddress", wallet="alice"))
    for w in ("alice", "bob"):
        try:
            xmrw(w, "open_wallet", {"filename": w, "password": ""})
        except RuntimeError:
            xmrw(w, "create_wallet", {"filename": w, "password": "", "language": "English"})
    alice_xmr = xmrw("alice", "get_address")["address"]
    if xmrw("alice", "get_balance")["unlocked_balance"] < 50 * PICO:
        xmrd("generateblocks", {"amount_of_blocks": 80, "wallet_address": alice_xmr})
        xmrd("generateblocks", {"amount_of_blocks": 70, "wallet_address": alice_xmr})  # coinbase unlock (60)
        xmrw("alice", "refresh")
    return {"BTC": btc("getnewaddress", "cairnport-seller", "bech32", wallet="bob"),
            "XMRM": xmrw("bob", "get_address")["address"]}


def pay(code, address, amount_atomic):
    """The buyer pays from her own wallet. amount_atomic: satoshis for BTC, piconero for Monero. Returns the txid."""
    if code == "BTC":
        return btc("sendtoaddress", address, f"{amount_atomic / SAT:.8f}", wallet="alice")
    xmrw("alice", "refresh")
    return xmrw("alice", "transfer", {"destinations": [{"amount": amount_atomic, "address": address}], "priority": 0})["tx_hash"]


def confirm(code, blocks):
    if code == "BTC":
        btc("generatetoaddress", blocks, btc("getnewaddress", wallet="alice"))
    else:
        xmrd("generateblocks", {"amount_of_blocks": blocks, "wallet_address": xmrw("alice", "get_address")["address"]})


def seller_sees(code, txid, address, amount_atomic):
    """What the seller's own wallet says about the payment: amount received at his address and confirmations."""
    if code == "BTC":
        tx = btc("gettransaction", txid, wallet="bob")
        got = sum(int(round(d["amount"] * SAT)) for d in tx["details"] if d["category"] == "receive" and d["address"] == address)
        return {"received": got, "confirmations": tx["confirmations"], "enough": got >= amount_atomic}
    xmrw("bob", "refresh")
    t = xmrw("bob", "get_transfer_by_txid", {"txid": txid})["transfer"]
    got = int(t["amount"]) if t.get("address") == address or t.get("subaddr_index", {}).get("minor", 0) == 0 else 0
    return {"received": got, "confirmations": t.get("confirmations", 0), "enough": got >= amount_atomic}


def wait_seen(code, txid, address, amount_atomic, confs, timeout=300):
    end = time.time() + timeout
    while time.time() < end:
        try:
            s = seller_sees(code, txid, address, amount_atomic)
            if s["confirmations"] >= confs:
                return s
        except RuntimeError:
            pass
        time.sleep(3)
    raise TimeoutError(f"{code} payment {txid} not at {confs} confirmations")
