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
                     --binding STATUS_JSON
                     (second sweep P-6: STATUS_JSON is the arbitrator's OWN node's Trades.GetCairnportStatus answer for the
                     trade. Its recovery_destinations maps each trader's deposit hash to that trader's payout address in
                     the signed contract; the tool signs only when --expect-deposit and --expect-to are such a pair, so a
                     payout can never go to whoever asks, e.g. the other trader of the escrow)
                     (signs only if: the late deposit is on chain; the set holds exactly one transaction; every destination
                     is TRADER_ADDRESS; the fee is at most --max-fee; the amount received is at least --min-amount; amount
                     plus fee is the whole unlocked escrow balance, so no change and nothing else is moved; no unlock time.
                     Then signs and submits; prints the recovery tx hash)
                     FCMP++ escrows (after the VEY FCMP++ fork) need three messages, so step 3 is split:
  3a. arbitrator:    cosign      (same options and checks as sign-submit) --out recovery.cosigned
                     (signs once, does NOT submit; the arbitrator's signature covers the transaction's outputs and fee)
  3b. trader:        the trader's create (step 2) must be run with --cosigned recovery.cosigned --max-fee ATOMIC and
                     keeps running: the wallet uses the signing nonce only inside the process that made it (a nonce read
                     back from wallet storage is refused), so the same process waits for the arbitrator's file, checks
                     the set still pays only TRADER_ADDRESS with no change and a fee within --max-fee, adds the second
                     signature and submits. If it is stopped, run create again and the arbitrator cosigns the new set.
                     VEY is an FCMP++ coin: once rule set 17 (FCMP++) is active on the daemon's chain, create, sign-submit
                     and cosign refuse an older (CLSAG, ring member) set, and also when the daemon cannot say which rule
                     set is active (gap G-TRAP).

The private wallet-rpc requires a login: a random user and password are made for each run, handed to wallet-rpc in a
0600 config file that is deleted once it has started, and used with HTTP digest authentication.

Options shared by all commands: --password-file (wallet password; a file readable by its owner only, else the env var
CAIRNPORT_WALLET_PASSWORD; there is no default password), --daemon (default http://172.31.250.10:48081), --rpc-bin (default: monero-wallet-rpc next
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
import stat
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


MAX_FEE_CAP = 2 * 10 ** 11  # 0.2 VEY backstop: the tool never signs a larger fee, whatever --max-fee says
MAX_OVER_EXPECTED_PCT = 15  # one fee rule (Dave 2026-12-07): FCMP++ fee at most 15% above the expected fee

# fcmp_pp::membership_proof_len(n, 7) for n = 1..16 (same table as Haveno's CairnportPayoutFee)
MEMBERSHIP_PROOF_LEN = [6208, 7104, 7232, 8768, 9344, 9664, 10944, 11968, 12288, 13312, 13504, 14400, 15424, 16448, 17472, 18240]


def fcmp_tx_weight(n_inputs, n_outputs):
    """Consensus weight of an FCMP++ transaction (get_fcmp_pp_transaction_weight_v1) with the Carrot default extra."""
    if not 1 <= n_inputs <= len(MEMBERSHIP_PROOF_LEN) or not 2 <= n_outputs <= 16:
        raise SystemExit(f"refusing to sign: unsupported FCMP++ shape {n_inputs} inputs, {n_outputs} outputs")
    extra = 1 + 32 + 11 if n_outputs == 2 else 2 + 32 * n_outputs + 11
    prefix = 1 + 1 + 1 + n_inputs * 35 + 1 + n_outputs * 53 + (2 if extra >= 128 else 1) + extra
    unprunable = prefix + 1 + 10 + n_outputs * 40
    nrl = 0
    while (1 << nrl) < n_outputs:
        nrl += 1
    bp = 32 * (6 + 2 * (nrl + 6)) + 2 + 1
    return unprunable + bp + n_inputs * (128 + 384) + 6 + MEMBERSHIP_PROOF_LEN[n_inputs - 1]


def check_expected_fee(t, rate):
    """FCMP++ only: fee at most 15% above rate x the consensus weight of the proposal's shape. Returns the expected fee."""
    n_in = len(t.get("sources") or [])
    n_out = max(2, len(t["recipients"]) + 1)
    expected = rate * fcmp_tx_weight(n_in, n_out)
    fee = int(t["fee"])
    if fee * 100 > expected * (100 + MAX_OVER_EXPECTED_PCT):
        raise SystemExit(f"refusing to sign: fee {fee} is more than {MAX_OVER_EXPECTED_PCT}% above the expected fee {expected} "
                         f"({n_in} inputs, {n_out} outputs)")
    return expected


def daemon_fee_rate(daemon):
    """The daemon's lowest-tier fee per weight unit."""
    req = urllib.request.Request(daemon.rstrip("/") + "/json_rpc", data=json.dumps({"jsonrpc": "2.0", "id": 0, "method": "get_fee_estimate", "params": {"grace_blocks": 1000}}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=60) as r:
        out = json.loads(r.read())
    fees = (out.get("result") or {}).get("fees") or []
    if not fees or int(fees[0]) <= 0:
        raise SystemExit("refusing to sign: the daemon gave no fee estimate")
    return int(fees[0])
RING_SIZE = 16  # VEY: HF_VERSION_MIN_MIXIN_15 (mixin 15)
FCMP_RING_SIZE = 0  # FCMP++ (rule set 18): no ring members; describe_transfer reports 0
FCMP_SET_MAGIC = b"Veylorah FCMP++ multisig tx set"


def is_fcmp_set(txset_hex):
    try:
        return bytes.fromhex(txset_hex[:2 * len(FCMP_SET_MAGIC)]) == FCMP_SET_MAGIC
    except ValueError:
        return False


HF_VERSION_FCMP_PLUS_PLUS = 17  # Veylorah cryptonote_config.h: FCMP++ and Carrot from rule set 17 (only FCMP++ from 18)


def daemon_hf_version(daemon):
    """The daemon's current hard-fork (rule set) version, from hard_fork_info."""
    req = urllib.request.Request(daemon.rstrip("/") + "/json_rpc", data=json.dumps({"jsonrpc": "2.0", "id": 0, "method": "hard_fork_info"}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=60) as r:
        out = json.loads(r.read())
    return int((out.get("result") or {})["version"])


def refuse_ring_set_after_fcmp(daemon):
    """Gap G-TRAP: VEY is an FCMP++ coin. Once rule set 17 is active, a recovery set must be an FCMP++ set; an older
    (CLSAG, ring member) set is refused before anything is signed or written. If the daemon cannot say which rule set is
    active, an older set is refused too (fail closed)."""
    try:
        version = daemon_hf_version(daemon)
    except Exception as e:
        raise SystemExit(f"refusing: an older-format (ring) set, and the daemon did not say which rule set is active ({e})")
    if version >= HF_VERSION_FCMP_PLUS_PLUS:
        raise SystemExit(f"refusing: an older-format (ring) set, but FCMP++ is active on this chain (rule set {version}); "
                         "a recovery after the FCMP++ fork must be an FCMP++ set")
    return version
MIN_DEPOSIT_CONFIRMATIONS = 10


def private_workdir(path):
    """Create the work directory 0700, or refuse one that another user could write to (review of 8972622, AppSec M3).
    Security pass 2026-12-07 (SEC-A3 L5): a symbolic link is refused, so the checked directory is the one used."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    st = os.lstat(path)
    if not stat.S_ISDIR(st.st_mode):
        raise SystemExit(f"refusing: work directory {path} is a symbolic link or not a directory")
    if st.st_uid != os.geteuid() or st.st_mode & 0o077:
        raise SystemExit(f"refusing: work directory {path} must be owned by this user with mode 0700 (is {oct(st.st_mode & 0o777)})")


def write_private(path, data):
    """Write an output file readable by this user only, never through a symbolic link (SEC-A3 L5)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


# wallet-rpc builds this tool may run (SEC-A3 M2): sha256 of the pinned binaries. --rpc-bin-sha256 adds another.
PINNED_RPC_SHA256 = {
    "6e1b7e10da168b77a4d6a90b104f491cd6176c3fb03d34a5d05307ec9152466a": "FCMP++ build (Veylorah 56207ef + veylorah-fcmp 0001-0018, bins 39dc4e43)",
    "d021e197802eafa5d84f9dcc5ea81c27e13d52ada541954a16ae7874a0cda70a": "FCMP++ build (Veylorah 56207ef + veylorah-fcmp 0001-0018, CI bins 8bbefac3)",
    "6a5c5eeeb2cb09db81d1d36f660068dc82dd19c9ef98b7af2728bdf22727563a": "pre-FCMP++ build (build/wallet-bins-SHA256SUMS)",
}


def private_rpc_bin(src, workdir, extra_sha256=None):
    """Copy the wallet-rpc binary into the private work directory and run the copy, only if its hash is pinned (SEC-A3
    M2): the default binary sits in the Haveno node's directory, which the Haveno user can change."""
    with open(src, "rb") as f:
        data = f.read()
    digest = hashlib.sha256(data).hexdigest()
    allowed = set(PINNED_RPC_SHA256) | ({extra_sha256.lower()} if extra_sha256 else set())
    if digest not in allowed:
        raise SystemExit(f"refusing: {src} has sha256 {digest}, which is not a pinned wallet-rpc build "
                         "(give the right binary with --rpc-bin, or its hash with --rpc-bin-sha256 after checking it)")
    dst = os.path.join(workdir, "monero-wallet-rpc-" + digest[:16])
    tmp = dst + ".part"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o700)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, dst)
    with open(dst, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != digest:
            raise SystemExit("refusing: the private copy of wallet-rpc changed while it was written")
    log(f"wallet-rpc {digest[:16]}… ({PINNED_RPC_SHA256.get(digest, 'hash given with --rpc-bin-sha256')}) copied into the work directory")
    return dst


# local addresses of a listening socket that accepts connections to 127.0.0.1 (IPv4 and dual-stack IPv6 forms)
_V4_ACCEPTS_LOOPBACK = ("0100007F", "00000000")
_V6_ACCEPTS_LOOPBACK = ("00000000000000000000000000000000", "0000000000000000FFFF00000100007F", "0000000000000000FFFF000000000000")


def listeners(port):
    """Every LISTEN socket that could accept a connection to 127.0.0.1:port: [(uid, inode)], from /proc/net/tcp{,6}."""
    out = []
    for path, local in (("/proc/net/tcp", _V4_ACCEPTS_LOOPBACK), ("/proc/net/tcp6", _V6_ACCEPTS_LOOPBACK)):
        try:
            lines = open(path).read().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            c = line.split()
            addr, p = c[1].split(":")
            if int(p, 16) == port and addr in local and c[3] == "0A":  # 0A = LISTEN
                out.append((int(c[7]), int(c[9])))
    return out


def socket_inodes(pid):
    """Socket inodes held by pid, or None if its fd table cannot be read (a non-dumpable wallet-rpc, run as a normal user)."""
    try:
        names = os.listdir(f"/proc/{pid}/fd")
    except OSError:
        return None
    inodes = set()
    for n in names:
        try:
            t = os.readlink(f"/proc/{pid}/fd/{n}")
        except OSError:
            continue
        m = re.match(r"socket:\[(\d+)\]$", t)
        if m:
            inodes.add(int(m.group(1)))
    return inodes


def check_listener(port, proc, logfile):
    """Review of f6b3f44: is the only listener on 127.0.0.1:port the wallet-rpc this tool started? Returns how that was shown;
    raises SystemExit otherwise. Nothing is sent to the port before this passes.

    1. our wallet-rpc process is still running;
    2. its own log (in the 0700 work directory) says its RPC server started, which it only does after bind() and listen()
       on 127.0.0.1:port succeeded (a failed bind makes wallet-rpc exit: epee abstract_tcp_server2.inl, require IPv4);
    3. exactly one socket can accept connections to 127.0.0.1:port (IPv4 127.0.0.1 or 0.0.0.0, or IPv6 :: / v4-mapped),
       and it belongs to this uid. wallet-rpc sets SO_REUSEADDR but not SO_REUSEPORT, so the kernel lets no second
       socket listen on that address while ours does: the single listener is therefore our child's;
    4. where the child's fd table is readable (run as root, or a dumpable build), the listener's inode must be one of
       the child's own sockets. wallet-rpc marks itself non-dumpable (haveno-monero 0003), so as a normal user this
       direct check is not possible and 1-3 decide.
    A process of the SAME user is not excluded by any of this, and does not need to be: it can already read the wallet
    copy and the password file in this user's work directory."""
    if proc.poll() is not None:
        raise SystemExit("refusing: the wallet-rpc started by this tool is not running; something else may answer on the port")
    try:
        started = "Starting wallet RPC server" in open(logfile, errors="replace").read()
    except OSError:
        started = False
    if not started:
        raise SystemExit("refusing: the wallet-rpc started by this tool has not reported that its RPC server is listening")
    ls = listeners(port)
    if len(ls) != 1:
        raise SystemExit(f"refusing: {len(ls)} listening sockets can accept connections to 127.0.0.1:{port}, expected exactly 1")
    uid, inode = ls[0]
    if uid != os.geteuid():
        raise SystemExit(f"refusing: the listener on 127.0.0.1:{port} belongs to uid {uid}, not this user")
    own = socket_inodes(proc.pid)
    if own is not None:
        if inode not in own:
            raise SystemExit(f"refusing: the listener on 127.0.0.1:{port} (inode {inode}) is not a socket of wallet-rpc pid {proc.pid}")
        return "listener inode is a socket of the spawned wallet-rpc"
    return "spawned wallet-rpc running and listening; the only listener, owned by this uid (fd table not readable: non-dumpable)"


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
            self.logfile = os.path.join(a.workdir, f"wallet-rpc-{self.port}.log")
            if os.path.exists(self.logfile):
                os.unlink(self.logfile)  # a stale "started" line must not count
            args = [private_rpc_bin(a.rpc_bin, a.workdir, a.rpc_bin_sha256), "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", str(self.port), "--config-file", conf,
                    "--wallet-dir", a.workdir, "--daemon-address", a.daemon, "--log-file", self.logfile,
                    "--non-interactive"]
            if a.testnet:
                args.append("--testnet")
            self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.rpc = Rpc(self.port, self.user, self.pw)
            # review of f6b3f44: wait for the child to report it is listening, without sending anything to the port
            for _ in range(120):
                if self.proc.poll() is not None:
                    raise SystemExit("wallet-rpc exited during startup (port taken?)")
                try:
                    if "Starting wallet RPC server" in open(self.logfile, errors="replace").read() and listeners(self.port):
                        break
                except OSError:
                    pass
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
            self.rpc("get_version", timeout=20)  # authenticated, only after the identity and 401 checks
            self.check_server()  # again right before the wallet password is sent
            self.call("open_wallet", {"filename": self.name, "password": password(a)})
            self.call("refresh", timeout=3600)
        except BaseException:
            self.close()
            raise

    def check_server(self):
        """Before anything is sent (review of 8972622 and f6b3f44): the only listener on the port is the wallet-rpc started
        here (check_listener), then it refuses a request without the login (401), then it answers with the login."""
        self.identity = check_listener(self.port, self.proc, self.logfile)
        req = urllib.request.Request(self.rpc.url, data=b'{"jsonrpc":"2.0","id":"0","method":"get_version"}',
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=20)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                return
            raise SystemExit(f"refusing: unauthenticated request got HTTP {e.code}, expected 401")
        raise SystemExit("refusing: wallet-rpc answered without its login")

    def call(self, method, params=None, timeout=900):
        """Every request after startup: our wallet-rpc must still be running (if it died, another process could take the port)."""
        if self.proc.poll() is not None:
            raise SystemExit("refusing: the wallet-rpc started by this tool exited; not sending " + method)
        return self.rpc(method, params, timeout)

    def close(self):
        if self.proc is None:
            return
        # review of f6b3f44: talk to the port only if it was shown to be our wallet-rpc and that process still runs
        if getattr(self, "identity", None) and self.proc.poll() is None:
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
    """0035 (AppSec I3/F5): no default password; a password file must not be readable by group or others."""
    if a.password_file:
        # SEC-A3 L5: no symbolic link, owned by this user, mode 600; the open file is the checked one
        fd = os.open(a.password_file, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd) as f:
            st = os.fstat(f.fileno())
            if st.st_uid != os.geteuid():
                raise SystemExit(f"refusing: password file {a.password_file} is not owned by this user")
            if st.st_mode & 0o077:
                raise SystemExit(f"refusing: password file {a.password_file} is readable by group or others (mode {oct(st.st_mode & 0o777)}); chmod 600 it")
            return f.read().strip()
    pw = os.environ.get("CAIRNPORT_WALLET_PASSWORD")
    if not pw:
        raise SystemExit("refusing: no wallet password (give --password-file, mode 600, or CAIRNPORT_WALLET_PASSWORD); there is no default")
    return pw


def cmd_export(a):
    w = Wallet(a)
    try:
        info = w.call("is_multisig")
        if not info.get("multisig") or not info.get("ready"):
            raise SystemExit("not a ready multisig wallet")
        log(f"escrow: {info['threshold']}-of-{info['total']} multisig")
        hexinfo = w.call("export_multisig_info")["info"]
        write_private(a.out, hexinfo)
        bal = w.call("get_balance")
        log(json.dumps({"exported": a.out, "balance": bal["balance"], "unlocked_balance": bal["unlocked_balance"]}))
    finally:
        w.close()


def import_info(w, paths):
    """One or more other signers' exports. FCMP++ escrows need every signer's share announcement once (the wallet refuses
    to build or sign without them): a Haveno escrow wallet already has them from the trade; otherwise pass both."""
    paths = paths if isinstance(paths, list) else [paths]
    n = w.call("import_multisig_info", {"info": [open(p).read().strip() for p in paths]})["n_outputs"]
    w.call("refresh", timeout=3600)
    log(f"imported multisig info from {len(paths)} other signer(s) ({n} outputs)")


def cmd_create(a):
    w = Wallet(a)
    try:
        import_info(w, a.import_)
        bal = w.call("get_balance")
        if int(bal["unlocked_balance"]) == 0:
            raise SystemExit(f"nothing unlocked in the escrow (balance {bal['balance']}); is the late deposit unlocked?")
        r = w.call("sweep_all", {"address": a.to, "do_not_relay": True, "get_tx_hex": True, "priority": 1})  # lowest tier (one fee rule)
        txset = r.get("multisig_txset")
        if not txset:
            raise SystemExit("no multisig tx set returned")
        fcmp = is_fcmp_set(txset)
        if not fcmp:
            refuse_ring_set_after_fcmp(a.daemon)  # gap G-TRAP: nothing is written for a ring set once FCMP++ is active
        if fcmp and a.cosigned and os.path.exists(a.cosigned):
            raise SystemExit(f"refusing: {a.cosigned} already exists (from an earlier attempt?); remove it or pick a new name "
                             "(nothing was written; the unused nonce is discarded)")
        if fcmp and not (a.cosigned and a.max_fee):
            raise SystemExit("refusing: this escrow makes FCMP++ sets; run create with --cosigned FILE --max-fee ATOMIC so this "
                             "process can finish the payout (nothing was written; the unused nonce is discarded)")
        write_private(a.out, txset)
        log(json.dumps({"txset": a.out, "to": a.to, "amounts": r.get("amount_list"), "fees": r.get("fee_list"),
                        "escrow_unlocked_balance": bal["unlocked_balance"], "format": "FCMP++" if fcmp else "older"}))
        if fcmp:
            log(f"waiting for the arbitrator's co-signed set at {a.cosigned} (up to {a.wait_minutes} minutes; keep this running)")
            deadline = time.time() + 60 * a.wait_minutes
            # review 5 L-6: take the file only once it is a complete FCMP++ set whose size has stopped changing; a bad or
            # half-copied file is reported and the process keeps waiting (exiting would throw away the only nonce)
            last, seen_bad = None, None
            while True:
                if time.time() > deadline:
                    raise SystemExit("gave up waiting for the co-signed set; run create again for a new set")
                w.call("get_version", timeout=20)  # our wallet-rpc must still be the one holding the nonce
                cur = os.path.getsize(a.cosigned) if os.path.exists(a.cosigned) else None
                if cur and cur == last:
                    data = open(a.cosigned).read().strip()
                    try:
                        bytes.fromhex(data)
                        ok = is_fcmp_set(data) and data != txset
                    except ValueError:
                        ok = False
                    if ok:
                        try:
                            finish_in_session(w, a, data)
                            break
                        except SystemExit as e:
                            if data != seen_bad:
                                log(f"the file at {a.cosigned} was refused ({e}); still waiting for a correct one")
                            seen_bad = data
                    elif data != seen_bad:
                        log(f"the file at {a.cosigned} is not a co-signed FCMP++ set yet; still waiting")
                        seen_bad = data
                last = cur
                time.sleep(5)
    finally:
        w.close()


def daemon_tx(daemon, h):
    req = urllib.request.Request(daemon.rstrip("/") + "/get_transactions", data=json.dumps({"txs_hashes": [h]}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=60) as r:
        out = json.loads(r.read())
    txs = out.get("txs") or []
    return txs[0] if txs else None


def deposit_output_keys(daemon, h):
    """One-time output keys of the late deposit transaction, from the daemon (review of f6b3f44: the signed inputs must be
    the deposit's outputs)."""
    req = urllib.request.Request(daemon.rstrip("/") + "/get_transactions", data=json.dumps({"txs_hashes": [h], "decode_as_json": True}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=60) as r:
        txs = json.loads(r.read()).get("txs") or []
    if not txs:
        return set()
    keys = set()
    for o in json.loads(txs[0]["as_json"]).get("vout", []):
        t = o.get("target", {})
        k = t.get("tagged_key", {}).get("key") or t.get("key") or t.get("carrot_v1", {}).get("key")
        if k:
            keys.add(k)
    return keys


def _varint(b, i):
    n = shift = 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 0x7F) << shift
        shift += 7
        if not x & 0x80:
            return n, i


def extra_ok(extra_hex):
    """Only standard tx_extra fields: 0x01 tx pubkey, 0x02 nonce holding an 8-byte encrypted payment id (wallet2 adds a dummy
    one), 0x04 additional pubkeys, 0x00 padding to the end (same rule as the Phase 3 escrow checks, tests/escrow.py). Each field
    at most once: signing keeps only the first nonce (multisig_tx_builder_ringct set_tx_extra removes every nonce and adds the
    first back), so a description with two nonces would show a field that is not in the signed transaction (s18 cd-extra)."""
    try:
        b = bytes.fromhex(extra_hex or "")
        i = 0
        seen = set()
        while i < len(b):
            tag = b[i]
            i += 1
            if tag in seen and tag != 0x00:
                return False
            seen.add(tag)
            if tag == 0x00:
                return all(x == 0 for x in b[i:])
            if tag == 0x01:
                i += 32
            elif tag == 0x02:
                if b[i] != 9 or b[i + 1] != 0x01:
                    return False
                i += 10
            elif tag == 0x04:
                n, i = _varint(b, i)
                i += 32 * n
            else:
                return False
        return i == len(b)
    except (IndexError, ValueError):
        return False


def check_limits(a):
    if a.max_fee <= 0 or a.max_fee > MAX_FEE_CAP:
        raise SystemExit(f"refusing: --max-fee must be above 0 and at most {MAX_FEE_CAP}")
    if a.min_amount <= 0:
        raise SystemExit("refusing: --min-amount must be above 0")


def check_policy(desc, a, escrow_unlocked, deposit_in, deposit_keys=None, fcmp=False):
    """Signing policy (review of 8972622). Returns (amount, fee) or raises SystemExit before anything is signed. Every field
    read must be present (no defaults: a description without them is refused)."""
    if len(desc) != 1:
        raise SystemExit(f"refusing to sign: the set holds {len(desc)} transactions, expected exactly 1")
    t = desc[0]
    for k in ("recipients", "fee", "unlock_time", "change_amount", "ring_size", "dummy_outputs"):
        if k not in t:
            raise SystemExit(f"refusing to sign: the description has no {k}")
    # 0035 (AppSec F3): the network's ring size exactly, and at most the one dummy output a 1-destination tx gets
    want_ring = FCMP_RING_SIZE if fcmp else RING_SIZE
    if int(t["ring_size"]) != want_ring:
        raise SystemExit(f"refusing to sign: ring size {t['ring_size']} is not {want_ring}")
    if int(t["dummy_outputs"]) > 1:
        raise SystemExit(f"refusing to sign: {t['dummy_outputs']} dummy outputs (at most 1)")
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
    # review of f6b3f44 (agent findings F8, I1): no payment id, only standard extra fields, inputs are the deposit's outputs
    if t.get("payment_id", "").strip("0"):
        raise SystemExit(f"refusing to sign: the transaction carries payment id {t['payment_id']}")
    # review 5 L-7: for a Carrot/FCMP++ proposal, "extra" is only the proposal's optional extra field, not the real
    # tx_extra, so require it to be empty
    if fcmp and (t.get("extra") or "") != "":
        raise SystemExit("refusing to sign: the FCMP++ proposal carries extra data")
    if not fcmp and ("extra" not in t or not extra_ok(t["extra"])):
        raise SystemExit("refusing to sign: tx_extra holds non-standard fields")
    # describe_transfer's "pubkey" is the real ring member's ctkey (output key, then commitment): 64 bytes in hex; the first 32
    # bytes are the one-time output key (wallet_rpc_server.cpp on_describe_transfer). The first live run compared all 64 bytes
    # and refused a correct set (-fee0033b, kept as FAIL).
    srcs = [(x.get("pubkey") or "")[:64] for x in t.get("sources", [])]
    if not srcs or not deposit_keys or any(k not in deposit_keys for k in srcs):
        raise SystemExit("refusing to sign: the inputs are not outputs of the late deposit")
    return amount, fee


def daemon_height(daemon):
    req = urllib.request.Request(daemon.rstrip("/") + "/get_height", data=b"{}", headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=60) as r:
        return int(json.loads(r.read())["height"])


def check_binding(a):
    """Second sweep P-6: the payout goes only to the depositor's payout address from the signed contract.

    The binding is the arbitrator's own node's GetCairnportStatus answer for the trade (never a file from a trader):
    recovery_destinations maps each trader's deposit transaction hash to that trader's contract payout address.
    """
    path = getattr(a, "binding", None)
    if not path:
        raise SystemExit("refusing: --binding (your own node's GetCairnportStatus answer for this trade) is required")
    st = os.lstat(path)
    if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o022:
        raise SystemExit(f"refusing: {path} must be a regular file of yours that nobody else can write")
    try:
        with open(path) as f:
            status = json.load(f)
        if "status_json" in status:  # the gRPC reply as printed by the CLI
            status = json.loads(status["status_json"])
        if not isinstance(status, dict) or "settlement_status" not in status:
            raise ValueError("no settlement_status field")
    except (ValueError, KeyError, TypeError) as e:
        raise SystemExit(f"refusing: {path} is not your node's Trades.GetCairnportStatus answer ({e})")
    if "recovery_destinations" not in status:
        # Review R4 L-2: until the node reports recovery_destinations there is no trustworthy source for the
        # payout address. A hand-written file would put the requester's word back in charge, so stop here.
        raise SystemExit(f"refusing: {path} has no recovery_destinations. This Cairnport node does not report the "
                         "contract payout address of each deposit yet, so a late deposit cannot be paid out safely with "
                         "this tool. Do not write or edit this field by hand; see docs/TRAPPED-RECOVERY.md (Status).")
    destinations = status["recovery_destinations"]
    if not isinstance(destinations, dict) or destinations.get(a.expect_deposit) is None:
        raise SystemExit(f"refusing: {a.expect_deposit} is not a trader's deposit of this trade on your node")
    if destinations[a.expect_deposit] != a.expect_to:
        raise SystemExit(f"refusing: the deposit {a.expect_deposit} belongs to the trader whose contract payout address is "
                         f"{destinations[a.expect_deposit]}, not {a.expect_to}; pay only to the depositor's own address")


def cmd_sign_submit(a, submit=True):
    check_binding(a)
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
        bal = w.call("get_balance")
        try:  # the late deposit must pay this escrow
            tin = w.call("get_transfer_by_txid", {"txid": a.expect_deposit})
            ts = tin.get("transfers") or [tin.get("transfer")]
            deposit_in = sum(int(x["amount"]) for x in ts if x and x.get("type") == "in")
        except Exception as e:
            raise SystemExit(f"refusing to sign: late deposit {a.expect_deposit} is not an incoming transfer of this escrow ({e})")
        if deposit_in <= 0:
            raise SystemExit(f"refusing to sign: late deposit {a.expect_deposit} pays nothing to this escrow")
        if a.min_amount < deposit_in - a.max_fee:
            raise SystemExit(f"refusing: --min-amount {a.min_amount} is below the late deposit {deposit_in} minus --max-fee {a.max_fee}")
        txset = open(a.txset).read().strip()
        fcmp = is_fcmp_set(txset)
        if fcmp and submit:
            raise SystemExit("refusing: this is an FCMP++ set; it needs three messages (arbitrator: cosign; the trader's create then submits)")
        if not fcmp and not submit:
            raise SystemExit("refusing: cosign is for FCMP++ sets; this older-format set is signed and submitted with sign-submit")
        if not fcmp:
            refuse_ring_set_after_fcmp(a.daemon)  # gap G-TRAP: no ring set is signed once FCMP++ is active
        desc = w.call("describe_transfer", {"multisig_txset": txset})["desc"]
        amount, fee = check_policy(desc, a, int(bal["unlocked_balance"]), deposit_in, deposit_output_keys(a.daemon, a.expect_deposit), fcmp)
        if fcmp:
            expected = check_expected_fee(desc[0], daemon_fee_rate(a.daemon))
            log(json.dumps({"checked": f"fee at most {MAX_OVER_EXPECTED_PCT}% above the expected fee", "fee": fee, "expected": expected}))
        log(json.dumps({"checked": "one tx; every destination is the trader's address; fee within --max-fee; amount at least "
                        "--min-amount; whole unlocked balance; no change; no unlock time; no payment id; standard extra; inputs are the deposit's outputs", "amount": amount, "fee": fee}))
        signed = w.call("sign_multisig", {"tx_data_hex": txset})
        if not submit:
            if signed.get("tx_hash_list"):
                raise SystemExit("refusing: the set was already complete before this signature (expected one signer before the arbitrator)")
            tmp = a.out + ".part"
            write_private(tmp, signed["tx_data_hex"])  # review 5 L-6: whole file appears at once
            os.replace(tmp, a.out)
            log(json.dumps({"cosigned": a.out, "amount": amount, "fee": fee, "to": a.expect_to,
                            "next": "give this file to the trader's waiting create"}))
            return
        hashes = w.call("submit_multisig", {"tx_data_hex": signed["tx_data_hex"]})["tx_hash_list"]
        log(json.dumps({"submitted": hashes, "amount": amount, "fee": fee, "to": a.expect_to}))
    finally:
        w.close()


def finish_in_session(w, a, txset):
    """FCMP++ message 3 (trader), in the process that made the proposal: the set must pay only --to with no change and no
    unlock time, with a fee within --max-fee; the wallet itself refuses a set that is not its own proposal or that the
    arbitrator has not co-signed. Then the second signature and submit."""
    if a.max_fee <= 0 or a.max_fee > MAX_FEE_CAP:
        raise SystemExit(f"refusing: --max-fee must be above 0 and at most {MAX_FEE_CAP}")
    if not is_fcmp_set(txset):
        raise SystemExit("refusing: the co-signed file is not an FCMP++ set")
    desc = w.call("describe_transfer", {"multisig_txset": txset})["desc"]
    if len(desc) != 1:
        raise SystemExit(f"refusing: the set holds {len(desc)} transactions, expected exactly 1")
    t = desc[0]
    dests = [(d.get("address"), int(d.get("amount", 0))) for d in t.get("recipients", [])]
    if not dests or any(addr != a.to or x <= 0 for addr, x in dests):
        raise SystemExit(f"refusing: destinations {dests} are not all {a.to}")
    if int(t.get("change_amount", 1)) != 0 or int(t.get("unlock_time", 1)) != 0:
        raise SystemExit("refusing: change or unlock time in the set")
    if int(t.get("fee", a.max_fee + 1)) > a.max_fee:
        raise SystemExit(f"refusing: fee {t.get('fee')} is above --max-fee {a.max_fee}")
    check_expected_fee(t, daemon_fee_rate(a.daemon))  # review 11 M-3: the 15% rule on the FCMP++ submit path too
    if (t.get("extra") or "") != "" or (t.get("payment_id") or "").strip("0"):
        raise SystemExit("refusing: an FCMP++ recovery set carries extra data or a payment id")
    try:
        signed = w.call("sign_multisig", {"tx_data_hex": txset})
    except Exception as e:  # e.g. not co-signed yet, or not this wallet's proposal: keep waiting
        raise SystemExit(f"the wallet refused to sign it: {e}")
    if not signed.get("tx_hash_list"):
        raise SystemExit("refusing: the set is not complete after this signature")
    hashes = w.call("submit_multisig", {"tx_data_hex": signed["tx_data_hex"]})["tx_hash_list"]
    log(json.dumps({"submitted": hashes, "amount": sum(x for _, x in dests), "fee": int(t["fee"]), "to": a.to}))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("export", "create", "sign-submit", "cosign"):
        s = sub.add_parser(name)
        s.add_argument("--wallet", required=True, help="path of the party's escrow wallet file (without .keys)")
        s.add_argument("--workdir", required=True, help="this party's private work directory (keeps the wallet copy)")
        s.add_argument("--password-file")
        s.add_argument("--daemon", default="http://172.31.250.10:48081")
        s.add_argument("--rpc-bin")
        s.add_argument("--rpc-bin-sha256", help="sha256 of a wallet-rpc build that is not pinned in this tool, after checking it")
        s.add_argument("--testnet", action="store_true", default=True)
        if name == "export":
            s.add_argument("--out", required=True)
        if name == "create":
            s.add_argument("--import", dest="import_", required=True, nargs="+")
            s.add_argument("--to", required=True)
            s.add_argument("--out", required=True)
            s.add_argument("--cosigned", help="FCMP++: file the arbitrator's cosign writes; this process waits for it, then submits")
            s.add_argument("--max-fee", type=int, help="FCMP++: largest network fee to sign in the final step, atomic units")
            s.add_argument("--wait-minutes", type=int, default=24 * 60)
        if name in ("sign-submit", "cosign"):
            s.add_argument("--import", dest="import_", required=True, nargs="+")
            s.add_argument("--txset", required=True)
            s.add_argument("--expect-to", required=True)
            s.add_argument("--expect-deposit", required=True)
            s.add_argument("--max-fee", type=int, required=True, help="largest network fee to sign, atomic units")
            s.add_argument("--min-amount", type=int, required=True, help="smallest amount the trader must receive, atomic units")
            s.add_argument("--binding", required=True, help="your own node's Trades.GetCairnportStatus answer for the trade (JSON file)")
            if name == "cosign":
                s.add_argument("--out", required=True)
    a = p.parse_args()
    if not a.rpc_bin:
        # Haveno's node directory holds the wallet-rpc it uses: <node>/vey_testnet/wallet/<file> -> <node>/monero-wallet-rpc
        a.rpc_bin = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(a.wallet)))), "monero-wallet-rpc")
    {"export": cmd_export, "create": cmd_create, "sign-submit": cmd_sign_submit,
     "cosign": lambda x: cmd_sign_submit(x, submit=False)}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
