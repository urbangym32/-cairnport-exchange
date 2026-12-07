#!/usr/bin/env python3
"""Runs inside the Haveno container (review of f6b3f44): before anything is sent to the recovery tool's wallet-rpc port, the
tool must know the only listener there is the wallet-rpc it started. Each case puts an unrelated listener (another process,
recording every byte it receives) where the tool would talk to it, and expects the tool to refuse with nothing sent.

usage: tool_identity_check.py TOOL_PATH ESCROW_WALLET_PATH [root]
Prints one JSON line per case and a summary line {"ok": ...}. Never prints the login or the wallet password.
"""
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import types

tool, wallet = sys.argv[1], sys.argv[2]
as_root = len(sys.argv) > 3 and sys.argv[3] == "root"
spec = importlib.util.spec_from_file_location("recover_trapped", tool)
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)
rt.log = lambda msg: None
RPC_BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(wallet)))), "monero-wallet-rpc")
IMPOSTOR = r'''
import socket, sys, threading
fam = {"4": socket.AF_INET, "6": socket.AF_INET6}[sys.argv[1]]
s = socket.socket(fam, socket.SOCK_STREAM)
if sys.argv[4] == "reuseport":
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
if fam == socket.AF_INET6:
    s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
s.bind((sys.argv[2], int(sys.argv[3])))
s.listen(16)
print("listening", flush=True)
out = open(sys.argv[5], "ab", buffering=0)
while True:
    c, _ = s.accept()
    def h(c=c):
        c.settimeout(5)
        try:
            while True:
                d = c.recv(65536)
                if not d: break
                out.write(d)
                c.sendall(b"HTTP/1.1 401 Unauthorized\r\nWWW-Authenticate: Digest qop=\"auth\",algorithm=MD5,realm=\"monero-rpc\",nonce=\"x\",stale=false\r\nContent-Length: 0\r\n\r\n")
        except Exception:
            pass
    threading.Thread(target=h, daemon=True).start()
'''
results = []


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def impostor(fam, host, port, mode="plain"):
    rec = tempfile.mktemp(prefix="impostor-")
    open(rec, "wb").close()
    p = subprocess.Popen([sys.executable, "-I", "-c", IMPOSTOR, fam, host, str(port), mode, rec], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    line = p.stdout.readline().decode().strip()
    if line != "listening":
        p.kill()
        raise RuntimeError(f"impostor did not bind {host}:{port} ({mode})")
    return p, rec


def args(wd):
    return types.SimpleNamespace(wallet=wallet, workdir=wd, password_file=None, daemon="http://172.31.250.10:48081", testnet=True, rpc_bin=RPC_BIN)


def received(rec):
    d = open(rec, "rb").read()
    return {"bytes_received": len(d), "requests": d.count(b"POST "), "password_sent": rt.password(args("/")).encode() in d if d else False}


def case(name, fn):
    try:
        res = fn()
    except Exception as e:  # a harness error is a failure, not a pass
        res = {"ok": False, "harness_error": repr(e)[:300]}
    res["case"] = name
    results.append(res)
    print(json.dumps(res), flush=True)


def tool_refuses(fam, host, mode, extra=None):
    """An unrelated listener holds the port BEFORE the tool starts its wallet-rpc there."""
    port = free_port()
    imps = [impostor(fam, host, port, mode)]
    if extra:
        imps.append(impostor(extra[0], extra[1], port, extra[2]))
    wd = tempfile.mkdtemp(prefix="rt-id-")
    rt.free_port = lambda: port
    try:
        try:
            w = rt.Wallet(args(wd))
            w.close()
            out = "STARTED (not refused)"
        except SystemExit as e:
            out = str(e)
        recv = [received(r) for _, r in imps]
    finally:
        for p, r in imps:
            p.kill()
            os.unlink(r)
        shutil.rmtree(wd, ignore_errors=True)
    nothing = all(x["bytes_received"] == 0 for x in recv)
    return {"ok": out.startswith(("wallet-rpc exited", "refusing")) and nothing, "tool": out, "impostor": recv}


def died_then_taken():
    """The tool's wallet-rpc starts and listens; before the identity check it dies and an unrelated process takes the port."""
    wd = tempfile.mkdtemp(prefix="rt-id-")
    state = {}
    orig = rt.Wallet.check_server

    def swap(self):
        if "imp" not in state:
            self.proc.kill()
            self.proc.wait()
            time.sleep(1)
            state["imp"] = impostor("4", "127.0.0.1", self.port)
        return orig(self)
    rt.Wallet.check_server = swap
    rt.free_port = free_port
    try:
        try:
            w = rt.Wallet(args(wd))
            w.close()
            out = "STARTED (not refused)"
        except SystemExit as e:
            out = str(e)
        recv = received(state["imp"][1]) if "imp" in state else None
    finally:
        rt.Wallet.check_server = orig
        if "imp" in state:
            state["imp"][0].kill()
            os.unlink(state["imp"][1])
        shutil.rmtree(wd, ignore_errors=True)
    return {"ok": "not running" in out and recv is not None and recv["bytes_received"] == 0, "tool": out, "impostor": recv}


class Alive:
    def __init__(self, pid):
        self.pid = pid

    def poll(self):
        return None


def two_listeners():
    """check_listener itself: two sockets can accept connections to the port (both SO_REUSEPORT, as wallet-rpc never is)."""
    port = free_port()
    a, ra = impostor("4", "127.0.0.1", port, "reuseport")
    b, rb = impostor("4", "127.0.0.1", port, "reuseport")
    log = tempfile.mktemp()
    open(log, "w").write("Starting wallet RPC server\n")
    try:
        try:
            out = rt.check_listener(port, Alive(a.pid), log)
        except SystemExit as e:
            out = str(e)
    finally:
        a.kill(); b.kill(); os.unlink(ra); os.unlink(rb); os.unlink(log)
    return {"ok": "2 listening sockets" in out, "check_listener": out}


def no_started_line():
    """check_listener: the child is alive but has not logged that its RPC server is listening (still starting)."""
    port = free_port()
    a, ra = impostor("4", "127.0.0.1", port)
    log = tempfile.mktemp()
    open(log, "w").write("Loading wallet...\n")
    try:
        try:
            out = rt.check_listener(port, Alive(os.getpid()), log)
        except SystemExit as e:
            out = str(e)
    finally:
        a.kill(); os.unlink(ra); os.unlink(log)
    return {"ok": "has not reported" in out, "check_listener": out}


def other_uid_listener():
    """check_listener: the single listener belongs to another user (nobody)."""
    port = free_port()
    rec = tempfile.mktemp(prefix="impostor-")
    p = subprocess.Popen(["setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", sys.executable, "-I", "-c", IMPOSTOR, "4", "127.0.0.1", str(port), "plain", "/dev/null"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if p.stdout.readline().decode().strip() != "listening":
        p.kill()
        return {"ok": False, "harness_error": "could not start a listener as nobody"}
    log = tempfile.mktemp()
    open(log, "w").write("Starting wallet RPC server\n")
    try:
        try:
            out = rt.check_listener(port, Alive(os.getpid()), log)
        except SystemExit as e:
            out = str(e)
    finally:
        p.kill(); os.unlink(log)
    return {"ok": "belongs to uid 65534" in out, "check_listener": out}


def inode_not_childs():
    """Root (fd tables readable): the single listener is this uid's but not a socket of the pid given as the child."""
    port = free_port()
    a, ra = impostor("4", "127.0.0.1", port)
    other = subprocess.Popen(["sleep", "60"])
    log = tempfile.mktemp()
    open(log, "w").write("Starting wallet RPC server\n")
    try:
        try:
            out = rt.check_listener(port, Alive(other.pid), log)
        except SystemExit as e:
            out = str(e)
        try:
            good = rt.check_listener(port, Alive(a.pid), log)
        except SystemExit as e:
            good = "refused: " + str(e)
    finally:
        a.kill(); other.kill(); os.unlink(ra); os.unlink(log)
    return {"ok": "is not a socket of wallet-rpc pid" in out and good.startswith("listener inode is a socket"), "wrong_pid": out, "right_pid": good}


def normal_start():
    """Control: no impostor; the tool starts, identifies its wallet-rpc and opens the wallet copy."""
    wd = tempfile.mkdtemp(prefix="rt-id-")
    rt.free_port = free_port
    try:
        w = rt.Wallet(args(wd))
        ident = w.identity
        ver = bool(w.call("get_version").get("version"))
        w.close()
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    want = "listener inode is a socket" if as_root else "fd table not readable"
    return {"ok": ver and want in ident, "identity": ident}


def v6_case():
    try:
        t = socket.socket(socket.AF_INET6)
        t.bind(("::", 0))
        t.close()
    except OSError as e:
        return {"ok": True, "skipped": f"no IPv6 in this container ({e.strerror}); a dual-stack listener cannot exist here"}
    return tool_refuses("6", "::", "plain")


if as_root:
    case("root: listener inode must be a socket of the spawned process", inode_not_childs)
    case("root: check_listener: listener of another uid (nobody)", other_uid_listener)
    case("root: control start, identity shown by the child's fd table", normal_start)
else:
    case("impostor on 127.0.0.1:port before start", lambda: tool_refuses("4", "127.0.0.1", "plain"))
    case("impostor on 127.0.0.1:port with SO_REUSEPORT", lambda: tool_refuses("4", "127.0.0.1", "reuseport"))
    case("impostor on 0.0.0.0:port", lambda: tool_refuses("4", "0.0.0.0", "plain"))
    case("impostor on [::]:port (dual stack)", v6_case)
    case("wallet-rpc dies after start, impostor takes the port", died_then_taken)
    case("check_listener: two listeners", two_listeners)
    case("check_listener: child has not reported listening", no_started_line)
    case("control start as a normal user (non-dumpable wallet-rpc)", normal_start)
print(json.dumps({"ok": all(r["ok"] for r in results), "cases": len(results), "passed": sum(1 for r in results if r["ok"])}))
