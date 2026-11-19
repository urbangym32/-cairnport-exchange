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
             "payment_id": "", "extra": EXTRA, "sources": [{"amount": BAL, "pubkey": KEY + "cd" * 32, "global_index": 1}]}]


class FakeWallet:
    calls = []
    desc = None
    balance = BAL
    deposit_in = BAL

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
        FakeWallet.desc, FakeWallet.balance, FakeWallet.deposit_in = good_desc(), BAL, BAL
        self.argv = sys.argv[:]

    def tearDown(self):
        sys.argv = self.argv

    def args(self, **kw):
        d = dict(wallet="w", workdir=self.tmp, password_file=None, daemon="http://x", rpc_bin="x", testnet=True,
                 import_=self.info, txset=self.txset, expect_to=TO, expect_deposit=DEP, max_fee=2 * FEE, min_amount=BAL - 2 * FEE)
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
        for k in ("unlock_time", "change_amount", "fee"):
            FakeWallet.desc = good_desc()
            del FakeWallet.desc[0][k]
            self.refused(self.args(), f"no {k}")

    def test_zero_amount_destination(self):
        FakeWallet.desc[0]["recipients"].append({"address": TO, "amount": 0})
        self.refused(self.args(), "not positive")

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

    def test_limits_are_required_arguments(self):
        sys.argv = ["recover_trapped.py", "sign-submit", "--wallet", "w", "--workdir", self.tmp, "--import", self.info,
                    "--txset", self.txset, "--expect-to", TO, "--expect-deposit", DEP]
        with self.assertRaises(SystemExit):
            rt.main()


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=2).result
    print(json.dumps({"tests": r.testsRun, "failures": len(r.failures), "errors": len(r.errors)}))
    sys.exit(0 if r.wasSuccessful() else 1)
