#!/usr/bin/env python3
"""Regression test for tools/recover_trapped.py sign-submit (review of 8972622, finding 2): the signing policy refuses a
set before anything is signed unless every condition holds. Mocked wallet-rpc and daemon; no network, no wallets.

    python3 -I tests/test_recover_trapped.py
"""
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("recover_trapped", os.path.join(HERE, "..", "tools", "recover_trapped.py"))
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)

TO = "TRADERADDR"
DEP = "ab" * 32
BAL = 973_500_000_000
FEE = 1_677_500_000
KEY = "cd" * 32
EXTRA = "01" + "ab" * 32 + "020901" + "00" * 8


def good_desc():
    return [{"recipients": [{"address": TO, "amount": BAL - FEE}], "fee": FEE, "unlock_time": 0, "change_amount": 0,
             "payment_id": "", "extra": EXTRA, "ring_size": 16, "dummy_outputs": 1, "sources": [{"amount": BAL, "pubkey": KEY + "cd" * 32, "global_index": 1}]}]


class FakeWallet:
    calls = []
    desc = None
    balance = BAL
    deposit_in = BAL
    sweep_txset = "00"  # an older-format (ring) set

    def __init__(self, a):
        FakeWallet.calls = []

    def call(self, method, params=None, timeout=900):
        FakeWallet.calls.append(method)
        if method == "import_multisig_info":
            return {"n_outputs": 2}
        if method == "get_balance":
            return {"balance": FakeWallet.balance, "unlocked_balance": FakeWallet.balance}
        if method == "describe_transfer":
            return {"desc": FakeWallet.desc}
        if method == "get_transfer_by_txid":
            if FakeWallet.deposit_in is None:
                raise RuntimeError("get_transfer_by_txid: Transaction not found.")
            return {"transfer": {"type": "in", "amount": FakeWallet.deposit_in}, "transfers": [{"type": "in", "amount": FakeWallet.deposit_in}]}
        if method == "sign_multisig":
            return {"tx_data_hex": "signed"}
        if method == "submit_multisig":
            return {"tx_hash_list": ["cd" * 32]}
        if method == "sweep_all":
            return {"multisig_txset": FakeWallet.sweep_txset, "amount_list": [BAL - FEE], "fee_list": [FEE]}
        return {}

    def close(self):
        pass


class SignPolicy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.txset = os.path.join(self.tmp, "recovery.txset")
        self.info = os.path.join(self.tmp, "trader.info")
        open(self.txset, "w").write("00")
        open(self.info, "w").write("00")
        rt.Wallet = FakeWallet
        rt.daemon_tx = lambda daemon, h: {"in_pool": False, "block_height": 35781}
        rt.daemon_height = lambda daemon: 35781 + 20
        rt.deposit_output_keys = lambda daemon, h: {KEY, "ef" * 32}
        rt.log = lambda msg: None
        rt.daemon_hf_version = lambda daemon: 16  # before the FCMP++ fork, unless a test says otherwise
        FakeWallet.desc, FakeWallet.balance, FakeWallet.deposit_in = good_desc(), BAL, BAL
        FakeWallet.calls = []
        self.binding = os.path.join(self.tmp, "status.json")
        with open(self.binding, "w") as f:
            json.dump({"recovery_state": None, "settlement_status": "", "recovery_destinations": {DEP: TO, "ef" * 32: "OTHERTRADER"}}, f)
        os.chmod(self.binding, 0o600)
        self.argv = sys.argv[:]

    def tearDown(self):
        sys.argv = self.argv

    def args(self, **kw):
        d = dict(wallet="w", workdir=self.tmp, password_file=None, daemon="http://x", rpc_bin="x", testnet=True,
                 import_=self.info, txset=self.txset, expect_to=TO, expect_deposit=DEP, max_fee=2 * FEE, min_amount=BAL - 2 * FEE,
                 binding=self.binding)
        d.update(kw)
        return types.SimpleNamespace(**d)

    def refused(self, a, why):
        with self.assertRaises(SystemExit) as cm:
            rt.cmd_sign_submit(a)
        self.assertIn(why, str(cm.exception))
        self.assertNotIn("sign_multisig", FakeWallet.calls, "signed although the policy failed")
        self.assertNotIn("submit_multisig", FakeWallet.calls)
        return str(cm.exception)

    def test_good_set_is_signed(self):
        rt.cmd_sign_submit(self.args())
        self.assertIn("sign_multisig", FakeWallet.calls)
        self.assertIn("submit_multisig", FakeWallet.calls)

    def test_fee_above_ceiling(self):
        self.refused(self.args(max_fee=FEE - 1, min_amount=BAL - FEE + 1), "above --max-fee")

    def test_amount_below_minimum(self):
        self.refused(self.args(min_amount=BAL - FEE + 1), "below --min-amount")

    def test_unlock_time(self):
        FakeWallet.desc[0]["unlock_time"] = 40000
        self.refused(self.args(), "unlock_time")

    def test_other_destination(self):
        FakeWallet.desc[0]["recipients"].append({"address": "OTHER", "amount": 1})
        self.refused(self.args(), "destinations")

    def test_change_left_in_escrow(self):
        FakeWallet.desc[0]["change_amount"] = 5
        self.refused(self.args(), "change")

    def test_not_whole_balance(self):
        FakeWallet.balance = BAL + 10 ** 12  # a second output in the escrow that this set does not move
        self.refused(self.args(), "unlocked balance")

    # agent reviews of the fix (Code Reviewer B, AppSec M2, L1, L2)
    def test_zero_or_negative_limits(self):
        self.refused(self.args(min_amount=0), "--min-amount must be above 0")
        self.refused(self.args(max_fee=0), "--max-fee must be above 0")
        self.refused(self.args(max_fee=-5), "--max-fee must be above 0")

    def test_fee_ceiling_above_hard_cap(self):
        self.refused(self.args(max_fee=rt.MAX_FEE_CAP + 1), "at most")

    def test_min_amount_far_below_deposit(self):
        self.refused(self.args(min_amount=1), "minus --max-fee")

    def test_missing_fields_refused(self):
        for k in ("unlock_time", "change_amount", "fee", "ring_size", "dummy_outputs"):
            FakeWallet.desc = good_desc()
            del FakeWallet.desc[0][k]
            self.refused(self.args(), f"no {k}")

    def test_zero_amount_destination(self):
        FakeWallet.desc[0]["recipients"].append({"address": TO, "amount": 0})
        self.refused(self.args(), "not positive")

    # second sweep P-6: the payout is bound to the depositor's contract payout address on the arbitrator's own node
    def test_payout_to_another_address_than_the_depositors(self):
        self.refused(self.args(expect_to="OTHERTRADER"), "pay only to the depositor's own address")

    def test_deposit_not_in_the_binding(self):
        self.refused(self.args(expect_deposit="12" * 32), "not a trader's deposit")

    def test_binding_required(self):
        self.refused(self.args(binding=None), "--binding")

    def test_binding_writable_by_others(self):
        os.chmod(self.binding, 0o666)
        self.refused(self.args(), "nobody else can write")

    def test_binding_as_cli_reply(self):
        with open(self.binding, "w") as f:
            json.dump({"status_json": json.dumps({"settlement_status": "", "recovery_destinations": {DEP: TO}})}, f)
        rt.cmd_sign_submit(self.args())
        self.assertIn("sign_multisig", FakeWallet.calls)

    # review R4 L-2: a node that does not report recovery_destinations yet stops the tool with a plain reason
    def test_binding_without_recovery_destinations(self):
        with open(self.binding, "w") as f:
            json.dump({"recovery_state": None, "settlement_status": ""}, f)
        self.refused(self.args(), "does not report the contract payout address")
        self.assertNotIn("sign_multisig", FakeWallet.calls)

    def test_binding_that_is_not_a_status_answer(self):
        with open(self.binding, "w") as f:
            json.dump({"recovery_destinations": {DEP: TO}}, f)
        self.refused(self.args(), "not your node's Trades.GetCairnportStatus answer")

    def test_deposit_not_in_this_escrow(self):
        FakeWallet.deposit_in = None
        self.refused(self.args(), "not an incoming transfer")

    def test_deposit_too_few_confirmations(self):
        rt.daemon_height = lambda daemon: 35781 + 3
        with self.assertRaises(SystemExit) as cm:
            rt.cmd_sign_submit(self.args())
        self.assertIn("confirmations", str(cm.exception))

    def test_two_transactions(self):
        FakeWallet.desc = good_desc() + good_desc()
        self.refused(self.args(), "exactly 1")

    def test_deposit_not_on_chain(self):
        rt.daemon_tx = lambda daemon, h: {"in_pool": True, "block_height": 0}
        with self.assertRaises(SystemExit) as cm:
            rt.cmd_sign_submit(self.args())
        self.assertIn("not on chain", str(cm.exception))

    # review of f6b3f44 (agent findings F8, I1)
    def test_payment_id(self):
        FakeWallet.desc[0]["payment_id"] = "1122334455667788"
        self.refused(self.args(), "payment id")

    def test_nonstandard_extra(self):
        FakeWallet.desc[0]["extra"] = EXTRA + "de0400000000"
        self.refused(self.args(), "non-standard")

    def test_second_payment_id_nonce(self):
        # s18 cd-extra: signing keeps only the first nonce, so a second one would be shown but not signed
        FakeWallet.desc[0]["extra"] = EXTRA + "020901" + "11" * 8
        self.refused(self.args(), "non-standard")

    def test_input_not_from_deposit(self):
        FakeWallet.desc[0]["sources"].append({"amount": 1, "pubkey": "99" * 32, "global_index": 2})
        self.refused(self.args(), "not outputs of the late deposit")

    def test_no_sources(self):
        FakeWallet.desc[0]["sources"] = []
        self.refused(self.args(), "not outputs of the late deposit")

    def test_ring_size_not_16(self):  # 0035 (AppSec F3)
        FakeWallet.desc[0]["ring_size"] = 11
        self.refused(self.args(), "ring size 11 is not 16")

    def test_extra_dummy_outputs(self):  # 0035 (AppSec F3)
        FakeWallet.desc[0]["dummy_outputs"] = 3
        self.refused(self.args(), "3 dummy outputs")

    def test_no_default_password(self):  # 0035 (AppSec I3/F5)
        old = os.environ.pop("CAIRNPORT_WALLET_PASSWORD", None)
        try:
            with self.assertRaises(SystemExit) as cm:
                rt.password(self.args())
            self.assertIn("no default", str(cm.exception))
        finally:
            if old is not None:
                os.environ["CAIRNPORT_WALLET_PASSWORD"] = old

    def test_password_file_mode(self):  # 0035 (AppSec F5)
        f = os.path.join(self.tmp, "pw")
        open(f, "w").write("secret-for-test\n")
        os.chmod(f, 0o644)
        with self.assertRaises(SystemExit) as cm:
            rt.password(self.args(password_file=f))
        self.assertIn("readable by group or others", str(cm.exception))
        os.chmod(f, 0o600)
        self.assertEqual(rt.password(self.args(password_file=f)), "secret-for-test")

    # gap G-TRAP: VEY is an FCMP++ coin; once rule set 17 is active an older (CLSAG, ring) set is never signed or written
    def test_ring_set_refused_once_fcmp_active(self):
        for version in (17, 18):
            rt.daemon_hf_version = lambda daemon, v=version: v
            self.refused(self.args(), "FCMP++ is active on this chain")

    def test_ring_set_refused_when_rule_set_unknown(self):
        def fail(daemon):
            raise OSError("connection refused")
        rt.daemon_hf_version = fail
        self.refused(self.args(), "did not say which rule set is active")

    def create_args(self, **kw):
        d = dict(wallet="w", workdir=self.tmp, password_file=None, daemon="http://x", rpc_bin="x", testnet=True,
                 import_=[self.info], to=TO, out=os.path.join(self.tmp, "recovery.txset.out"), cosigned=None, max_fee=None,
                 wait_minutes=1)
        d.update(kw)
        return types.SimpleNamespace(**d)

    def test_create_ring_set_refused_once_fcmp_active(self):
        rt.daemon_hf_version = lambda daemon: 17
        a = self.create_args()
        with self.assertRaises(SystemExit) as cm:
            rt.cmd_create(a)
        self.assertIn("FCMP++ is active on this chain", str(cm.exception))
        self.assertFalse(os.path.exists(a.out), "wrote a ring set after the FCMP++ fork")

    def test_create_ring_set_before_fcmp_is_written(self):
        a = self.create_args()
        rt.cmd_create(a)
        self.assertEqual(open(a.out).read(), "00")

    def test_create_fcmp_set_does_not_ask_for_the_rule_set(self):
        def unexpected(daemon):
            raise AssertionError("an FCMP++ set needs no rule-set check")
        rt.daemon_hf_version = unexpected
        FakeWallet.sweep_txset = rt.FCMP_SET_MAGIC.hex() + "00"
        try:
            with self.assertRaises(SystemExit) as cm:
                rt.cmd_create(self.create_args())
            self.assertIn("--cosigned FILE --max-fee", str(cm.exception))
        finally:
            FakeWallet.sweep_txset = "00"

    def test_limits_are_required_arguments(self):
        sys.argv = ["recover_trapped.py", "sign-submit", "--wallet", "w", "--workdir", self.tmp, "--import", self.info,
                    "--txset", self.txset, "--expect-to", TO, "--expect-deposit", DEP]
        with self.assertRaises(SystemExit):
            rt.main()


class ListenerIPv6(unittest.TestCase):
    """0035 (CR F11): the kernel of the test environment has no IPv6 (socket(AF_INET6) fails with EAFNOSUPPORT), so no IPv6
    listener can exist there and the live IPv6 case cannot run. The IPv6 branch of listeners() is checked here on
    synthetic /proc/net/tcp6 content: a dual-stack "::" listener, a v4-mapped 127.0.0.1 listener and a v4-mapped
    0.0.0.0 listener on the port are counted; "::1" (cannot accept 127.0.0.1), another port and non-LISTEN states are not."""
    PORT = 0x9C40
    HEAD = "  sl  local_address                         remote_address                        st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"

    def fake(self, tcp4, tcp6):
        files = {"/proc/net/tcp": tcp4, "/proc/net/tcp6": tcp6}
        real = open

        def op(path, *a, **k):
            if path in files:
                if files[path] is None:
                    raise OSError("absent")
                import io
                return io.StringIO(files[path])
            return real(path, *a, **k)
        rt.open = op
        self.addCleanup(lambda: delattr(rt, "open"))

    def row(self, addr, port, st, uid, inode):
        return f"   0: {addr}:{port:04X} {'0' * len(addr)}:0000 {st} 00000000:00000000 00:00000000 00000000 {uid:5d}        0 {inode} 1 0\n"

    def test_ipv6_listeners_counted(self):
        p = self.PORT
        tcp6 = self.HEAD + "".join([
            self.row("00000000000000000000000000000000", p, "0A", 1000, 11),   # "::" dual stack: accepts 127.0.0.1
            self.row("0000000000000000FFFF00000100007F", p, "0A", 1001, 12),   # ::ffff:127.0.0.1
            self.row("0000000000000000FFFF000000000000", p, "0A", 1002, 13),   # ::ffff:0.0.0.0
            self.row("00000000000000000000000001000000", p, "0A", 1003, 14),   # ::1: cannot accept 127.0.0.1
            self.row("00000000000000000000000000000000", p + 1, "0A", 1004, 15),  # another port
            self.row("00000000000000000000000000000000", p, "01", 1005, 16),   # ESTABLISHED, not LISTEN
        ])
        self.fake(self.HEAD + self.row("0100007F", p, "0A", 999, 10), tcp6)
        self.assertEqual(sorted(rt.listeners(p)), [(999, 10), (1000, 11), (1001, 12), (1002, 13)])

    def test_ipv6_listener_alone_is_refused_as_second_socket(self):
        p = self.PORT
        self.fake(self.HEAD + self.row("0100007F", p, "0A", os.geteuid(), 10),
                  self.HEAD + self.row("00000000000000000000000000000000", p, "0A", os.geteuid(), 11))

        class Alive:
            pid = os.getpid()

            def poll(self):
                return None
        log = os.path.join(tempfile.mkdtemp(), "log")
        open(log, "w").write("Starting wallet RPC server\n")
        with self.assertRaises(SystemExit) as cm:
            rt.check_listener(p, Alive(), log)
        self.assertIn("2 listening sockets", str(cm.exception))

    def test_no_tcp6_file(self):
        self.fake(self.HEAD + self.row("0100007F", self.PORT, "0A", 5, 10), None)
        self.assertEqual(rt.listeners(self.PORT), [(5, 10)])


class FileSafety(unittest.TestCase):
    """Security pass 2026-12-07 (SEC-A3 M2, L5): pinned wallet-rpc, no symbolic links, private outputs."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        rt.log = lambda *x: None

    def test_workdir_symlink_refused(self):
        real = os.path.join(self.d, "real")
        os.mkdir(real, 0o700)
        link = os.path.join(self.d, "link")
        os.symlink(real, link)
        with self.assertRaises(SystemExit) as cm:
            rt.private_workdir(link)
        self.assertIn("symbolic link", str(cm.exception))

    def test_password_file_symlink_refused(self):
        real = os.path.join(self.d, "pw")
        fd = os.open(real, os.O_WRONLY | os.O_CREAT, 0o600)
        os.write(fd, b"secret")
        os.close(fd)
        link = os.path.join(self.d, "pwlink")
        os.symlink(real, link)
        with self.assertRaises(OSError):
            rt.password(types.SimpleNamespace(password_file=link))
        self.assertEqual(rt.password(types.SimpleNamespace(password_file=real)), "secret")

    def test_password_file_mode_refused(self):
        real = os.path.join(self.d, "pw2")
        fd = os.open(real, os.O_WRONLY | os.O_CREAT, 0o644)
        os.write(fd, b"secret")
        os.close(fd)
        os.chmod(real, 0o644)
        with self.assertRaises(SystemExit):
            rt.password(types.SimpleNamespace(password_file=real))

    def test_unpinned_rpc_bin_refused(self):
        b = os.path.join(self.d, "monero-wallet-rpc")
        open(b, "wb").write(b"#!/bin/sh\necho replaced\n")
        with self.assertRaises(SystemExit) as cm:
            rt.private_rpc_bin(b, self.d)
        self.assertIn("not a pinned wallet-rpc build", str(cm.exception))

    def test_rpc_bin_runs_from_private_copy(self):
        b = os.path.join(self.d, "monero-wallet-rpc")
        data = b"#!/bin/sh\necho ok\n"
        open(b, "wb").write(data)
        import hashlib
        dst = rt.private_rpc_bin(b, self.d, hashlib.sha256(data).hexdigest())
        self.assertTrue(dst.startswith(self.d) and dst != b)
        self.assertEqual(open(dst, "rb").read(), data)
        self.assertEqual(os.stat(dst).st_mode & 0o777, 0o700)

    def test_outputs_private_and_no_symlink(self):
        out = os.path.join(self.d, "out.info")
        rt.write_private(out, "x")
        self.assertEqual(os.stat(out).st_mode & 0o777, 0o600)
        target = os.path.join(self.d, "elsewhere")
        open(target, "w").write("keep")
        link = os.path.join(self.d, "link.info")
        os.symlink(target, link)
        with self.assertRaises(OSError):
            rt.write_private(link, "y")
        self.assertEqual(open(target).read(), "keep")


class OneFeeRuleTest(unittest.TestCase):  # Dave 2026-12-07: one fee rule, 15% over expected, 0.2 VEY backstop
    RATE = 4_700_000

    def test_weight_matches_real_payouts(self):
        self.assertEqual(rt.fcmp_tx_weight(1, 2), 7650)
        self.assertEqual(rt.fcmp_tx_weight(2, 3), 9315)

    def test_backstop_is_0_2_vey(self):
        self.assertEqual(rt.MAX_FEE_CAP, 200_000_000_000)

    def test_honest_and_limit_fees_pass(self):
        t = {"sources": [{}], "recipients": [{"address": "x", "amount": 1}], "fee": self.RATE * 7650}
        self.assertEqual(rt.check_expected_fee(t, self.RATE), self.RATE * 7650)
        t["fee"] = self.RATE * 7650 * 115 // 100
        rt.check_expected_fee(t, self.RATE)

    def test_fee_over_15_percent_refused(self):
        t = {"sources": [{}], "recipients": [{"address": "x", "amount": 1}], "fee": self.RATE * 7650 * 115 // 100 + 1}
        with self.assertRaises(SystemExit) as c:
            rt.check_expected_fee(t, self.RATE)
        self.assertIn("15% above the expected fee", str(c.exception))

    def test_no_sources_refused(self):
        with self.assertRaises(SystemExit):
            rt.check_expected_fee({"sources": [], "recipients": [{"address": "x", "amount": 1}], "fee": 1}, self.RATE)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    print(json.dumps({"tests": r.testsRun, "failures": len(r.failures), "errors": len(r.errors)}))
    sys.exit(0 if r.wasSuccessful() else 1)

