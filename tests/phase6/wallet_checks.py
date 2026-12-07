"""Phase 6 trading-wallet checks through Haveno's API on the isolated FCMP++ testnet (loopback only): balances and
their parts, receive addresses, sending VEY with the fee shown first, transaction history and confirmation status,
and the wallet seed as a backup. Results go to evidence/phase6/results.jsonl.

Usage: python3 wallet_checks.py"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "phase5"))
import p5  # noqa: E402

hv, pb, vey = p5.hv, p5.pb, p5.vey
hv.RESULTS = os.path.join(p5.REPO, "evidence", "phase6", "results.jsonl")
os.makedirs(os.path.dirname(hv.RESULTS), exist_ok=True)
CASE = "p6-wallet"
ATOMIC = 10 ** 12


def bal(n):
    b = n.call("wallets", "GetBalances", pb.GetBalancesRequest()).balances.xmr
    return {k: int(getattr(b, k)) for k in ("balance", "available_balance", "pending_balance", "reserved_offer_balance", "reserved_trade_balance")}


def main():
    alice, bob = hv.Node("alice"), hv.Node("bob")
    for name, n in (("alice", alice), ("bob", bob)):
        b = bal(n)
        hv.log(CASE, f"{name}: balance parts reported (total, available, pending, reserved for offers, reserved in trades)",
               b["balance"] >= b["available_balance"] and min(b.values()) >= 0, {k: v / ATOMIC for k, v in b.items()})
    # receive addresses
    a1 = bob.call("wallets", "GetXmrNewSubaddress", pb.GetXmrNewSubaddressRequest()).subaddress
    a2 = bob.call("wallets", "GetXmrNewSubaddress", pb.GetXmrNewSubaddressRequest()).subaddress
    prim = bob.call("wallets", "GetXmrPrimaryAddress", pb.GetXmrPrimaryAddressRequest()).primary_address
    hv.log(CASE, "receive: each request gives a new subaddress, distinct from the primary address",
           a1 != a2 and prim not in (a1, a2) and all(x.startswith("M") for x in (a1, a2, prim)), {"primary": prim[:12] + "…", "new": [a1[:12] + "…", a2[:12] + "…"]})
    # send: create shows the fee before anything is relayed
    before_b = bal(bob)
    amt = int(0.5 * ATOMIC)
    tx = alice.call("wallets", "CreateXmrTx", pb.CreateXmrTxRequest(destinations=[pb.XmrDestination(address=a1, amount=str(amt))])).tx
    hv.log(CASE, "send: the transaction is created with its fee shown before it is relayed", bool(tx.hash) and int(tx.fee) > 0,
           {"hash": tx.hash, "fee": int(tx.fee) / ATOMIC, "amount": amt / ATOMIC})
    time.sleep(3)
    pool = vey.other("http://127.0.0.1:38081", "get_transaction_pool", {}).get("transactions") or []
    hv.log(CASE, "send: nothing reaches the network before relay", all(t.get("id_hash") != tx.hash for t in pool), None)
    h = alice.call("wallets", "RelayXmrTxs", pb.RelayXmrTxsRequest(metadatas=[tx.metadata])).hashes[0]
    facts = p5.fcmp_facts(h)
    hv.log(CASE, "send: the relayed transaction is FCMP++", p5.is_fcmp(facts), {"tx": h, **facts})
    # history and confirmation status
    def bob_sees():
        return [t for t in bob.call("wallets", "GetXmrTxs", pb.GetXmrTxsRequest()).txs if t.hash == h]
    hv.wait(lambda: bool(bob_sees()), "receiver sees the incoming tx", timeout=300, every=5, mine_each=0)
    t = bob_sees()[0]
    hv.log(CASE, "history: the receiver lists the incoming transfer, unconfirmed and locked at first",
           not t.is_confirmed and t.is_locked and int(t.incoming_transfers[0].amount) == amt,
           {"confirmed": t.is_confirmed, "locked": t.is_locked, "amount": int(t.incoming_transfers[0].amount) / ATOMIC})
    pend = bal(bob)
    hv.log(CASE, "balance: the incoming amount shows as pending, not available", pend["pending_balance"] >= before_b["pending_balance"] + amt,
           {k: v / ATOMIC for k, v in pend.items()})
    sent = [x for x in alice.call("wallets", "GetXmrTxs", pb.GetXmrTxsRequest()).txs if x.hash == h]
    hv.log(CASE, "history: the sender lists the outgoing transfer with destination, amount and fee",
           bool(sent) and sent[0].outgoing_transfer.destinations[0].address == a1 and int(sent[0].fee) > 0,
           {"amount": int(sent[0].outgoing_transfer.amount) / ATOMIC if sent else None, "fee": int(sent[0].fee) / ATOMIC if sent else None})
    hv.mine(12)
    hv.wait(lambda: not bob_sees()[0].is_locked, "incoming unlocks", timeout=900, every=10, mine_each=1)
    t = bob_sees()[0]
    after = bal(bob)
    hv.log(CASE, "confirmation status: confirmed and unlocked after the unlock window; available balance includes it",
           t.is_confirmed and not t.is_locked and after["available_balance"] >= before_b["available_balance"] + amt,
           {"height": t.height, "available": after["available_balance"] / ATOMIC})
    # backup: the wallet seed is available to the account owner (the API requires the account to be open)
    seed = bob.call("wallets", "GetXmrSeed", pb.GetXmrSeedRequest()).seed
    hv.log(CASE, "backup: the trading wallet's recovery phrase is available to its owner (not printed here)", len(seed.split()) >= 16,
           {"words": len(seed.split())})


if __name__ == "__main__":
    main()
