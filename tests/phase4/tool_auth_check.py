#!/usr/bin/env python3
"""Runs inside the Haveno container (review of 8972622, finding 4): the recovery tool's private wallet-rpc refuses requests
without its login, the login is not on the command line, and the config file holding it is gone once wallet-rpc started.
Works on a copy of an existing escrow wallet in a temporary work directory. Prints one JSON line; never prints the login.

usage: tool_auth_check.py TOOL_PATH ESCROW_WALLET_PATH
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import types
import urllib.error
import urllib.request

tool, wallet = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("recover_trapped", tool)
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)
rt.log = lambda msg: None

wd = tempfile.mkdtemp(prefix="rt-auth-")
a = types.SimpleNamespace(wallet=wallet, workdir=wd, password_file=None, daemon="http://172.31.250.10:48081", testnet=True,
                          rpc_bin=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(wallet)))), "monero-wallet-rpc"))
res = {}
w = rt.Wallet(a)
try:
    body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": "get_balance"}).encode()
    req = urllib.request.Request(w.rpc.url, data=body, headers={"Content-Type": "application/json"})
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=20)
        res["unauthenticated"] = "ACCEPTED"
    except urllib.error.HTTPError as e:
        res["unauthenticated"] = e.code
    wrong = rt.Rpc(w.port, w.user, "wrong-password")
    try:
        wrong("get_balance", timeout=20)
        res["wrong_password"] = "ACCEPTED"
    except urllib.error.HTTPError as e:
        res["wrong_password"] = e.code
    res["with_login_get_version"] = bool(w.rpc("get_version", timeout=20).get("version"))
    cmd = open(f"/proc/{w.proc.pid}/cmdline", "rb").read().split(b"\0")
    res["cmdline_has_disable_rpc_login"] = b"--disable-rpc-login" in cmd
    res["cmdline_has_password"] = any(w.pw.encode() in c for c in cmd)
    res["config_files_left"] = [f for f in os.listdir(wd) if f.endswith(".conf")]
    res["bind"] = "127.0.0.1"
finally:
    w.close()
    shutil.rmtree(wd, ignore_errors=True)
res["ok"] = (res.get("unauthenticated") == 401 and res.get("wrong_password") == 401 and res.get("with_login_get_version") is True
             and not res["cmdline_has_disable_rpc_login"] and not res["cmdline_has_password"] and res["config_files_left"] == [])
print(json.dumps(res))
