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
                     --expect-to TRADER_ADDRESS --expect-deposit DEPOSIT_TX_HASH
                     (checks the late deposit is on chain and that every destination is TRADER_ADDRESS, then signs and
                     submits; prints the recovery tx hash)

Options shared by all commands: --password-file (wallet password; default: the env var CAIRNPORT_WALLET_PASSWORD, else
Haveno's default "password"), --daemon (default http://172.31.250.10:48081), --rpc-bin (default: monero-wallet-rpc next
to the wallet directory's node), --testnet (default on).
"""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request


def log(msg):
    print(msg, flush=True)


class Rpc:
    def __init__(self, port):
        self.url = f"http://127.0.0.1:{port}/json_rpc"

    def __call__(self, method, params=None, timeout=900):
        body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method, "params": params or {}}).encode()
        req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=timeout) as r:
            out = json.loads(r.read())
        if "error" in out:
            raise RuntimeError(f"{method}: {out['error'].get('message')}")
        return out["result"]


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Wallet:
    """A private wallet-rpc on a copy of the party's escrow wallet."""

    def __init__(self, a):
        self.a = a
        os.makedirs(a.workdir, mode=0o700, exist_ok=True)
        self.name = os.path.basename(a.wallet)
        if not os.path.exists(os.path.join(a.workdir, self.name + ".keys")):  # first command: take the copy
            for suffix in ("", ".keys"):
                src = a.wallet + suffix
                if os.path.exists(src):
                    shutil.copy2(src, os.path.join(a.workdir, self.name + suffix))
            log(f"copied {self.name} into the work directory (original untouched)")
        self.port = free_port()
        args = [a.rpc_bin, "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", str(self.port), "--disable-rpc-login",
                "--wallet-dir", a.workdir, "--daemon-address", a.daemon, "--log-file", os.path.join(a.workdir, "wallet-rpc.log"),
                "--non-interactive"]
        if a.testnet:
            args.append("--testnet")
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.rpc = Rpc(self.port)
        for _ in range(120):
            try:
                self.rpc("get_version", timeout=5)
                break
            except Exception:
                time.sleep(1)
        else:
            self.close()
            raise SystemExit("wallet-rpc did not start")
        self.rpc("open_wallet", {"filename": self.name, "password": password(a)})
        self.rpc("refresh", timeout=3600)

    def close(self):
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


def cmd_sign_submit(a):
    dep = daemon_tx(a.daemon, a.expect_deposit)
    if not dep or dep.get("in_pool") or not dep.get("block_height"):
        raise SystemExit(f"late deposit {a.expect_deposit} is not on chain; nothing to recover")
    log(f"late deposit {a.expect_deposit} is on chain at height {dep['block_height']}")
    w = Wallet(a)
    try:
        import_info(w, a.import_)
        txset = open(a.txset).read().strip()
        desc = w.rpc("describe_transfer", {"multisig_txset": txset})["desc"]
        dests = [(d["address"], int(d["amount"])) for t in desc for d in t["recipients"]]
        if not dests or any(addr != a.expect_to for addr, _ in dests):
            raise SystemExit(f"refusing to sign: destinations {dests} are not all {a.expect_to}")
        fee = sum(int(t["fee"]) for t in desc)
        log(json.dumps({"checked": "every destination is the trader's address", "amount": sum(x for _, x in dests), "fee": fee}))
        signed = w.rpc("sign_multisig", {"tx_data_hex": txset})
        hashes = w.rpc("submit_multisig", {"tx_data_hex": signed["tx_data_hex"]})["tx_hash_list"]
        log(json.dumps({"submitted": hashes, "amount": sum(x for _, x in dests), "fee": fee, "to": a.expect_to}))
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
    a = p.parse_args()
    if not a.rpc_bin:
        # Haveno's node directory holds the wallet-rpc it uses: <node>/vey_testnet/wallet/<file> -> <node>/monero-wallet-rpc
        a.rpc_bin = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(a.wallet)))), "monero-wallet-rpc")
    {"export": cmd_export, "create": cmd_create, "sign-submit": cmd_sign_submit}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
