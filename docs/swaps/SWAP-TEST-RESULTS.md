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

## Round 4: live operator price (patch 0007), 2026-12-08

| Test | Result |
|---|---|
| `get_fixed_price` on first start | PASS: config price 10000 sat, sequence 0 |
| `set_fixed_price` with price 0, price over 1 BTC, a bad hash, or sequence not higher | PASS: all refused (-32602) |
| `set_fixed_price` 12000 sat, sequence 1 | PASS: `get_current_quote` shows 12000 at once; file written with mode 0600 |
| Replay of sequence 1 | PASS: refused |
| Seller restart | PASS: still 12000, sequence 1 (the persisted file beats the config) |
| Buyer with the old `--max-price 0.0001` | PASS: refused ("above --max-price") |
| Buyer with `--max-price 0.00013` (swap 7a7e03b7) | PASS: VEY redeemed at rate 0.00012 |
| Unit tests: swap-feed (49) | PASS |

## Round 5: BTC <-> XMR build, reviews S4-S7 fixes, 2026-12-08

Private test chains: Bitcoin regtest + official Monero v0.18.4.6 (built from source, commit dbcc7d21)
in regtest mode, and the private VEY FCMP++ testnet. Builds: eigenwallet patches 0001-0012 (VEY) and
0001-0012 + eigenwallet-xmr 0001-0004 (XMR).

### BTC <-> XMR (final build)

| Test | Result |
|---|---|
| S1 happy path | PASS: XMR redeemed |
| S2 buyer vanishes, returns after cancel | PASS: BTC refunded; seller published its XMR refund |
| S3 buyer vanishes past punish | PASS: seller punished, then cooperative XMR redeem for the buyer |
| S4 seller crashes after BTC lock | PASS: XMR redeemed after restart |
| S5 seller offline after BTC lock | PASS: BTC refunded |
| Price limit (seller above `--max-price`) | PASS: refused |
| A1 short lock (too little XMR) | PASS: lock refused, BTC refunded |
| A2 lock to the seller's own address | PASS: lock refused, BTC refunded |
| A3 fake transaction id as proof | PASS: BTC refunded |
| A4 extra deposit to the shared address | PASS: XMR redeemed (extra output ignored) |
| A5 time-locked lock (unlock_time 3,000,000, mined at height 766, tx d282f4e8…) | PASS: buyer refused it ("hash-checked lock transaction lacks the expected unlocked output"), BTC refunded |

A5 needed two test-only Monero builds: official monero-wallet-rpc 0.18.4 cannot make a time-locked
transfer, and official monerod refuses to relay one (pool rule, not consensus). The test monerod skips
that pool rule to stand in for a seller who mines or bribes a miner. On a normal Monero node the
attack cannot even be published; the buyer's own check is the second line of defence.

### BTC <-> VEY regression (final build)

| Test | Result |
|---|---|
| S1 happy path | PASS: VEY redeemed |
| S2 buyer vanishes, returns after cancel | PASS: BTC refunded; seller published its VEY refund |
| S3 buyer vanishes past punish | PASS: punished, then cooperative VEY redeem |
| S4 seller crash after BTC lock | PASS: VEY redeemed |
| S5 seller offline after BTC lock | PASS: BTC refunded |
| Price limit | PASS: refused |
| A1 short lock, A2 own address, A3 fake txid | PASS: lock refused, BTC refunded |
| A5 time-locked lock | PASS: the VEY wallet refuses to build it ("cannot have non-zero unlock time"; VEY consensus rejects it too); seller gave the buyer an early BTC refund |
| A4 extra deposit | PASS: VEY redeemed |

### Two-step XMR -> BTC -> VEY route (`swap/e2e-route/xmr-to-vey.sh`)

| Step | Result |
|---|---|
| User's temporary XMR seller, funded with 0.5 XMR | PASS |
| `set_external_bitcoin_redeem_address` = the deposit address of the user's VEY buyer | PASS |
| Leg 1: liquidity bot buys the user's XMR (swap ea749e44, 0.001988 BTC at 0.004 BTC/XMR) | PASS: XMR redeemed by the bot; the BTC went straight to the VEY buyer |
| Leg 2: user's VEY buyer buys VEY from the Cairnport VEY seller (swap d9bfa807, 0.0001 BTC/VEY) | PASS: VEY redeemed to the user's address |
| User never held BTC in an outside wallet | PASS |

### Fixes since round 4
- Time-locked lock refused (S4 critical). The final rule (S7-1) decides amount and timelock on the
  daemon's transaction re-hashed against the txid, so a lying Monero node cannot fake either; the
  wallet's own view must also agree.
- VEY build: `buy-vey` and `resume` require `--monero-node-address` (your own VEY node), because
  FCMP++ transactions cannot be re-hashed in the engine yet. VEY consensus rejects unlock_time.
- Separate data folders per build with a CAIRNPORT_CHAIN marker; a non-empty folder without a marker
  is refused.
- Regtest shortcuts only on a debug build, with CAIRNPORT_SWAP_REGTEST=1, against a daemon that
  reports nettype fakechain.
- monero-oxide pinned (Cargo.toml + Cargo.lock), seed RPC flag must be exactly "1", event file opened
  with O_NOFOLLOW, price file fsync + validation, price sequence may rise by at most 1,000,000 per change.

### Still open
- VEY: a hash-checked VEY lock check (until then the buyer must use their own VEY node).
- S1 F9 (stored redeem/refund tx after a deep reorg), Linux only, no outside audit.
- S7-2/S7-3/S7-4 (low/info): new daemon client per check, more unit tests, self-signed https node
  fails safe with a refund.
