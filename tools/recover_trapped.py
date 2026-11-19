#!/usr/bin/env python3
"""Recover a TRAPPED late deposit from a Cairnport/Haveno escrow (2-of-3 multisig). Testnet tool; standard library only.

A deposit is TRAPPED when it was mined into the escrow after the escrow had already been paid out (Haveno 0029/0030
recovery state TRAPPED, docs/TRAPPED-RECOVERY.md). The escrow is 2-of-3 multisig (buyer, seller, arbitrator), so the
late deposit can only be paid out with two signatures: the trader whose deposit it is, and the arbitrator.

Every command works on a COPY of one party's escrow wallet (xmr_trade_<shortId>_<uid> + .keys from Haveno's wallet
directory) in that party's own --workdir, through a private monero-wallet-rpc on 127.0.0.1. The original wallet file is
never opened or changed. Each party runs only its own commands on its own machine; only the hex files below are passed
between them. Nothing here prints keys, seeds or passwords.

  1. both parties:   export      --wallet W --workdir D --out <party>.info
  2. trader:         create      --wallet W --workdir D --import arbitrator.info --to TRADER_ADDRESS --out recovery.txset
                     (pays the whole escrow balance, i.e. the late deposit, to TRADER_ADDRESS minus the network fee)
  3. arbitrator:     sign-submit --wallet W --workdir D --import trader.info --txset recovery.txset
                     --expect-to TRADER_ADDRESS --expect-deposit DEPOSIT_TX_HASH --max-fee ATOMIC --min-amount ATOMIC
                     (signs only if: the late deposit is on chain; the set holds exactly one transaction; every destination
                     is TRADER_ADDRESS; the fee is at most --max-fee; the amount received is at least --min-amount; amount
                     plus fee is the whole unlocked escrow balance, so no change and nothing else is moved; no unlock time.
                     Then signs and submits; prints the recovery tx hash)

The private wallet-rpc requires a login: a random user and password are made for each run, handed to wallet-rpc in a
0600 config file that is deleted once it has started, and used with HTTP digest authentication.

Options shared by all commands: --password-file (wallet password; default: the env var CAIRNPORT_WALLET_PASSWORD, else
Haveno's default "password"), --daemon (default http://172.31.250.10:48081), --rpc-bin (default: monero-wallet-rpc next
to the wallet directory's node), --testnet (default on).
"""
import argparse
import hashlib
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request


def log(msg):
    print(msg, flush=True)


class Rpc:
    """JSON-RPC client. With a login it answers wallet-rpc's HTTP digest challenge itself (MD5, qop=auth) on the same
    connection: epee keeps the digest nonce per connection, and urllib's HTTPDigestAuthHandler opens a new one for the
    retry, so it always fails ("digest auth failed"; s17 toolauth-fee0032, FAIL kept)."""

    def __init__(self, port, user=None, pw=None):
        self.port = port
        self.url = f"http://127.0.0.1:{port}/json_rpc"
        self.user, self.pw = user, pw

    def _digest(self, challenge):
        f = dict(re.findall(r'(\w+)="?([^",]*)"?', challenge))
        nc, cnonce = "00000001", secrets.token_hex(8)  # epee resets its counter with every new challenge
        ha1 = hashlib.md5(f"{self.user}:{f['realm']}:{self.pw}".encode()).hexdigest()
        ha2 = hashlib.md5(b"POST:/json_rpc").hexdigest()
        resp = hashlib.md5(f"{ha1}:{f['nonce']}:{nc}:{cnonce}:auth:{ha2}".encode()).hexdigest()
        return (f'Digest username="{self.user}", realm="{f["realm"]}", nonce="{f["nonce"]}", uri="/json_rpc", algorithm=MD5, '
                f'response="{resp}", qop=auth, nc={nc}, cnonce="{cnonce}"')

    def __call__(self, method, params=None, timeout=900):
        body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method, "params": params or {}}).encode()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            headers = {"Content-Type": "application/json"}
            if self.user:
                # an empty probe first, so the request body (which can hold the wallet password) is only sent with the login
                conn.request("POST", "/json_rpc", body=b"{}", headers=headers)
                r = conn.getresponse()
                r.read()
                if r.status != 401:
                    raise RuntimeError(f"wallet-rpc answered HTTP {r.status} without its login; expected 401")
                ch = [h for h in r.headers.get_all("WWW-Authenticate") or [] if "algorithm=MD5," in h.replace(" ", "") + ","]
                if not ch:
                    raise RuntimeError("wallet-rpc sent no MD5 digest challenge")
                headers["Authorization"] = self._digest(ch[0])
            conn.request("POST", "/json_rpc", body=body, headers=headers)
            r = conn.getresponse()
            data = r.read()
            if r.status != 200:
                raise urllib.error.HTTPError(self.url, r.status, r.reason, r.headers, None)
            out = json.loads(data)
        finally:
            conn.close()
        if "error" in out:
            raise RuntimeError(f"{method}: {out['error'].get('message')}")
        return out["result"]


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


MAX_FEE_CAP = 5 * 10 ** 10  # 0.05 VEY: the tool never signs a larger fee, whatever --max-fee says
MIN_DEPOSIT_CONFIRMATIONS = 10


def private_workdir(path):
    """Create the work directory 0700, or refuse one that another user could write to (review of 8972622, AppSec M3)."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    st = os.stat(path)
    if st.st_uid != os.geteuid() or st.st_mode & 0o077:
        raise SystemExit(f"refusing: work directory {path} must be owned by this user with mode 0700 (is {oct(st.st_mode & 0o777)})")


def listener_uid(port):
    """uid of the process listening on 127.0.0.1:port, from /proc/net/tcp; None if nothing listens there."""
    want = "0100007F:%04X" % port
    with open("/proc/net/tcp") as f:
        for line in f.readlines()[1:]:
            c = line.split()
            if c[1] == want and c[3] == "0A":  # 0A = LISTEN
                return int(c[7])
    return None


class Wallet:
    """A private wallet-rpc on a copy of the party's escrow wallet."""

    def __init__(self, a):
        self.a = a
        self.proc = None
        private_workdir(a.workdir)
        self.name = os.path.basename(a.wallet)
        if not os.path.exists(os.path.join(a.workdir, self.name + ".keys")):  # first command: take the copy
            for suffix in ("", ".keys"):
                src = a.wallet + suffix
                if os.path.exists(src):
                    shutil.copy2(src, os.path.join(a.workdir, self.name + suffix))
            log(f"copied {self.name} into the work directory (original untouched)")
        self.port = free_port()
        # review of 8972622: no --disable-rpc-login. Any local process could otherwise use the opened escrow wallet.
        self.user, self.pw = "rt" + secrets.token_hex(6), secrets.token_urlsafe(24)
        conf = os.path.join(a.workdir, f"wallet-rpc-{self.port}.conf")
        fd = os.open(conf, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "w") as f:
                f.write(f"rpc-login={self.user}:{self.pw}\n")
            args = [a.rpc_bin, "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", str(self.port), "--config-file", conf,
                    "--wallet-dir", a.workdir, "--daemon-address", a.daemon, "--log-file", os.path.join(a.workdir, "wallet-rpc.log"),
                    "--non-interactive"]
            if a.testnet:
                args.append("--testnet")
            self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.rpc = Rpc(self.port, self.user, self.pw)
            for _ in range(120):
                if self.proc.poll() is not None:
                    raise SystemExit("wallet-rpc exited during startup (port taken?)")
                try:
                    self.rpc("get_version", timeout=5)
                    break
                except Exception:
                    time.sleep(1)
            else:
                raise SystemExit("wallet-rpc did not start")
        except BaseException:
            self.close()
            raise
        finally:
            if os.path.exists(conf):
                os.unlink(conf)  # wallet-rpc has read it; the login now lives only in this process and wallet-rpc
        try:
            self.check_server()
            self.rpc("open_wallet", {"filename": self.name, "password": password(a)})
            self.rpc("refresh", timeout=3600)
        except BaseException:
            self.close()
            raise

    def check_server(self):
        """Before the wallet password is sent (review of 8972622: urllib sends the body before any digest challenge): the
        wallet-rpc started here is still running, the listener on the port belongs to this user, and it refuses requests
        without the login."""
        if self.proc.poll() is not None:
            raise SystemExit("refusing: the wallet-rpc started by this tool is not running; something else answers on the port")
        uid = listener_uid(self.port)
        if uid != os.geteuid():
            raise SystemExit(f"refusing: the listener on 127.0.0.1:{self.port} belongs to uid {uid}, not this user")
        req = urllib.request.Request(self.rpc.url, data=b'{"jsonrpc":"2.0","id":"0","method":"get_version"}',
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=20)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                return
            raise SystemExit(f"refusing: unauthenticated request got HTTP {e.code}, expected 401")
        raise SystemExit("refusing: wallet-rpc answered without its login")

    def close(self):
        if self.proc is None:
            return
        try:
            self.rpc("store")
            self.rpc("close_wallet")
        except Exception:
            pass
        self.proc.terminate()
        try:
            self.proc.wait(timeout=30)
        except Exception:
            self.proc.kill()


def password(a):
    if a.password_file:
        return open(a.password_file).read().strip()
    return os.environ.get("CAIRNPORT_WALLET_PASSWORD", "password")


def cmd_export(a):
    w = Wallet(a)
    try:
        info = w.rpc("is_multisig")
        if not info.get("multisig") or not info.get("ready"):
            raise SystemExit("not a ready multisig wallet")
        log(f"escrow: {info['threshold']}-of-{info['total']} multisig")
        hexinfo = w.rpc("export_multisig_info")["info"]
        open(a.out, "w").write(hexinfo)
        bal = w.rpc("get_balance")
        log(json.dumps({"exported": a.out, "balance": bal["balance"], "unlocked_balance": bal["unlocked_balance"]}))
    finally:
        w.close()


def import_info(w, path):
    n = w.rpc("import_multisig_info", {"info": [open(path).read().strip()]})["n_outputs"]
    w.rpc("refresh", timeout=3600)
    log(f"imported the other signer's multisig info ({n} outputs)")


def cmd_create(a):
    w = Wallet(a)
    try:
        import_info(w, a.import_)
        bal = w.rpc("get_balance")
        if int(bal["unlocked_balance"]) == 0:
            raise SystemExit(f"nothing unlocked in the escrow (balance {bal['balance']}); is the late deposit unlocked?")
        r = w.rpc("sweep_all", {"address": a.to, "do_not_relay": True, "get_tx_hex": True})
        txset = r.get("multisig_txset")
        if not txset:
            raise SystemExit("no multisig tx set returned")
        open(a.out, "w").write(txset)
        log(json.dumps({"txset": a.out, "to": a.to, "amounts": r.get("amount_list"), "fees": r.get("fee_list"),
                        "escrow_unlocked_balance": bal["unlocked_balance"]}))
    finally:
        w.close()


def daemon_tx(daemon, h):
    req = urllib.request.Request(daemon.rstrip("/") + "/get_transactions", data=json.dumps({"txs_hashes": [h]}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=60) as r:
        out = json.loads(r.read())
    txs = out.get("txs") or []
    return txs[0] if txs else None


def check_limits(a):
    if a.max_fee <= 0 or a.max_fee > MAX_FEE_CAP:
        raise SystemExit(f"refusing: --max-fee must be above 0 and at most {MAX_FEE_CAP}")
    if a.min_amount <= 0:
        raise SystemExit("refusing: --min-amount must be above 0")


def check_policy(desc, a, escrow_unlocked, deposit_in):
    """Signing policy (review of 8972622). Returns (amount, fee) or raises SystemExit before anything is signed. Every field
    read must be present (no defaults: a description without them is refused)."""
    if len(desc) != 1:
        raise SystemExit(f"refusing to sign: the set holds {len(desc)} transactions, expected exactly 1")
    t = desc[0]
    for k in ("recipients", "fee", "unlock_time", "change_amount"):
        if k not in t:
            raise SystemExit(f"refusing to sign: the description has no {k}")
    dests = [(d.get("address"), int(d.get("amount", 0))) for d in t["recipients"]]
    if not dests or any(addr != a.expect_to for addr, _ in dests):
        raise SystemExit(f"refusing to sign: destinations {dests} are not all {a.expect_to}")
    if any(x <= 0 for _, x in dests):
        raise SystemExit("refusing to sign: a destination amount is not positive")
    amount, fee = sum(x for _, x in dests), int(t["fee"])
    if int(t["unlock_time"]) != 0:
        raise SystemExit(f"refusing to sign: unlock_time {t['unlock_time']} is not 0")
    if int(t["change_amount"]) != 0:
        raise SystemExit(f"refusing to sign: change {t['change_amount']} would stay in the escrow")
    if fee > a.max_fee:
        raise SystemExit(f"refusing to sign: fee {fee} is above --max-fee {a.max_fee}")
    if amount < a.min_amount:
        raise SystemExit(f"refusing to sign: amount received {amount} is below --min-amount {a.min_amount}")
    if deposit_in != escrow_unlocked:
        raise SystemExit(f"refusing to sign: the escrow's unlocked balance {escrow_unlocked} is not the late deposit's {deposit_in} "
                         "(other funds in the escrow need per-output selection)")
    if amount + fee != escrow_unlocked:
        raise SystemExit(f"refusing to sign: amount {amount} + fee {fee} is not the escrow's unlocked balance {escrow_unlocked}")
    return amount, fee


def daemon_height(daemon):
    req = urllib.request.Request(daemon.rstrip("/") + "/get_height", data=b"{}", headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=60) as r:
        return int(json.loads(r.read())["height"])


def cmd_sign_submit(a):
    dep = daemon_tx(a.daemon, a.expect_deposit)
    if not dep or dep.get("in_pool") or not dep.get("block_height"):
        raise SystemExit(f"late deposit {a.expect_deposit} is not on chain; nothing to recover")
    check_limits(a)
    conf = daemon_height(a.daemon) - int(dep["block_height"])
    if conf < MIN_DEPOSIT_CONFIRMATIONS:
        raise SystemExit(f"late deposit has {conf} confirmations; wait for {MIN_DEPOSIT_CONFIRMATIONS}")
    log(f"late deposit {a.expect_deposit} is on chain at height {dep['block_height']} ({conf} confirmations)")
    w = Wallet(a)
    try:
        import_info(w, a.import_)
        bal = w.rpc("get_balance")
        try:  # the late deposit must pay this escrow
            tin = w.rpc("get_transfer_by_txid", {"txid": a.expect_deposit})
            ts = tin.get("transfers") or [tin.get("transfer")]
            deposit_in = sum(int(x["amount"]) for x in ts if x and x.get("type") == "in")
        except Exception as e:
            raise SystemExit(f"refusing to sign: late deposit {a.expect_deposit} is not an incoming transfer of this escrow ({e})")
        if deposit_in <= 0:
            raise SystemExit(f"refusing to sign: late deposit {a.expect_deposit} pays nothing to this escrow")
        if a.min_amount < deposit_in - a.max_fee:
            raise SystemExit(f"refusing: --min-amount {a.min_amount} is below the late deposit {deposit_in} minus --max-fee {a.max_fee}")
        txset = open(a.txset).read().strip()
        desc = w.rpc("describe_transfer", {"multisig_txset": txset})["desc"]
        amount, fee = check_policy(desc, a, int(bal["unlocked_balance"]), deposit_in)
        log(json.dumps({"checked": "one tx; every destination is the trader's address; fee within --max-fee; amount at least "
                        "--min-amount; whole unlocked balance; no change; no unlock time", "amount": amount, "fee": fee}))
        signed = w.rpc("sign_multisig", {"tx_data_hex": txset})
        hashes = w.rpc("submit_multisig", {"tx_data_hex": signed["tx_data_hex"]})["tx_hash_list"]
        log(json.dumps({"submitted": hashes, "amount": amount, "fee": fee, "to": a.expect_to}))
    finally:
        w.close()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("export", "create", "sign-submit"):
        s = sub.add_parser(name)
        s.add_argument("--wallet", required=True, help="path of the party's escrow wallet file (without .keys)")
        s.add_argument("--workdir", required=True, help="this party's private work directory (keeps the wallet copy)")
        s.add_argument("--password-file")
        s.add_argument("--daemon", default="http://172.31.250.10:48081")
        s.add_argument("--rpc-bin")
        s.add_argument("--testnet", action="store_true", default=True)
        if name == "export":
            s.add_argument("--out", required=True)
        if name == "create":
            s.add_argument("--import", dest="import_", required=True)
            s.add_argument("--to", required=True)
            s.add_argument("--out", required=True)
        if name == "sign-submit":
            s.add_argument("--import", dest="import_", required=True)
            s.add_argument("--txset", required=True)
            s.add_argument("--expect-to", required=True)
            s.add_argument("--expect-deposit", required=True)
            s.add_argument("--max-fee", type=int, required=True, help="largest network fee to sign, atomic units")
            s.add_argument("--min-amount", type=int, required=True, help="smallest amount the trader must receive, atomic units")
    a = p.parse_args()
    if not a.rpc_bin:
        # Haveno's node directory holds the wallet-rpc it uses: <node>/vey_testnet/wallet/<file> -> <node>/monero-wallet-rpc
        a.rpc_bin = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(a.wallet)))), "monero-wallet-rpc")
    {"export": cmd_export, "create": cmd_create, "sign-submit": cmd_sign_submit}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
