"""Phase 2: create disposable wallets, mine, fund participants, and run the
explicit maturity and decoy checks. Prints a JSON summary (no secrets)."""
import json
import os
import sys
sys.path.insert(0, "/tests")
import vey

COINBASE_UNLOCK = 60          # CRYPTONOTE_MINED_MONEY_UNLOCK_WINDOW
SPENDABLE_AGE = 10            # CRYPTONOTE_DEFAULT_TX_SPENDABLE_AGE
RING_SIZE = 16
MIN_SPENDABLE_RCT = 1000      # conservative floor; the dry-run transfer is the real test
FUND = {"buyer": 200, "seller": 200, "arbitrator": 50}   # VEY each
log = []


def note(msg):
    print(msg, flush=True)
    log.append(msg)


def ensure_wallet(name):
    try:
        vey.use(name, "main")
    except vey.RpcError:
        vey.create(name, "main")
    return vey.w(name, "get_address")["address"]


addrs = {n: ensure_wallet(n) for n in vey.WALLETS}
for n, a in addrs.items():
    note(f"{n} primary address prefix={a[:4]} len={len(a)}")

SKIP_FUND = os.environ.get("SKIP_FUND") == "1"   # re-check only, no new transfers

# 1. Mine until the miner has unlocked coinbase funds for all transfers.
needed = sum(FUND.values()) * vey.ATOMIC
batch = 0
while not SKIP_FUND:
    vey.w("miner", "refresh")
    bal = vey.w("miner", "get_balance")
    note(f"height={vey.height()} miner balance={vey.vey(bal['balance'])} unlocked={vey.vey(bal['unlocked_balance'])}")
    if bal["unlocked_balance"] >= needed * 1.2:
        break
    batch += 1
    if batch > 20:
        sys.exit("FAIL: miner never accumulated enough unlocked funds")
    vey.mine_blocks(COINBASE_UNLOCK + 20 if batch == 1 else 40, addrs["miner"])

# 2. Fund participants (several outputs each so tests can run in parallel).
for n, amt in ({} if SKIP_FUND else FUND).items():
    parts = 5
    dests = [{"address": addrs[n], "amount": amt * vey.ATOMIC // parts}] * parts
    r = vey.w("miner", "transfer", {"destinations": dests, "priority": 0})
    note(f"funded {n} {amt} VEY in {parts} outputs tx={r['tx_hash']} fee={vey.vey(r['fee'])}")

# 3. Mine past spendable age, then check each explicit gate.
if not SKIP_FUND:
    vey.mine_blocks(SPENDABLE_AGE + 2, addrs["miner"])
h = vey.height()
dist = vey.daemon("get_output_distribution", {"amounts": [0], "from_height": 0, "cumulative": True, "binary": False})
d = dist["distributions"][0]
cum = d["distribution"]
start = d["start_height"]
spendable_idx = h - SPENDABLE_AGE - start
spendable_rct = cum[spendable_idx] if 0 <= spendable_idx < len(cum) else 0
checks = {}
checks[f"spendable RCT outputs >= {MIN_SPENDABLE_RCT} (actual {spendable_rct})"] = spendable_rct >= MIN_SPENDABLE_RCT

for n in ("buyer", "seller", "arbitrator", "miner"):
    vey.use(n, "main")
    vey.w(n, "refresh")
    bal = vey.w(n, "get_balance")
    want = FUND.get(n, 1) * vey.ATOMIC * 0.99
    checks[f"{n} unlocked {vey.vey(bal['unlocked_balance'])} >= {vey.vey(int(want))}"] = bal["unlocked_balance"] >= want
    # ring-size-16 transfer built but NOT relayed: proves decoy selection works for this wallet
    try:
        r = vey.w(n, "transfer", {"destinations": [{"address": addrs["miner"], "amount": vey.ATOMIC}],
                                  "ring_size": RING_SIZE, "do_not_relay": True, "get_tx_metadata": False})
        checks[f"{n} ring-16 dry-run transfer builds (fee {vey.vey(r['fee'])})"] = True
    except vey.RpcError as e:
        checks[f"{n} ring-16 dry-run transfer builds ({e})"] = False

vey.use("miner", "main")
inc = vey.w("miner", "incoming_transfers", {"transfer_type": "available"}).get("transfers", [])
mature_cb = [t for t in inc if h - t.get("block_height", h) >= COINBASE_UNLOCK]
checks[f"miner has coinbase outputs with >= {COINBASE_UNLOCK} confirmations ({len(mature_cb)})"] = len(mature_cb) > 0

ok = all(checks.values())
for k, v in checks.items():
    note(f"{'PASS' if v else 'FAIL'}  {k}")
print(json.dumps({"height": h, "pass": ok, "checks": checks}, indent=1))
sys.exit(0 if ok else 1)
