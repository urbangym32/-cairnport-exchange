"""Phase 6 account and wallet lifecycle on a fresh node (carol) with a password required: create with a password,
receive funds, back up, change the password, refuse a wrong password, delete, restore from the backup, and
create from the recovery phrase. Isolated FCMP++ testnet on loopback only; disposable account.

Usage: python3 account_checks.py   (starts carol itself; data in $P5_DATA/carol)"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "phase5"))
import p5  # noqa: E402

hv, pb, vey = p5.hv, p5.pb, p5.vey
hv.RESULTS = os.path.join(p5.REPO, "evidence", "phase6", "results.jsonl")
os.makedirs(os.path.dirname(hv.RESULTS), exist_ok=True)
hv.PORTS["carol"] = 10001
CASE = "p6-account"
DATA = os.path.join(p5.DATA, "carol")
JAR = "/home/claude/up/haveno/daemon/build/libs/daemon-all.jar"
PW1, PW2 = "carol-" + os.urandom(6).hex(), "carol2-" + os.urandom(6).hex()


def start():
    os.makedirs(DATA, exist_ok=True)
    if not os.path.exists(os.path.join(DATA, "monero-wallet-rpc")):
        subprocess.run(["cp", os.path.join(p5.DATA, "alice", "monero-wallet-rpc"), DATA], check=True)
    # security pass (SEC-A4 L4): the API password is in a 0600 haveno.properties, not on the command line
    fd = os.open(os.path.join(DATA, "haveno.properties"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    os.write(fd, b"apiPassword=apitest\n")
    os.close(fd)
    args = ["java", "-Xmx1g", "-Dcairnport.testHarness=true", "-cp", JAR, "haveno.daemon.app.HavenoDaemonMain", "--baseCurrencyNetwork=VEY_TESTNET",
            "--useLocalhostForP2P=true", "--nodePort=7777", "--appName=cairnport-VEY_TESTNET_carol",
            f"--appDataDir={DATA}", "--xmrNode=http://127.0.0.1:38081", "--ignoreLocalXmrNode=false",
            "--providers=http://127.0.0.1:8078/", "--apiPort=10001", "--apiBindAddress=127.0.0.1",
            "--passwordRequired=true", "--useNativeXmrWallet=false", "--walletRpcBindPort=38193"]
    p = subprocess.Popen(args, stdout=open(DATA + ".out", "a"), stderr=subprocess.STDOUT)
    open(DATA + ".pid", "w").write(str(p.pid))
    hv.wait(lambda: _ok(lambda n: n.call("account", "AccountExists", pb.AccountExistsRequest(), timeout=10, retries=1)), "carol API up", timeout=300, every=5)


def stop():
    try:
        pid = int(open(DATA + ".pid").read())
        os.kill(pid, 15)
        for _ in range(120):
            os.kill(pid, 0)
            time.sleep(1)
    except (OSError, ValueError):
        pass


def _ok(f):
    try:
        f(hv.Node("carol"))
        return True
    except Exception:
        return False


def node():
    return hv.Node("carol")


def initialised():
    return _ok(lambda n: n.call("account", "IsAppInitialized", pb.IsAppInitializedRequest(), timeout=10, retries=1).is_app_initialized or (_ for _ in ()).throw(RuntimeError()))


def primary():
    # right after OpenAccount the app reports initialised a little before the wallet answers ("wallet is not yet available")
    box = []
    hv.wait(lambda: _ok(lambda n: box.append(n.call("wallets", "GetXmrPrimaryAddress", pb.GetXmrPrimaryAddressRequest(), timeout=30,
                                                       retries=1).primary_address)), "wallet available", timeout=900, every=10)
    return box[-1]


def main():
    stop()
    start()
    n = node()
    if n.call("account", "AccountExists", pb.AccountExistsRequest()).account_exists:
        n.call("account", "DeleteAccount", pb.DeleteAccountRequest(), timeout=300)
        stop(); start(); n = node()
    n.call("account", "CreateAccount", pb.CreateAccountRequest(password=PW1), timeout=600)
    hv.wait(initialised, "carol initialised", timeout=1800, every=10)
    addr = primary()
    hv.log(CASE, "create: a new account with a password gets its own trading wallet", addr.startswith("M"), {"primary": addr[:12] + "…"})
    # receive a little VEY by mining to it (coinbase), so a restore has something to find
    vey.mine_blocks(2, addr)
    hv.mine(62)
    seed = n.call("wallets", "GetXmrSeed", pb.GetXmrSeedRequest()).seed
    hv.log(CASE, "backup: the recovery phrase is available (25 words, not printed)", len(seed.split()) == 25, {"words": len(seed.split())})
    zipb = b"".join(r.zip_bytes for r in n.account.BackupAccount(pb.BackupAccountRequest(), metadata=n.md, timeout=600))
    hv.log(CASE, "backup: the full account backup (wallets, trades, settings) downloads as one archive", len(zipb) > 1000, {"bytes": len(zipb)})
    # a backup closes and reopens the account in-process (as do CloseAccount + OpenAccount); before Haveno 0044 a node started with --xmrNode lost its
    # monerod connection there and the wallet stayed unavailable until a restart (first Phase 6 run)
    hv.log(CASE, "backup: the wallet keeps working after a backup, without a restart", primary() == addr, None)
    # password change, lock, wrong password refused
    n.call("account", "ChangePassword", pb.ChangePasswordRequest(old_password=PW1, new_password=PW2), timeout=600)
    n.call("account", "CloseAccount", pb.CloseAccountRequest(), timeout=300)
    try:
        n.call("account", "OpenAccount", pb.OpenAccountRequest(password=PW1), timeout=300, retries=1)
        wrong = True
    except hv.grpc.RpcError as e:
        wrong, why = False, e.details()
    hv.log(CASE, "password: after a change, the old password no longer opens the account", not wrong, None if wrong else why[:160])
    n.call("account", "OpenAccount", pb.OpenAccountRequest(password=PW2), timeout=600, retries=1)
    hv.wait(initialised, "carol reopened", timeout=1800, every=10)
    hv.log(CASE, "password: the new password opens it and the wallet is the same", primary() == addr, None)
    # delete, then restore from the backup archive
    n.call("account", "DeleteAccount", pb.DeleteAccountRequest(), timeout=300)
    stop(); start(); n = node()
    gone = not n.call("account", "AccountExists", pb.AccountExistsRequest()).account_exists
    hv.log(CASE, "delete: the account is gone", gone, None)
    chunk = 1 << 20
    for off in range(0, len(zipb), chunk):
        n.call("account", "RestoreAccount", pb.RestoreAccountRequest(zip_bytes=zipb[off:off + chunk], offset=off, total_length=len(zipb),
                                                                     has_more=off + chunk < len(zipb)), timeout=600, retries=1)
    stop(); start(); n = node()
    # the archive was made before the password change, so it opens with the password it was made with
    try:
        n.call("account", "OpenAccount", pb.OpenAccountRequest(password=PW2), timeout=600, retries=1)
        used = "new"
    except hv.grpc.RpcError as e:
        hv.log(CASE, "restore: a backup made before a password change does not open with the newer password", True, e.details()[:160])
        n.call("account", "OpenAccount", pb.OpenAccountRequest(password=PW1), timeout=600, retries=1)
        used = "old"
    hv.log(CASE, "restore: the restored account opens with the password the backup was made with", used == "old", {"password_used": used})
    hv.wait(initialised, "carol restored", timeout=1800, every=10)
    hv.log(CASE, "restore: the backup archive brings back the same wallet", primary() == addr, None)
    bal = node().call("wallets", "GetBalances", pb.GetBalancesRequest()).balances.xmr
    hv.log(CASE, "restore: the restored wallet sees its funds", int(bal.balance) > 0, {"balance": int(bal.balance) / 10 ** 12})
    # recovery phrase alone: a new account from the seed gets the same wallet (not the trades: see the backup guide)
    node().call("account", "DeleteAccount", pb.DeleteAccountRequest(), timeout=300)
    stop(); start(); n = node()
    n.call("account", "CreateAccountFromSeed", pb.CreateAccountFromSeedRequest(password=PW1, seed=seed, restore_height=0), timeout=1800, retries=1)
    hv.wait(initialised, "carol from seed", timeout=3600, every=15)
    hv.log(CASE, "recovery phrase: a new account from the phrase gets the same wallet address", primary() == addr, None)
    hv.wait(lambda: int(node().call("wallets", "GetBalances", pb.GetBalancesRequest()).balances.xmr.balance) > 0, "seed wallet finds funds",
            timeout=1800, every=15, mine_each=0)
    hv.log(CASE, "recovery phrase: the wallet's funds are found again after a rescan", True, None)
    stop()


if __name__ == "__main__":
    main()
