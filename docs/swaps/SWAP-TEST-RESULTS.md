# BTC <-> VEY atomic swap tests (private test chains)

Chains: Bitcoin regtest (bitcoind 28.1 + electrs) and a private VEY FCMP++ testnet (Veylorah 806e8a8 +
Cairnport patches 0001-0009, QA forks v17=120 / v18=140). Seller = Cairnport swap service (eigenwallet
engine ported to VEY, fixed operator price 0.0001 BTC/VEY). Buyer = `swap buy-vey --seller ... --max-price ...`.

## Round 2: fixed build (engine commits 78268d8 + 2dea41c), 2026-12-07/08

| # | Scenario | Expected | Result |
|---|----------|----------|--------|
| 1 | Normal swap | buyer gets VEY, seller gets BTC | PASS (twice, incl. a7066af7) |
| 2 | Buyer vanishes after VEY lock, returns after cancel time | BTC back to buyer, VEY back to seller | PASS (66381aca; seller VEY refund published) |
| 3 | Buyer vanishes past punish time | seller takes BTC, buyer still gets VEY with seller's help | PASS (74865684) |
| 4 | Seller killed right after buyer's BTC lock | seller restarts and finishes | PASS |
| 5 | Seller offline for good after buyer's BTC lock | buyer cancels and refunds alone | PASS |
| P | Seller's price above buyer's --max-price | buyer refuses, no BTC locked | PASS |
| A1 | Cheating seller locks 1 unit short | buyer refuses, refunds BTC | PASS |
| A2 | Cheating seller locks to its own address | buyer refuses, refunds BTC | PASS |
| A3 | Cheating seller sends a fake transaction id | buyer refuses, refunds BTC | PASS |
| A4 | Seller sends an extra 0.5 VEY to the shared address after locking (review S1 F1 freeze attack) | buyer still redeems exactly the lock output | PASS (extra tx ecd28eda...) |

Security checks also confirmed on the running processes: every wallet-rpc requires login (unauthenticated
call -> HTTP 401), login file deleted after start, seed and database 0600, no wallet-rpc left behind after
a killed buyer (parent-death signal), leftover scratch folders removed at start.

## Round 1: first build (before reviews)
Scenarios 1-5 and A1-A3 all passed; found and fixed the crash-leftover wallet lock.

## Bugs found by testing and fixed
- Wallet process left by a crash kept the wallet locked (round 1).
- Seller stopped answering price requests at times (quote computation could hang): reserve proofs
  removed (Carrot reserve proofs are unverified and kept the wallet busy) and a 45 s quote timeout added.
- Intermittent wallet login failure (epee keeps login nonces per connection): client answers a fresh challenge.

## Still open (see reviews)
- A stored redeem/refund transaction cannot be rebuilt after a deep (10+ block) reorg (S1 F9).
- Linux only (port-ownership and process checks use /proc).
- Debug-build stack size (RUST_MIN_STACK) to re-check on release builds.
- No outside audit of Veylorah's FCMP++ itself.

## Round 3: Cairnport naming and app API (patch 0006), 2026-12-08

| Test | Result |
|---|---|
| Happy path with renamed binaries and the new `/cairnport/vey/btc/*` protocol names (swap 8a63dc57) | PASS: VEY redeemed |
| Seller RPC bound to `0.0.0.0` | PASS: refused at start ("must be a loopback address") |
| Seller RPC: `check_connection`, `monero_balance` with the correct password | PASS |
| Seller RPC with a wrong password | PASS: HTTP 401 |
| Seller RPC: `bitcoin_seed`, `monero_seed` | PASS: refused with -32601 (disabled) |
| Buyer progress feed (`CAIRNPORT_EVENTS_FILE`) on a full swap | PASS: 45 events, mode 0600, `WaitingForBtcDeposit` through `XmrRedeemed` and `Released` |
| Unit tests: swap-asb (21), swap cli::command (8) | PASS |

Patch 0006 renames things and adds the event file and the RPC limits. It does not change swap logic or the checks on the seller's lock. Attack tests A1–A4 were not re-run on it.
