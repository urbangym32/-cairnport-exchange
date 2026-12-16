"""Phase 5 setup on the loopback FCMP++ stack: wait for the Haveno nodes, register the arbitrator with Cairnport's testnet privilege key, check every
running monero-wallet-rpc is the pinned FCMP++ build, fund buyer (alice) and seller (bob) by mining to them, and make
payment accounts (same as Phase 4 setup.py, local)."""
import hashlib, json, os, subprocess
import p5
hv, pb, vey = p5.hv, p5.pb, p5.vey
FCMP_WALLET_RPC = "6e1b7e10da168b77a4d6a90b104f491cd6176c3fb03d34a5d05307ec9152466a"  # tar cairnport-vey-bins 39dc4e43... (Veylorah 56207ef + veylorah-fcmp 0001-0018)


def wallet_rpcs():
    out = subprocess.run("for p in $(pgrep -f '^[^ ]*monero-wallet-rpc '); do echo $p $(tr '\\0' '\\n' < /proc/$p/cmdline | head -1); done",
                         shell=True, capture_output=True, text=True).stdout
    rows = []
    for line in out.strip().splitlines():
        pid, exe = line.split()[:2]
        rows.append({"pid": pid, "exe": exe, "sha256": hashlib.sha256(open(exe, "rb").read()).hexdigest()})
    return rows


def main(fund_blocks=6):
    nodes = {n: hv.Node(n) for n in ("arbitrator", "alice", "bob")}
    for n in nodes.values():
        n.ready()
    hv.log("setup5", "all Haveno nodes initialised on VEY_TESTNET (FCMP++ QA chain)", True, list(nodes))
    try:
        # security pass (SEC-A4 M1): a registration made with an earlier key is not re-registered by Haveno ("ignoring
        # request to re-register"), so drop it first; peers only accept the current Cairnport key
        nodes["arbitrator"].call("disputeagents", "UnregisterDisputeAgent", pb.UnregisterDisputeAgentRequest(dispute_agent_type="arbitrator"))
    except Exception as e:
        hv.log("setup5", "previous arbitrator registration dropped", None, str(e)[:200])
    try:
        nodes["arbitrator"].call("disputeagents", "RegisterDisputeAgent",
                                 pb.RegisterDisputeAgentRequest(dispute_agent_type="arbitrator", registration_key=hv.DEV_PRIV_KEY))
        hv.log("setup5", "arbitrator registered", True)
    except Exception as e:
        hv.log("setup5", "arbitrator registered", None, str(e)[:200])
    rows = wallet_rpcs()
    hv.log("binaries", "every running monero-wallet-rpc is the pinned FCMP++ build", bool(rows) and all(r["sha256"] == FCMP_WALLET_RPC for r in rows), rows, FCMP_WALLET_RPC)
    addrs = {n: nodes[n].address() for n in ("alice", "bob")}
    hv.log("setup5", "Haveno wallet addresses", True, {k: v[:12] for k, v in addrs.items()})
    for n in ("alice", "bob"):
        if int(nodes[n].balances().available_balance) < 100 * hv.ATOMIC:
            vey.mine_blocks(fund_blocks, addrs[n])
    vey.mine_blocks(65, p5.MINER_ADDR)  # coinbase unlock
    hv.wait(lambda: all(int(nodes[n].balances().available_balance) >= 100 * hv.ATOMIC for n in ("alice", "bob")), "funded balances", timeout=900, every=6, mine_each=1)
    hv.log("setup5", "buyer and seller funded and unlocked", True, {n: int(nodes[n].balances().available_balance) / hv.ATOMIC for n in ("alice", "bob")})
    accounts = {}
    for n in ("alice", "bob"):
        existing = nodes[n].call("paymentaccounts", "GetPaymentAccounts", pb.GetPaymentAccountsRequest()).payment_accounts
        acct = existing[0] if existing else nodes[n].call("paymentaccounts", "CreateCryptoCurrencyPaymentAccount", pb.CreateCryptoCurrencyPaymentAccountRequest(
            account_name=f"{n} BTC (test)", currency_code="BTC", address="bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4", trade_instant=False)).payment_account
        accounts[n] = acct.id
    hv.log("setup5", "payment accounts", True, accounts)
    json.dump({"accounts": accounts, "addresses": addrs}, open(os.path.join(p5.HERE, ".setup.json"), "w"))


if __name__ == "__main__":
    main()
