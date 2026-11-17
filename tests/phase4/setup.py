"""Phase 4 setup: wait for the Haveno nodes, register the arbitrator (testnet dev key), fund buyer
(alice) and seller (bob) from the testnet miner, create payment accounts, and record which
monero-wallet-rpc binary every Haveno wallet process is running."""
import json
import os
import sys

import hv

PATCHED_WALLET_RPC = "6a5c5eeeb2cb09db81d1d36f660068dc82dd19c9ef98b7af2728bdf22727563a"  # haveno-monero 0003 (non-dumpable); was ab669d92...c6ce
UNPATCHED_WALLET_RPC = "be970ddc8f4a8d9125428cd1edbee29d0f0241a6fecef76857ec8ab167eeae6f"
STATE = os.path.join(hv.HERE, ".setup.json")


def main(fund_vey=150):
    nodes = {n: hv.Node(n) for n in ("arbitrator", "alice", "bob")}
    for n in nodes.values():
        n.ready()
    hv.log("setup", "all Haveno nodes initialised on VEY_TESTNET", True, list(nodes))

    try:
        nodes["arbitrator"].call("disputeagents", "RegisterDisputeAgent",
                                 hv.pb.RegisterDisputeAgentRequest(dispute_agent_type="arbitrator", registration_key=hv.DEV_PRIV_KEY))
        hv.log("setup", "arbitrator registered", True)
    except Exception as e:  # already registered on a rerun
        hv.log("setup", "arbitrator registered", None, str(e)[:200])

    rows = hv.wallet_rpc_binaries()
    hv.log("binaries", "every running monero-wallet-rpc is the patched build",
           bool(rows) and all(r[2] == PATCHED_WALLET_RPC and (r[3] == r[4] or (r[4] == "na" and int(r[6]) <= int(r[7]))) for r in rows),
           [{"pid": r[0], "exe": r[1], "sha256": r[2], "inode_matches_running": r[3] == r[4] if r[4] != "na" else "unreadable (non-dumpable)",
             "file_unchanged_since_start": int(r[6]) <= int(r[7]) if len(r) > 7 else None} for r in rows],
           PATCHED_WALLET_RPC, note=f"unpatched Phase 2 build would be {UNPATCHED_WALLET_RPC}")

    addrs = {n: nodes[n].address() for n in ("alice", "bob")}
    hv.log("setup", "Haveno wallets use VEY testnet addresses (prefix 121 -> 'M')", all(a.startswith("M") for a in addrs.values()), {k: v[:12] for k, v in addrs.items()})
    for n in ("alice", "bob"):
        if int(nodes[n].balances().balance) < fund_vey * hv.ATOMIC // 2:
            hv.fund(addrs[n], fund_vey, 8)
    hv.mine(11)
    hv.wait(lambda: all(int(nodes[n].balances().available_balance) >= fund_vey * hv.ATOMIC // 2 for n in ("alice", "bob")), "funded balances", timeout=900, every=6, mine_each=1)
    hv.log("setup", "buyer and seller funded and unlocked", True, {n: int(nodes[n].balances().available_balance) / hv.ATOMIC for n in ("alice", "bob")})

    accounts = {}
    for n in ("alice", "bob"):
        existing = nodes[n].call("paymentaccounts", "GetPaymentAccounts", hv.pb.GetPaymentAccountsRequest()).payment_accounts
        acct = existing[0] if existing else nodes[n].call("paymentaccounts", "CreateCryptoCurrencyPaymentAccount", hv.pb.CreateCryptoCurrencyPaymentAccountRequest(
            account_name=f"{n} BTC (test)", currency_code="BTC", address="bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4", trade_instant=False)).payment_account
        accounts[n] = acct.id
    hv.log("setup", "payment accounts", True, accounts)
    json.dump({"accounts": accounts, "addresses": addrs}, open(STATE, "w"))


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:]))
