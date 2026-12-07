# Phase 4 fee review (Haveno 0022-0033, monero-java 0002)

Isolated VEY testnet only. All numbers below are measured on the testnet
(`evidence/phase4/results.jsonl`, case `s15-fee-review`, run ids ending
`-fee0024`, `-fee0025`, `-fee0026`, `-fee0027`, and for the review fixes `-fee0029`,
`-fee0028b`, `-fee0028c`, and for the second review `-fee0029r`, `-fee0029s`, `-fee0029t`; for the third review case
`s16-review-9507ffa`, run ids `p4-s16-*-fee0030*`). Failed runs are kept and listed at the end. 1 VEY = 10^12 atomic units.

## Review of f6b3f44: findings and status (Haveno 0033 = `82430d1`, `tools/recover_trapped.py`)

Targeted regressions first, then one full suite on the final build (results in `docs/PHASE4-RESULTS.md`, runs
`*-final0033`). Final jars: daemon `a1b44f87…`, seednode `c15aa335…` (`build/haveno/HAVENO-BUILDS.txt`). Guard checks
41/41 and hook checks 15/15 on the final jar. Case `s19-review-f6b3f44` (`tests/phase4/s19_review_f6b3f44.py`), case
`s18-multisig-tamper`, `tests/phase4/tool_identity_check.py`, `tests/phase4/check_test_hooks.sh`. The agency-agents Code
Reviewer and AppSec Engineer reviewed the first cut and then, read-only, the final tool and 0033 including every change
made after their first review: `evidence/phase4/review-f6b3f44/`.

**Fixed (tested)**

| # | Asked for | Change | Regression test (run id) | Result |
| --- | --- | --- | --- | --- |
| 1 | Relay accepted by the daemon but an error returned: keep the signed spend, retry that identical transaction, no automatic replacement on a timeout | 0033: the signed hex is saved with the record (fsync, atomic rename, directory fsync) before relaying; a relay error keeps `SWEEP_SENT` and notes it; a spend no daemon has, with the input still unspent, is re-broadcast from the saved hex; a transport error or timeout retries the same hex. Only a reply flagged invalid twice builds a replacement (old hashes stay followed; at most 3 spends per input, then stop for the operator) | `p4-s19-lost-fee0033b` (accepted, response lost: same spend released). `p4-s19-restart-fee0033c` (and Haveno killed, spend flushed from both pools: after restart the identical spend, same hash, was broadcast again and released). `p4-s19-delayed-fee0033c` (spend only on another node while Haveno's node fails every re-broadcast: identical spend retried, no replacement; after the partition healed it was mined there and released). One spend ever signed in each | PASS |
| 2 | Test hooks out of production builds, or a network restriction flags cannot override; test mainnet cannot activate them | 0033 `CairnportTestHooks`: the only reader of `cairnport.test.*`. A hook works only on the VEY_TESTNET allow-list **and** after the connected daemon reported TESTNET; a MAINNET report turns hooks off for good. No flag changes either condition. Not compiled out | `check_test_hooks.sh` on the final jar: every hook ignored on XMR_MAINNET, STAGENET, LOCAL, with a MAINNET or STAGENET daemon, MAINNET then testnet, or no daemon; works on VEY_TESTNET + TESTNET; "IGNORED" logged; source scan finds no other reader: 15/15 | PASS |
| 3 | Verify in the pinned VEY wallet source that multisig signing checks the transaction against what `describe_transfer` shows; tampering tests | Source (vendor/veylorah-core, not patched): loading a set reproduces output keys and amounts, requires unlock 0 and a consistent fee; `sign_multisig_tx` rebuilds the transaction from the construction data (`tx_builder_ringct_t::init`, reconstruction) which `describe_transfer` reads. Tool: no payment id, standard extra fields each at most once, inputs must be the late deposit's outputs | `s18` (`p4_s18_tamper_b`, `_d`, `_f`): tampered transaction (vout, fee, unlock, extra) refused at load or signed as the untampered transaction; tampered construction data (destination, amount, unlock, change) refused; the signed tampered set paid exactly the described 1 VEY on chain. **Finding:** a second payment-id nonce added to the construction data is shown by `describe_transfer` but dropped by signing (`set_tx_extra` keeps the first nonce). Funds unaffected; the tool now refuses duplicate extra fields (unit test) and `_f` passes | PASS, with the finding |
| 4 | Local RPC identity: listener owned by the spawned process; explain and test how an unrelated listener is excluded before the password is sent | Tool: nothing is sent until the child is alive, has logged that it listens (after its bind), and the kernel shows exactly one 127.0.0.1-reachable listener of our uid; when the child's fd table is readable (root) the listener's inode must be the child's socket. Rechecked before `open_wallet` and before `close`. Explanation in `docs/TRAPPED-RECOVERY.md` | `tool_identity_check.py` on the final tool: normal user 8/8 (impostor before start, SO_REUSEPORT, 0.0.0.0, child died and impostor took the port, two listeners, not started, control; IPv6 skipped, no IPv6 in the container), root 3/3 (wrong pid, other uid, control); 0 bytes reached any impostor. Login checks pass | PASS (process proven as root; as a normal user, uid) |
| 5 | Recovery-record durability; retry wallet updates after a failed save | Record saved with fsync, atomic move and directory fsync; a failed save marks memory stale, refuses further writes and reloads; a spend whose record could not be saved is not broadcast. A failed wallet update (reserved outputs + save) is remembered and retried every step until saved | `p4-s19-durable-fee0033b`: save before broadcast failed once and the first two wallet saves failed: that spend never reached a daemon, state reloaded, the next step recorded and broadcast one spend, wallet update retried and saved, RELEASED, same state after a restart | PASS |
| 6 | Reviewers check the final tool, including later changes | Second read-only pass on the final tool and 0033 | Both: no blocker, no path that loses funds, fit for continued isolated-testnet piloting, not mainnet | done |

Earlier regressions on the final build: `p4-s17-halt-fee0033b` PASS; `p4-s17-depth-fail-fee0033c` (see PHASE4-RESULTS);
TRAPPED recovery with the final tool `p4-s16-recovery-seller-reorg-fee0033c` PASS.

**Failed rows kept (this round)**

- `p4-s19-lost` on the first 0033 build (chain55, no rows): the test trade's deposit was refused as a double spend
  because a harness flush had left a wallet's spent flags wrong; repaired with `fix_spent_flags.py`; harness only.
- `p4_s18_tamper_b`/`_c` cd-extra FAIL: the tamper helper saved with `save_multisig_tx`, which rewrites the
  construction data's extra, so the tamper never took effect. `_d` with a raw save: FAIL that is the finding above.
- `p4-s19-restart-fee0033b` FAIL: the spend was mined before Haveno was killed (the test mined while waiting); the
  test now holds the recovery and stops mining. `p4-s19-delayed-fee0033b` FAIL: recovery steps run once per block and
  only node B mined, so Haveno never looked while the spend was hidden; the test now mines 2 blocks on node A too.
- `p4-s16-recovery-seller-reorg-fee0033b` FAIL: the new source check compared the whole 64-byte ctkey from
  `describe_transfer` to the deposit's 32-byte output keys and refused a correct set. Fixed (first 32 bytes).
- `p4-s17-depth-fail-fee0033b` FAIL: not released at depth 6 of 40 and back to `SWEEP_SENT`, as required, but the
  shallow depth was caught by the release-time check instead of the retry's check, and the test required the second
  wording. Criterion widened to accept either 0032 check.

**Remaining limitations (not fixed)**

- Test hooks are gated, not compiled out; the daemon's network type is self-reported; the source scan matches only
  literal hook names. Other `cairnport.*` settings (confirmation counts, fee caps, deposit-fee approval) are not
  network-gated and can weaken safety if set (AppSec N5). Mainnet stays on hold.
- Identity as a normal user is proven by uid, not by process; a same-uid process is not excluded (no login challenge
  on the same connection, no pinned TLS). The tool still accepts Haveno's default wallet password.
- Untested live: replacement after two invalid rejections, the 3-spends-per-input stop, resubmit from `RELEASED` or
  `SWEEP_CONFIRMED`; a permanent non-invalid rejection (fee too low) retries forever with only a log line.
- When the relayed hash differs from the planned one, the planned hex is filed under the relayed hash (no fund risk;
  both spend the same key image). The invalid-rejection counter is in memory only.
- The recovery state file uses the default umask; a failed save can leave a `.tmp` file holding signed hex (no keys).
- No downgrade from 0033, and 0033's first cut wrote keys the final build cannot read (no such file on this testnet).
- s18 does not tamper with sources, subaddress indices or tx keys; the policy does not bound dummy outputs or ring size.
- Everything listed under "Remaining limitations" below still applies (settlement under congestion, TRAPPED needs
  the arbitrator and an operator, reorgs deeper than 100 blocks after `FINAL`, `UNECONOMIC` untested).

**Status after the Phase 4 closure (Haveno 0035-0036).** Each item above is now fixed or in the backlog. The details are in `evidence/phase4/closure/FINDINGS-CHECKLIST.md` and `BACKLOG.md`.
- **Settings and hooks.** Settings can only be tightened off VEY_TESTNET, and never before Config exists (B8). Hooks are scanned in the jar bytecode and constant pool (B10). Compiling the hooks out is K4, before mainnet.
- **Recovery tool.** There is no default password, and the password file must be 0600 (B9). A same-uid listener is K7.
- **Invalid rejections.** The replacement after two invalid rejections and the 3-spends stop are tested live (T1). A non-invalid rejection now backs off from 60 s to 6 h, and the attention note starts at the 5th rejection (B5).
- **Relayed hash.** The planned hex stays under the planned hash, and recovery stops for operator review (B6). Counters are persisted (B5).
- **Files.** Files are 0600, and the `.tmp` file is deleted when a save fails (B4).
- **No downgrade.** This is documented in TESTNET.md (D6).
- **s18 and the policy.** s18 now tampers with sources (T2). The policy requires `ring_size == 16` and `dummy_outputs <= 1` (B9).
- **Remaining.** `UNECONOMIC` is tested (T11). Settlement under congestion, TRAPPED and deep reorgs are K10, K9 and K11.

## Review of 8972622: findings and status (Haveno 0032 = `d8db85e`, `tools/recover_trapped.py`)

Targeted regression tests only (as asked): case `s17-review-8972622` (`tests/phase4/s17_review_8972622.py`), the mocked
policy test `tests/test_recover_trapped.py`, and one live TRAPPED recovery with the hardened tool. Guard checks 41/41 on
0032 (`evidence/review-fixes/haveno-guard-checks-run20-fee0032.txt`). A review-only pass by the agency-agents Code
Reviewer and AppSec Engineer on the fixes is in `evidence/phase4/review-8972622/AGENT-REVIEWS.md`.

| # | Finding | Fix | Regression test (run id) | Result |
| --- | --- | --- | --- | --- |
| 1 | Release too early after a reorg: SWEEP_CONFIRMED did not recheck depth; a failed release then a reorg, and the retry still released | 0032: the watch block sends SWEEP_CONFIRMED back to SWEEP_SENT when the spend's depth is below the requirement; the release step re-reads every spend's depth from the daemon right before releasing | `p4-s17-depth-slow-fee0032`: release step held, reorg, spend mined again at depth 5 of 40: "spend depth is 5 at release time (reorg); not released", back to SWEEP_SENT. `p4-s17-depth-fail-fee0032`: release attempt fails (injected), reorg, spend at depth 7: the retry logs "spend depth fell to 7 (reorg) before release; not released". In both, RELEASED only at 40+ (238 and 253 blocks, late because the test hook holds every release attempt for 7 minutes), never while shallow | PASS |
| 2 | TRAPPED tool signs without a fee ceiling, minimum amount or unlock-time check | `sign-submit` requires `--max-fee` (above 0, at most 0.05 VEY) and `--min-amount` (above 0, not below the late deposit minus the fee ceiling). It signs only one transaction paying only the trader's address, with positive amounts, the fee within the ceiling, the amount at least the minimum, no unlock time, no change, amount plus fee equal to the whole unlocked escrow balance, which must equal the late deposit's incoming amount in this escrow; the deposit needs 10+ confirmations; missing fields are refused | `tests/test_recover_trapped.py`: 17/17 (each condition refused before `sign_multisig` is called). The same test on the 8972622 tool: 7 of 10 original cases fail (`evidence/phase4/review-8972622/tool-policy-test-before-fix-8972622.txt`). Live: `p4-s16-recovery-seller-reorg-fee0032`: TRAPPED, the tool (with limits) paid 1.0078214 VEY (fee 0.0016786) to the trader in `7936ae83…`, confirmed, unlocked, balance up by exactly that | PASS |
| 3 | Crash between broadcasting the recovery spend and saving its hash | 0032: the spend's hash is saved (fsync, atomic rename) before it is relayed; a recorded spend that never reached the daemon is found gone with the input unspent and spent again | `p4-s17-halt-fee0032`: JVM halted right after the broadcast (test hook): the saved record already held SWEEP_SENT with that hash; after the restart recovery followed the same spend to RELEASED, one spend, no "not a recorded spend" stop | PASS |
| 4 | Tool's wallet-rpc without authentication | Random login per run in a 0600 config file (deleted once wallet-rpc started), digest authentication; work directory must be this user's, 0700; before the wallet password is sent the tool checks its own wallet-rpc is running, the listener on the port is this user's, and an unauthenticated request gets 401 | `p4-s17-toolauth-fee0032b` (in the container, on a copy of an escrow wallet): no login 401, wrong password 401, with the login it answers; no `--disable-rpc-login` and no password on the command line; no config file left. First run (`-fee0032`, FAIL kept): with the login the tool never got an answer, because epee keeps the digest nonce per connection and urllib retries on a new one; fixed by answering the challenge on the same connection | PASS |

Open after this round (also in the agent reviews): if the relay call fails although the daemon accepted the spend,
recovery can spend again with a new hash; if the first spend is the one mined, recovery waits in `SWEEP_SENT` (no loss,
inputs stay reserved; AppSec M1). The test hooks are in production code and must be removed or disabled before any
mainnet build (AppSec L4). Also open from the agent reviews: when the relayed hash differs from the planned one the record is saved once more (nit); no wallet save after a demotion to `SWEEP_SENT`; no fsync of the directory after the rename. Not verified here: that wallet2's `sign_multisig` checks the transaction against what
`describe_transfer` showed.

## Review of 9507ffa: items and status (Haveno 0030 = `c9c9832`, 0031 = `7be11fe`)

Fixes are in Haveno 0030 (`patches/haveno/0030-*.patch`, commit `c9c9832` on the Haveno branch), Haveno 0031
(`7be11fe`, the settlement status's fee rate, found by the item 6 run) and in `tools/recover_trapped.py`; tests are
`tests/phase4/s16_review_9507ffa.py`, run ids `p4-s16-*-fee0030*` and `p4-s16-mixedload-fee0031` in
`evidence/phase4/results.jsonl`. Limitations are listed separately under each item and at the end.

| # | Item | Fix (commit) | Expected | Observed (run id) | Limitation |
| --- | --- | --- | --- | --- | --- |
| 1 | Recovery for TRAPPED funds | 0030: one-sided escrow wallets are never deleted on any node; `tools/recover_trapped.py` + `docs/TRAPPED-RECOVERY.md` | trader and arbitrator pay the late deposit out of the 2-of-3 escrow to the trader, minus the network fee | `reorg-fee0030` and `seller-reorg-fee0030b`: late deposit mined after a reorg, `TRAPPED`, escrow wallets kept, tool paid 0.9716688 / 0.9718225 VEY (fee 0.0018312 / 0.0016775) to the trader; confirmed, unlocked, balance up by exactly that (PASS). First run: kept-wallet flag missed a deposit mined after the payout (FAIL kept, fixed) | needs the arbitrator; third-key path and two late deposits in one escrow not built; operator procedure, no UI |
| 2 | Reorgs during recovery | 0030: the spend is watched every block until 100 blocks deep (`FINAL`); an orphaned spend sends the state back to `SWEEP_SENT`/`PENDING` and reserves the inputs again; a mined deposit gives `TRAPPED` | after `RELEASED`: deposit mined in the new chain gives `TRAPPED`; at `SWEEP_CONFIRMED`: state goes back, never released until a spend is buried on the new chain | after `RELEASED` (`seller-reorg-fee0030b`): `TRAPPED`, note "state before: RELEASED" (PASS). At `SWEEP_CONFIRMED` (`buyer-reorgconf-fee0030d`): states seen `SWEEP_CONFIRMED` x3 then `PENDING` ("spend ... is gone and input ... is unspent"), new spend `fd229752…` mined on the new chain, `RELEASED` only after 10+ confirmations (PASS). Two earlier runs FAIL kept (test design) | a reorg deeper than 100 blocks after `FINAL` is not handled; steps run only on new blocks |
| 3 | Payout no-revert guard | 0029 guard, plus 0030 test hook `forgetPayoutInWallet` (trade wallet rescanned from scratch) | payout gone from both pools and the wallets; Haveno reaches its revert path; the guard keeps the state; only the identical signed payout is re-broadcast and confirms | `payoutguard-fee0030e`: payout `3cdf3058…` flushed from both pools, trade wallet rescanned ("wallet lists it: 0"), guard logged "not reverting state or building a replacement", seller killed and restarted while missing, states stayed `PAYOUT_PUBLISHED`, same hash confirmed, escrow spent only by it, amounts as agreed (PASS). Earlier runs: guard not reached in the window (FAIL kept), two harness/environment FAILs | a real 3-day pool expiry was not run; the eviction is simulated with `flush_txpool` |
| 4 | Recovered funds spendable | test hook `recoverySpendTo` (runs only for trades whose recovery started in that run) | every recovered output is sent to a separate disposable wallet, received, confirmed, unlocked | `seller-spend-fee0030b`: 7.7092504 VEY received in `e6094928…`, 12 confirmations, unlocked. `buyer-spend-fee0030b`: 27.8812753 VEY in `5f96cbff…`, 16 confirmations, unlocked (PASS). First run: hook also emptied older test trades (FAIL kept, fixed) | Haveno's cached balance lagged by minutes (FAIL rows kept, correction rows PASS) |
| 5 | Recovery-fee approval and limits | 0030: dry-run fee check against min(0.05 VEY, 2% of the input); above it `FEE_APPROVAL_NEEDED` until `Trades.ApproveRecoveryFee`; input not larger than its fee: `UNECONOMIC` | nothing spent above the limit; a too-small approval is refused; an approval at or above the fee lets it proceed | `seller-feelimit-fee0030` (limit lowered to 0.01%): fee 0.0018372 over limit 0.000747, waits, inputs reserved; approval 0.0009186 refused; approval 0.0036744 spent with fee 0.0018372, `RELEASED` (PASS) | `UNECONOMIC` not reached in tests (deposit inputs ~1 VEY) |
| 6 | Sustained congestion, mixed fee rates | 0030: `settlement_status` in `GetCairnportStatus`: "Awaiting confirmation: ..." with the payout's fee rate, how much pool weight pays more, blocks at the median block weight, "No settlement time can be given" | agreed amounts and approval limits unchanged; status shows the reason, no deadline | `mixedload-fee0031` (0031): pool mixed tiers 1-2 while funding; quote tier 2, deposit fees 0.0030734 each within approvals of 0.015367 and the default limits; then tiers 1-3 with a growing backlog. Payout `692b5c25…` at 1,100,000 per weight unit showed "Awaiting confirmation" with 54 then 129 higher-rate pool txs (1.2 then 3.0 blocks) and "No settlement time can be given"; it confirmed about 2 minutes later with the agreed amounts (PASS). First 0030 run: the status showed a rate of 0 and counted every pool tx as ahead (real bug, FAIL kept, fixed in 0031) | no fee raising; a payout waits as long as higher-paying traffic lasts |
| 7 | Transaction-state wording | docs: section 5 and section 7 table | | done (section 7) | |
| 8 | "Equal fees are first come, first served" | checked against `tx_pool.h` `txCompare` and `fill_block_template`; claim removed | | not guaranteed: order is per node, by fee per weight, then that node's receive time in seconds (reset when a stem tx is fluffed), then hash; templates skip transactions that do not fit (section 7) | |

## Review of e29ead7: findings and status

| # | Finding | Change (Haveno 0029) | Result |
| --- | --- | --- | --- |
| 1 | Delayed rebroadcast of the dropped deposit could trap funds; release trusted one daemon | Release only after every input of the dropped deposit is spent back to the trader's own wallet and the spends are buried 10+ blocks. Pool absence and time are never treated as cancellation. A mined deposit gives `TRAPPED`, nothing released (section 4) | Separate node (node B) kept the signed deposit and broadcast it after recovery: refused as a double spend, never mined (seller-only and buyer-only, PASS). Broadcast before the recovery's spend and mined: `TRAPPED`, never released (PASS) |
| 2 | Release flag set before the rescan; a failed rescan was never retried | Persisted per-trade states; a state only advances when its step succeeds, failures retried on the next block or poll (section 4) | Daemon stopped 125 s at the release step: failure logged, still pending, released after the daemon returned, no Haveno restart (PASS). Haveno killed and restarted mid-recovery: resumed, no second spend (PASS). Found on the way: `rescan_spent` refused without a trusted daemon, so the first 0029 build never released (fail-closed; FAIL kept; fixed) |
| 3 | Spendability not proven | The released outputs are spent by the recovery's own transactions; the test checks each one's key images against the deposit's inputs, its confirmations and the balance | Seller-only and buyer-only, plus outage and restart runs: key images and transaction hashes recorded, 11-59 confirmations (PASS) |
| 4 | Wording | PR description: "25-32 VEY" exception removed; under default limits a top-tier deposit is refused at every trade size; refund needs a dispute and the arbitrator's ruling, only the other party's release is automatic | docs |
| 5 | Congestion settlement | Kept open. Evicted payout re-broadcast as the identical signed transaction; Haveno's revert to building a replacement payout is skipped while the signed payout is held; amounts never changed (section 5) | Eviction from both pools, short and 6 blocks: same hash confirmed with the agreed amounts, no revert (PASS; one test-assumption FAIL kept). Settlement under prolonged congestion: **open** |

## Review of 76f4c40: findings and status

| # | Finding | Change (Haveno 0028) | Result |
| --- | --- | --- | --- |
| 1 | Buyer funds not released after a one-sided refund without close and restart | (Superseded by 0029, see the table above.) Once the payout confirms, a trader whose own deposit is in neither the chain nor the pool releases its deposit inputs by itself (section 4) | Seller-only and buyer-only refunds, twice each (the last on the final build): the other party's balance, available balance and reservations equal to before the trade with no close or restart (PASS) |
| 2 | Relay fee check skipped or partial when the arbitrator's in-memory record is missing | Fee and weight rebuilt from the deposit txs held unrelayed in the arbitrator's pool, compared with the verified fee saved with the trade; anything missing or different stops the trade with nothing relayed (section 3) | Rebuilt check logged for both deposits on every relay. With the maker's or the taker's saved fee removed (test hook), the arbitrator stopped before relaying and no funds moved (PASS, final build). An arbitrator restart between the two requests: Haveno removes the unfunded trade on startup, so the trade stops with nothing relayed (PASS; first run FAIL kept) |
| 3 | An earlier approval survives a later request without approval | Approvals carry role and time, expire, are used once, are revoked by an unapproved request, by a fee refusal (taker) and by cancelling the offer (section 3) | Final build: unapproved retries refused (also after a restart), approvals used once, maker expiry and cancel work (all PASS). Found and fixed on the way: a taker's failed attempt used up the maker's approval (FAIL kept) |
| 4 | Larger-trade explanation wrong | Corrected: under the defaults a top-tier deposit is refused at every trade size; the congestion runs used raised limits (section 6) | docs |
| - | Publishing a payout is not settlement | Stated in section 5 and in the limitations; not fixed: payouts are not fee-raised and wait out top-tier congestion | open |

## 1. What "top fee rate" means

The VEY daemon's `get_fee_estimate` returns one fee rate per wallet2 priority tier, in
atomic units per byte of transaction weight. On this testnet:

| Tier | wallet2 name | Rate (atomic/byte) | VEY per kB of weight |
| --- | --- | --- | --- |
| 1 | unimportant (Haveno's default when blocks are not full) | 1,200,000 | 0.0012 |
| 2 | normal | 4,500,000 | 0.0045 |
| 3 | elevated | 18,000,000 | 0.018 |
| 4 | priority ("top fee rate") | 230,000,000 | 0.23 |

The top tier is about 190 times tier 1. A transaction's fee is its rate times its weight.
Weight is larger than the byte size for transactions with more than two outputs (the
bulletproof "clawback"): a deposit with 1 input and 3 outputs is 1,655 bytes but
2,116 weight units; with 2 inputs it is 2,336 bytes and 2,795 weight units.

0022 used the top tier whenever the pool held a block of transactions. 0023 replaced
that rule: a deposit now uses the **lowest tier whose rate beats the "clearing rate"**,
the fee per byte of the transaction at one block's depth when the pool is sorted by fee
per byte. Only when nothing beats the clearing rate (every pending transaction already
pays the top tier, as in the s8a load) does it use the top tier. Equal rates are **not**
guaranteed to be mined in arrival order (section 7). With less than one block pending (0025: measured against
the median block weight, 300,000), it uses the default tier.

### Measured trades

| Run | Trade amount | Each security deposit (agreed = in escrow) | Deposit tx (inputs, bytes, weight) | Tier, rate | Deposit fee | Fee as % of own deposit |
| --- | --- | --- | --- | --- | --- | --- |
| no load, quote-fee0024 | 6.91 | 1.0365 | seller 1 in, 1,655 B, 2,115 w; buyer 1 in, 1,656 B, 2,116 w | 1, 1.2M | 0.002538 / 0.0025392 | 0.24% |
| load cooperative, load-fee0026 | 7.23 | 1.0845 | both 1 in, ~1,657 B, ~2,117 w | 4, 230M | 0.48668 / 0.48737 | 44.9% |
| load arbitrated, load-fee0026 | 7.27 | 1.0905 | seller 1 in, 2,114 w; buyer 2 in, 2,336 B, 2,796 w | 4, 230M | 0.48622 / 0.64308 | 44.6% / 59.0% |
| load restart, load-fee0026 | 7.29 | 1.0935 | seller 1 in, 2,117 w; buyer 2 in, 2,335 B, 2,795 w | 4, 230M | 0.48691 / 0.64285 | 44.5% / 58.8% |
| s8a final0022b (0022, before the review) | 6.87 | 1.03 (escrow got 0.54) | 1 in, ~2,117 w | 4, 230M | 0.48691 each | 47% |

So the concern was right: at the top tier a deposit costs about 0.49 VEY (one input)
to 0.64 VEY (two inputs), around half of a 1.08 VEY security deposit at this trade size.

## 2. Who pays the deposit fee

**Before this review (Haveno as shipped, and 0022):** the deposit fee was deducted from the
depositor's own security deposit inside escrow (`setSubtractFeeFrom(0)`; escrow received
`trade amount + security deposit - fee`). In s8a final0022b the seller's deposit in escrow
was 0.5385 VEY instead of 1.03. The trade amount was not touched, and the payout was
"agreed terms minus own fee", but the agreed security deposit was not intact.

**Since 0023:** the depositor's wallet pays the fee **on top** of the agreed amount. Escrow
receives exactly `trade amount + agreed security deposit` (seller) or `agreed security
deposit` (buyer). The arbitrator verifies that exact amount. Checked on every trade in
s15 (row "escrow holds the agreed security deposits", PASS on all 12 trades, including the
three under load). `-Dcairnport.depositFeeOnTop=false` restores the old behaviour.

**Payout fee:** unchanged. It is split equally between buyer and seller, so each recipient
gets exactly `agreed amount - own half of the payout fee` (`payout_check`, PASS on every
completed trade). The payout fee is about 0.0027 VEY without load and 0.0102 VEY under
load (Haveno's default priority picks tier 2 when blocks are full). It is capped at
0.05 VEY by `-Dcairnport.maxPayoutFee`.

## 3. Fee quote, approval and limits (0023, 0026)

- **Quote:** gRPC `Trades.GetDepositFeeQuote(amount, as_seller, security_deposit_pct)`. It returns the
  tier, the rate, the clearing rate, the pool backlog, and a **dry-run fee and weight**.
  The dry run builds the deposit-shaped transaction from the user's own spendable inputs,
  without relaying or freezing anything. It also returns the configured limit. (0026: the first
  quote used a fixed 2,200-weight estimate, and a seller whose wallet needed 7,562 weight was
  refused; FAIL kept.)
- **Approval:** `TakeOfferRequest.approved_max_deposit_fee` and
  `PostOfferRequest.approved_max_deposit_fee` hold the ceiling the user approved after
  seeing the quote. With `-Dcairnport.requireDepositFeeApproval=true` (default), a deposit with
  no approval is refused.
- **Approval rules (0028, review of 76f4c40).** Before 0028 an approval was kept per offer
  with no expiry, and a request without an approval left an earlier one in place, so a retry
  could reuse earlier consent. Now:

  | Event | Taker approval | Maker approval |
  | --- | --- | --- |
  | Set | by each `TakeOffer` request; it replaces any earlier one | by `PostOffer` for that offer |
  | Request without approval (absent or 0) | **revokes** any earlier approval for the offer | the offer has none |
  | Expiry | `-Dcairnport.takerApprovalTtlSec`, default 600 s | `-Dcairnport.makerApprovalTtlSec`, default 24 h |
  | Deposit created within the limit | consumed (used once) | kept until the deposit is committed |
  | Deposit committed (relayed by the arbitrator) | - | consumed (used once) |
  | Attempt fails before the deposits are relayed | the next request sets or revokes it | kept (the deposit was never committed, so the consent was not used) |
  | Deposit refused by a fee limit | revoked; a retry needs a new approval | unchanged (the fee was above it, so it was not used) |
  | Offer cancelled | - | revoked |
  | Restart | kept with its creation time, so expiry still applies; approvals saved before 0028 (no role or time) are dropped | same |

  Measured on the final 0028 build (`p4-s15-approval-fee0028c`, all PASS):

  | Case | Result |
  | --- | --- |
  | a. Take approved at 1 atomic unit, refused by the fee limit; retry without approval | refused ("exceeds the limit"), approval revoked; retry refused ("needs the user's approval") |
  | b. Approved take fails (arbitrator offline); retry without approval | approval stored with role and time; retry refused and the stored approval revoked |
  | c. As b, with a taker restart in between; then a fresh approval | approval still stored after the restart; unapproved retry refused; fresh approval takes the offer, the taker's approval is used up, the maker's approval is used up when its deposit is committed; payout amounts exact |
  | d. Maker approval lifetime set to 60 s, take after 90 s | stopped before the maker's deposit; maker logs the expiry |
  | e. Maker cancels the offer | its approval is removed |

- **Limits:** a deposit is created only if its **actual** fee is at or below
  `min(approval, -Dcairnport.maxDepositFee [default 0.05 VEY], -Dcairnport.maxDepositFeePct
  [default 2%] x trade amount)`.
- **Pause:** if the fee is over the limit, the deposit is never sent to the arbitrator.
  Its inputs are released, the trade stops with a message showing the fee and the limit,
  and the offer stays open. The user can re-quote, raise the approval or the limits, and
  take again. Haveno has no "paused trade" object; the trade simply was never committed.
  Measured: no approval (refused), approval below the fee (refused), and the default limits
  under load (0.487 VEY > 0.05 VEY, refused). In each case the buyer's balance and
  reservations were unchanged and the offer was still open (all PASS). After the user raised
  the limits to 1 VEY and 20% and approved each quote plus 25%, three trades funded under load.
- **Relay-time re-check:** the arbitrator relays both deposits together. Right before relaying,
  it re-reads the pool. If either deposit would now sit below the clearing rate (and is not
  at the top tier), neither is relayed and the trade stops (0023).
  **Fixed in 0028 (review of 76f4c40):** 0023 read each deposit's fee and weight from an in-memory
  map. After an arbitrator restart between the two deposit requests, a missing maker record
  skipped the check, and a missing taker record left that deposit out. Since 0028 the
  arbitrator first submits both deposits to its daemon without relaying them. It then reads each
  deposit's fee and weight from the transaction in its pool and compares the fee with the fee it
  verified and saved for that depositor (saved with the trade, so it survives a restart). If either
  deposit is missing from the pool, has no fee or weight, has no saved fee, or the fees differ,
  both are flushed and nothing is relayed. The clearing rate is computed without the two deposits.

  Measured: every relay in the review runs logged both rebuilt records (4 of 4 lines in the fee0029
  runs). With `-Dcairnport.test.dropDepositFeeRecord=maker` or `=taker` on the arbitrator, the take
  failed with "no verified fee recorded for the maker (taker) deposit ... neither deposit was
  relayed"; the taker's funds were unchanged and the maker's offer was open again with its funds
  (`p4-s15-droprecord-*-fee0028b` and `-fee0028c`, PASS). An arbitrator restart while the taker held
  its deposit request (`p4-s15-arbrestart-fee0029b`): on startup Haveno removed the arbitrator's
  unfunded trade, the taker's late request was refused, nothing was relayed and no funds moved (PASS).

## 4. One deposit committed, the other not

Haveno submits both deposits to the arbitrator's daemon without relaying them, and then
relays them together. If either submit fails, both are flushed. So a fee rise before that
point cannot leave one deposit committed. Each trader also re-publishes its own deposit
for redundancy. A one-sided escrow can still arise after relay, for example if one deposit
is double-spent before it confirms or is dropped from every pool.

Recovery (0027): Haveno already lets a trader open a dispute when one deposit has unlocked
and the other is missing. Haveno's standard ruling, however, pays the trade amount plus the
winner's deposit to the winner, and the loser's deposit back to the loser, even when the
loser's deposit never reached escrow. That over-allocates, and the arbitrator's payout is
refused (s15 oneside-fee0026, FAIL kept; no funds moved). With 0027, when only the winner
funded the escrow, the whole escrow balance returns to that party, which pays the payout
fee. Nothing is left locked, and the party whose deposit never committed loses nothing.

Measured on 0027 (`p4-s15-oneside-fee0027b`; the arbitrator and the taker ran with the test
flag `-Dcairnport.test.relayOnlyMakerDeposit=true`, so only the seller's deposit was relayed):

- Only the seller's deposit was on chain, and the buyer's never existed (PASS).
- The seller, who funded the escrow alone, opened a dispute once its wallet saw its deposit
  unlocked (PASS).
- The arbitrator ruled for the seller. The seller received 8.0366688 VEY, which is the escrow
  of 8.0385 VEY minus the 0.0018312 payout fee. The buyer received 0 (PASS).
- The same 0027 arbitrator also refunded the stuck one-sided trade from the fee0026 run:
  8.0136688 of 8.0155 VEY (PASS).
- The buyer's never-relayed deposit was still counted by its wallet right after the refund
  (FAIL row kept). After the buyer closed the trade and its node restarted, its balance and
  reservations were exactly as before the trade (PASS). Release without that restart was not shown.

**0028 (review of 76f4c40): automatic release. Superseded by 0029, see below: it was unsafe.** The cause of that FAIL: the trade stays
open on the side whose deposit never committed (Haveno keeps it until the user closes it), and an
open trade's deposit inputs stay frozen and counted as reserved. Since 0028, once the payout is
confirmed, each trader checks its own deposit against the daemon. If the deposit is neither in
the chain nor in the pool, the payout cannot depend on it, so its inputs are no longer reserved:
Haveno thaws them, re-checks the wallet's spent flags against the daemon, saves the wallet and
updates the balance. This runs on every new block and wallet poll, with no close or restart.

Measured on 0028 with both cases (test flag `-Dcairnport.test.relayOnlyDeposit=maker|taker` on all
three nodes; the party whose deposit is dropped also skips its own re-publish):

| Run | Committed | Refund | Other party's funds without close or restart |
| --- | --- | --- | --- |
| `p4-s15-oneside-seller-fee0029` | seller only (maker, 6.61 VEY trade) | seller 7.5996652 of 7.6015 escrow, minus 0.0018348 payout fee; buyer 0 (PASS) | buyer's balance, available balance and reservations equal to before the trade by the time the refund unlocked; release logged (PASS) |
| `p4-s15-oneside-buyer-fee0029` | buyer only (taker, 6.63 VEY trade) | buyer 0.992664 of 0.9945 escrow, minus 0.001836 payout fee; seller 0 (PASS) | seller's balance, available balance and reservations equal to before the trade by the time the refund unlocked; release logged (PASS) |

| `p4-s15-oneside-seller-fee0028c` (final build) | seller only (6.21 VEY trade) | seller 7.1396688 of 7.1415 escrow, minus 0.0018312 payout fee; buyer 0 (PASS) | buyer's funds as before the trade; release logged (PASS) |
| `p4-s15-oneside-buyer-fee0028c` (final build) | buyer only (6.23 VEY trade) | buyer 0.93267 of 0.9345 escrow, minus 0.00183 payout fee; seller 0 (PASS) | seller's funds as before the trade; release logged (PASS) |

In all four runs the trade of the party without a committed deposit stayed open
(`ARBITRATOR_PUBLISHED_DEPOSIT_TXS`, payout `PAYOUT_UNLOCKED`) while its funds were already free.

**Who decides what.** The refund of the committed party is not automatic. It needs a dispute
opened by that party and a ruling by the arbitrator, who signs the payout (the runs above).
What is automatic is the other side: the party whose deposit never committed gets its own,
uncommitted inputs back without a dispute, a close or a restart (0029, below).

**Why 0028 was unsafe (review of e29ead7).** 0028 freed the inputs once the connected daemon had
the deposit in neither its chain nor its pool. That proves nothing: another node, or the
counterparty, may still hold the signed deposit and broadcast it later. Its inputs were still
unspent, so the deposit stayed valid. If it is mined after the refund, it pays into an escrow
that has already been paid out, and those funds are trapped in the multisig. 0028 also set its
"released" flag before `rescanSpent` ran and swallowed a rescan error, so a failed rescan was
never retried.

**0029: release by spending the inputs.** Pool absence or elapsed time is no longer treated as
cancellation. A deposit cannot be mined while one of its inputs is spent by another transaction
in the chain; that holds only as long as that spend stays in the chain (a reorg can remove it, see
0030 below). So, once the payout is confirmed and the trader's own deposit is in neither the
chain nor the pool, Haveno spends each input of that deposit back to the trader's own primary
address (one sweep per key image) and waits until every sweep is buried by at least
max(10, the trade's required confirmations) blocks. Only then does it re-check the spent state,
save the wallet and report the funds as released. The re-check uses `rescan_spent` where the
daemon allows it. Haveno's wallet-rpc does not treat its daemon as trusted, and `rescan_spent`
then refuses (found in the first 0029 run, FAIL kept), so the wallet is synced and the release is
proven from both sides: the daemon reports every deposit key image as spent on chain, the wallet
marks each of those outputs as spent, and each recorded sweep is a confirmed wallet transaction. The steps are persisted per trade in
`cairnport-deposit-recovery.properties`, so a restart resumes where it stopped:

| State | Meaning | Next step |
| --- | --- | --- |
| `PENDING` | deposit missing, inputs still reserved | sweep each input (re-checks the deposit is still absent first) |
| `SWEEP_SENT` | sweeps relayed, hashes saved | wait for the confirmations; a sweep that vanished while its input is still unspent is sent again |
| `SWEEP_CONFIRMED` | the old deposit is now invalid (its inputs are spent) | re-check spent state on daemon and wallet, save, update balance |
| `RELEASED` | funds free and spendable | none |
| `TRAPPED` | the old deposit was mined before a sweep won | nothing is released; the funds are in the multisig (limitation) |

A failed step (daemon down, rescan error) changes nothing in the state and is tried again on the
next block or wallet poll, with no restart. Reservations are dropped only from `SWEEP_SENT` on,
when the inputs are already being spent by the sweep. If an input turns out to be spent by an
unknown transaction, the step stops and logs it rather than guessing. The sweep pays the normal
network fee, so the released amount is the deposit inputs minus the sweep fees.

Measured on 0029 (runs `-fee0029r`; test flag `-Dcairnport.test.relayOnlyDeposit` on all three
nodes; node B keeps a copy of the dropped deposit with `do_not_relay`, standing in for another
node that retained it):

| Run | Case | Result |
| --- | --- | --- |
| `p4-s15-recovery-seller-normal-fee0029s` | seller-only escrow (6.01 VEY trade); buyer recovers | refund to seller 6.9096652 of 6.9115 VEY by dispute and ruling. Buyer's 2 deposit inputs (key images `54b08bb4…`, `1dc690ad…`, read from node B's copy) spent by sweeps `bd7f6476…` (height 29728) and `893ea60a…` (29717), each with exactly that one key image, 17 and 28 confirmations. Not released while unburied; then RELEASED with no close or restart. Buyer's balance = before minus 0.0036672 VEY of sweep fees, reservations unchanged. Node B's copy broadcast afterwards: node A refused it as a double spend, never mined (all PASS) |
| `p4-s15-recovery-buyer-normal-fee0029s` | buyer-only escrow (6.03 VEY); seller recovers | refund 0.9026676 VEY to buyer. Seller's input `809ba51f…` spent by sweep `0eb1e6ec…` (height 29985, 16 confirmations, one key image). RELEASED; seller's balance = before minus 0.00183 VEY; old deposit refused as a double spend after recovery (all PASS) |
| `p4-s15-recovery-seller-race-fee0029t` | node B broadcasts the kept deposit during the recovery's sweep hold, and it is mined | recovery `TRAPPED`, no sweeps, nothing released; still `TRAPPED` 12 blocks later (all PASS) |
| `p4-s15-recovery-buyer-outage-fee0029t` | node A (the daemon Haveno uses) stopped for 125 s at the release step | step failed and logged, state stayed `SWEEP_CONFIRMED`; after node A came back, RELEASED with no Haveno restart. Sweeps `f1afbe98…`, `d6b88938…` spend key images `eb0697e4…`, `b07d7859…` (59 confirmations); balance = before minus 0.0036636 VEY (all PASS) |
| `p4-s15-recovery-seller-restart-fee0029s` | buyer's Haveno killed and restarted at `SWEEP_SENT` | resumed from the saved state with the same sweep (`ea3dcdbd…` for key image `f10034a4…`, 11 confirmations), no second spend, RELEASED (all PASS) |

The full key images and transaction hashes are in `evidence/phase4/results.jsonl` (check "confirmed
transactions spend exactly the released outputs"). The sweeps are the transactions that spend the
formerly reserved outputs: each was built by the wallet, relayed, mined and buried. The recovered
funds are now in the sweeps' outputs and count in the available balance. (0029 did not spend those
new outputs further; 0030 does, see below.)

The build that first ran these tests (`-fee0029r`) stopped at `SWEEP_CONFIRMED` for good: its release
step called `rescan_spent`, which the wallet-rpc refuses without a trusted daemon ("This command
requires a trusted daemon"), on every retry. It failed closed (nothing released). The final build
proves the spent state from daemon and wallet instead (above); on its first start, the trade stuck
in that run (`shxaH`) was released by itself.


**0030 (review of 9507ffa): one spend, a fee limit, and watching for reorgs.** Changes to the 0029
recovery:

- **One input is enough.** A transaction is invalid while any one of its inputs is spent elsewhere,
  so 0030 spends only the deposit's largest input back to the trader's own address. The other inputs
  stay reserved until that spend has the required confirmations, and are then released without any
  spend (no fee).
- **Who pays and who approves the recovery fee.** The spend pays the normal network fee out of the
  trader's own input. Haveno first builds it without relaying and sends it only if the fee is within
  min(`-Dcairnport.maxRecoveryFee`, default 0.05 VEY; `-Dcairnport.maxRecoveryFeePct`, default 2% of the
  spent input). The node operator sets these limits; above them the trader approves a ceiling for that
  trade with `Trades.ApproveRecoveryFee`. Until then the state is `FEE_APPROVAL_NEEDED`: nothing is
  spent, the old deposit stays valid and the inputs stay reserved. If even the largest input is not
  larger than its own spend fee, the state is `UNECONOMIC` and nothing can be done by spending; the
  inputs stay reserved (not reached in tests; deposits here are about 1 VEY and the fee about 0.0018).
- **Watching after release.** `RELEASED` is no longer the end. On every block Haveno checks that the
  spend is still in the chain at the required depth. If a reorg removes it (back in the pool, or
  gone), the state goes back to `SWEEP_SENT` (or `PENDING`, to spend again) and the unspent inputs are
  reserved again. If the late deposit is mined instead, the state is `TRAPPED`. Watching stops at
  `FINAL`, when the spend is 100 blocks deep (`-Dcairnport.recoveryFinalDepth`).
- **TRAPPED is recoverable.** The escrow wallet of a one-sided trade is kept on every node, and the
  trader and the arbitrator can pay the late deposit back with `tools/recover_trapped.py`
  (`docs/TRAPPED-RECOVERY.md`).
- **Status.** `Trades.GetCairnportStatus` returns the recovery state and note, the approved fee, and
  whether the escrow wallet is kept.

Measured on 0030 (case `s16-review-9507ffa`):

| Run | Case | Result |
| --- | --- | --- |
| `p4-s16-recovery-seller-spend-fee0030b`, `-buyer-spend-fee0030b` | normal recovery while node B holds the signed deposit unrelayed | one spend of one input (`c42ff26d…`, `7800d2cc…`), 18 / 22 confirmations, `RELEASED`; recovered outputs sent to a disposable wallet, received, confirmed and unlocked; the kept deposit broadcast afterwards is refused as a double spend and never mined (PASS) |
| `p4-s16-recovery-seller-feelimit-fee0030` | fee limit 0.01% of the input | `FEE_APPROVAL_NEEDED`, inputs reserved; approval below the fee refused; approval of twice the fee: spend `0298cc71…` paid 0.0018372, `RELEASED` (PASS) |
| `p4-s16-recovery-seller-reorg-fee0030b` | partition; spend `29db9803…` buried on node A and `RELEASED`; node B's longer chain with the late deposit at 35781 replaces it | `TRAPPED` (state before: `RELEASED`); escrow wallets kept on the loser and the arbitrator; `recover_trapped.py` paid 0.9718225 VEY (fee 0.0016775) in `2c5e704d…` at 35843; loser's balance up by exactly that (PASS) |
| `p4-s16-recovery-buyer-reorgconf-fee0030d` | partition; spend `ccd5e311…` buried on node A, recovery held at `SWEEP_CONFIRMED`; node B's longer chain without the spend replaces it; the orphaned spend is kept out of new blocks | `PENDING` ("gone ... unspent; spending again"), inputs reserved again, never `RELEASED` meanwhile; new spend `fd229752…` mined on the new chain; `RELEASED` after 10+ confirmations (PASS) |


## 5. Payouts under sustained congestion (s15 load-fee0026)

Load: top-tier self-transfers keep every block full (13 of 13 loaded, 1,727 sends).
Three trades funded under that load, and each deposit unlocked. Then, with the load still running:

| Payout | Published | Recipient amounts | Confirmed during 15 more minutes of load | After load stopped |
| --- | --- | --- | --- | --- |
| Cooperative | yes, no dispute | buyer 8.309424, seller 1.079424 = agreed minus 0.005076 each (PASS) | no | unlocked (PASS) |
| Arbitrated (buyer wins) | yes | buyer 8.35541275, seller 1.08541275 = ruling minus 0.00508725 each (PASS) | no | unlocked (PASS) |
| Seller killed and restarted after payment sent | yes, no dispute | buyer 8.37841725, seller 1.08841725 (PASS) | no | unlocked (PASS) |

**Publishing a payout is not settlement.** None of the three payouts confirmed while the load
ran (15 minutes observed). Until a payout confirms (and unlocks after 10 blocks), the trade is
not settled: the escrow outputs are still unspent on chain, the payout that would spend them waits
in the pool, and the recipients cannot spend anything yet. A pending payout has not moved the funds
out of escrow, irrevocably or otherwise. Under a longer top-tier load the payout would wait for as long as the load
lasts. All three confirmed and unlocked only after the load stopped. In Haveno's trade state this
is `PAYOUT_PUBLISHED`, which comes before `PAYOUT_CONFIRMED` and `PAYOUT_UNLOCKED`; only the
last one means the recipients have their money.

Funding source: the payout fee comes out of escrow, split equally. The deposit fees were
paid on top by each depositor (section 2). Payouts pay Haveno's default fee (tier 2 under
load, about 0.0102 VEY), so they wait behind top-tier traffic. They are signed and published;
the escrow outputs stay unspent on chain until a payout is mined. They are not raised to the top tier,
because that would cost about 0.5 VEY out of the recipients' amounts and exceed the 0.05 VEY
payout cap.

**Prolonged congestion, eviction and re-broadcast (0029, review of e29ead7).** What happens to a
published payout if the congestion lasts:

1. While it waits, the payout sits in the pools. The escrow outputs are not spent on chain until it
   is mined. Nothing else can spend them without two of the three signatures (buyer, seller,
   arbitrator).
2. A transaction is dropped from a node's pool after 3 days (`CRYPTONOTE_MEMPOOL_TX_LIVETIME`), when
   the pool exceeds its size limit (lowest fee per weight first, 648 MB by default), or if the node
   restarts without its pool or flushes it. Eviction does not invalidate the signed payout: it stays
   valid and can be broadcast again as long as the escrow outputs are unspent.
3. 0029: on each new block and wallet poll, every party that holds the signed payout checks the
   daemon. If the payout is in neither the chain nor the pool, it submits the **identical signed
   transaction** again and checks that the daemon returns the same hash. It never signs a new one.
4. Unchanged Haveno would, after 3 blocks without the payout, revert the trade to
   `PAYOUT_UNPUBLISHED`, and the seller would send a new payment-received message, so a second payout
   with a new fee would be built and signed. That payout would conflict with the first (both spend
   the escrow) and could pay different amounts. 0029 skips that revert whenever the trade holds the
   signed payout: the state stays `PAYOUT_PUBLISHED` and the identical payout is re-broadcast.
5. The recipient amounts are those agreed at signing. Nothing reduces them, and no fee is raised.
   Under congestion that lasts longer than the pool lifetime, the payout keeps being re-broadcast
   and keeps waiting.

Measured on 0029:

| Run | Case | Result |
| --- | --- | --- |
| `p4-s15-payoutevict-fee0029s` | cooperative payout `db72c78f…` removed from both nodes' pools (`flush_txpool`), one block mined without it | re-broadcast by Haveno as the same hash, confirmed; recipient amounts as agreed (buyer 6.864141, seller 0.894141 VEY, each minus 0.001359 fee share); no state revert (all PASS) |
| `p4-s15-payoutevict-long-fee0029s` | payout `a9cea54f…` removed, re-broadcast held for 6 blocks (test hook) | absent from height 30138 for at least 6 blocks, longer than Haveno's 3-block revert window; then re-broadcast by the seller as the same hash, mined at 30151; agreed amounts; neither trader's state left `PAYOUT_PUBLISHED`/`PAYOUT_UNLOCKED`; no revert, no replacement (PASS). One FAIL row kept: the test assumed one block per mining call and checked too late; correction row recorded |

In these 0029 runs Haveno never entered its revert path: the trade wallets kept listing the payout as
their own pending transaction, so the no-revert guard (item 4 above) was not exercised.

**0030: the guard exercised** (`p4-s16-payoutguard-fee0030e`). The payout `3cdf3058…` was flushed from
both pools at height 36732, and a test hook (`-Dcairnport.test.forgetPayoutInWallet`) rescanned the
trade wallet from scratch so it no longer listed the payout ("wallet lists it: 0"); Haveno kept the
signed payout. Re-broadcast was held for 40 blocks. Haveno reached its revert path and the guard logged
"unseen since height 36738; not reverting state or building a replacement". The seller was killed and
restarted while the payout was missing. Both traders stayed at `PAYOUT_PUBLISHED`; after the hold the
seller re-broadcast the identical transaction, which confirmed; the escrow's key images were spent only
by it, and the recipient amounts were as agreed (buyer 7.6692581, seller 0.9992581 VEY, each after a
0.0012419 fee share). All PASS. The first attempt (`-fee0030`) confirmed the identical payout but the
guard was never reached inside its 6-block window (FAIL kept; window raised to 40 blocks).

**Mixed fee rates (s16, review of 9507ffa item 6).** `p4-s16-mixedload-fee0031`: while the trade was
funded the pool held tier 1 and 2 traffic that blocks could carry; the quote picked tier 2 and both
deposits (0.0030734 VEY each) stayed within the traders' approvals and the default limits. Before
payment was confirmed the load was raised to tiers 1-3 with a backlog growing each block. The payout
(`692b5c25…`, Haveno's default fee, 1,100,000 per weight unit) was published and `GetCairnportStatus`
returned "Awaiting confirmation: ... 54 (then 129) pool transaction(s) with 370,866 (885,939) weight pay
a higher rate ... about 1.2 (3.0) block(s) ... No settlement time can be given". It confirmed about two
minutes later, during the load, with the agreed recipient amounts. The status names the reason and no
deadline; how long a payout waits depends on how long higher-paying traffic lasts, which this run does
not bound. The first run (`-fee0030d`) showed a rate of 0 and overstated the queue; fixed in 0031.
Earlier runs with heavier load (`-fee0030c`) show the other outcome: when the clearing rate needs the top
tier, a new deposit is refused by the cap whatever the trader approves, and nothing is committed.

**Settlement under congestion stays open.** A published payout is not a confirmed settlement. 0029
only keeps the agreed payout alive; it does not make it confirm sooner. A payout at Haveno's
default fee confirms only when top-tier traffic leaves room, and there is no time bound on that.

## 6. Small trades and a minimum trade size (s15 small-fee0026, no load)

| Trade | Security deposits | Maker + taker fee | Deposit fees (buyer / seller) | Payout fee | Miner fees % of amount | All fees % |
| --- | --- | --- | --- | --- | --- | --- |
| 0.10 | 0.1 / 0.1 | - | 0.0033528 quoted for the buyer | - | refused: above 2% (0.002) | - |
| 0.26 | 0.1 / 0.1 | 0.00169 | 0.0033528 / 0.002532 | 0.0027132 | 3.31% | 3.96% |
| 0.51 | 0.1 / 0.1 | 0.003315 | 0.0033516 / 0.0025356 | 0.0027084 | 1.69% | 2.34% |
| 1.01 | 0.1515 / 0.1515 | 0.006565 | 0.003354 / 0.0033516 | 0.0027144 | 0.93% | 1.58% |
| 2.01 | 0.3015 / 0.3015 | 0.013065 | 0.002538 / 0.0033564 | 0.002712 | 0.43% | 1.08% |
| 5.01 | 0.7515 / 0.7515 | 0.032565 | 0.0033528 / 0.0033552 | 0.0027108 | 0.19% | 0.84% |

Miner fees are close to a fixed 0.009 VEY per trade without load (two deposits and one
payout). Under top-tier load they are about 0.97-1.29 VEY per trade (two deposits at 0.49-0.64
each, plus the payout).

**Proposed minimum trade size:** **1 VEY**. At 1 VEY, miner fees are under 1% and all fees
under 1.6% without load. The minimum is a recommendation and is not yet enforced in the code.

**Correction (review of 76f4c40).** An earlier version of this section said that a top-tier
deposit passes the default limits for trades of about 25-32 VEY or more. That was wrong. The
default limit is the **lower** of 0.05 VEY and 2% of the trade amount, so it is never above
0.05 VEY. A top-tier deposit fee of 0.49-0.64 VEY is therefore refused at **every** trade size
under the default settings. A larger trade only raises the 2% part, not the 0.05 VEY cap.

| Setting | Limit for a deposit | Top-tier deposit (0.49-0.64 VEY) |
| --- | --- | --- |
| Defaults (`maxDepositFee` 0.05 VEY, `maxDepositFeePct` 2%) | 2% of the amount below 2.5 VEY, 0.05 VEY above | refused at every trade size; the trade stops before funds are committed |
| Raised for the s15 congestion tests (`maxDepositFee` 1 VEY, `maxDepositFeePct` 20%, approval = quote x 1.25) | 20% of the amount below 5 VEY, 1 VEY above | allowed from about 2.5-3.2 VEY of trade amount |

So, in normal operation (defaults), trading pauses during top-tier congestion. The s15 load
runs that funded trades under congestion used the raised settings above, which an operator
would have to set and each user would have to approve. They show the mechanics under load, not
the default behaviour.
Haveno's own minimum is 0.05 VEY, and its minimum security deposit is 0.1 VEY.

## 7. Transaction states, and what they do not mean (review of 9507ffa)

| State | What it means | What it does not mean |
| --- | --- | --- |
| Signed, not broadcast | a valid transaction exists; whoever holds it can broadcast it | that it will never be broadcast |
| In a pool (pending) | that node will consider it for its block templates | that the inputs are spent: the escrow (or deposit inputs) are still unspent on chain, and a conflicting transaction can still be mined first |
| Evicted / not in any pool we can see | no node we ask has it right now | that it is invalid: a signed transaction stays valid while its inputs are unspent, and anyone holding it can broadcast it again |
| Mined, N confirmations | its inputs are spent in the current chain | that this is permanent: a reorg deeper than N removes it, and a conflicting transaction (for example the old deposit) can be mined in its place |
| Conflicting spend mined | the other transaction cannot be mined in this chain | permanence: the conflicting spend can itself be undone by a deep enough reorg |

So: a pending payout has not moved funds out of escrow; pool eviction does not cancel a payout or a
deposit; confirmations make a reversal less likely but never impossible. 0030 watches the recovery
spend until it is buried 100 blocks (`-Dcairnport.recoveryFinalDepth`), not forever; a reorg deeper
than that is not handled.

**Ordering of equal fee rates (item 8).** Earlier text said transactions at the same rate are mined
first come, first served. Checked against VEY's block template code
(`vendor/veylorah-core/src/cryptonote_core/tx_pool.h` `txCompare`, `tx_pool.cpp`
`fill_block_template`): a node sorts its pool by fee per weight unit (a `double`, highest first),
then by the time **that node** received the transaction (whole seconds), then by transaction hash.
Its template then skips any transaction that would exceed the block weight limit or lower the
block reward, and continues with later ones. So:

- the order is per node: another node, or a miner with its own software, may have received the
  transactions in a different order or may select differently;
- within the same second the order is by hash, not arrival;
- a later, smaller transaction can be included while an earlier, larger one at the same rate is
  skipped;
- the receive time is reset when a stem (Dandelion++) transaction is fluffed.

First come, first served is therefore **not guaranteed**, and the claim is removed. Nothing in the
exchange relies on it.

## Failed runs kept

Review of 9507ffa (0030, runs `p4-s16-*-fee0030`, `-fee0030b`..`-fee0030e`):

- recovery-seller-spend-fee0030: **a real bug in the test hook.** `recoverySpendTo` also emptied two
  older, already released test trades into the disposable wallet (25 VEY each, testnet). Fixed: the
  hook runs only for trades whose recovery started in that run. The buyer run on the same build FAILED
  for the same reason.
- recovery-seller-reorg-fee0030: **a real bug.** After the late deposit was mined, `one_sided_escrow_kept`
  was false, because the deposit was then "confirmed". Fixed: a deposit mined at or after the payout
  height also counts as one-sided. Recovery itself (TRAPPED, tool payout) passed in the same run.
- recovery-buyer-reorgconf-fee0030: release was correctly refused (the spend's key image was back in
  the pool) but the state stayed `SWEEP_CONFIRMED` because the test mined no block after the reorg and
  steps run per block (test design).
- recovery-buyer-reorgconf-fee0030b: the reorg happened while the release step was held by the test
  hook; the test's own mining put the orphaned spend into the new chain before Haveno stepped again,
  so the release was correct but the orphaned state was not observable (test design). The test now
  keeps the orphaned spend out of new blocks; fee0030d PASS.
- recovery-buyer-reorgconf-fee0030c, payoutguard-fee0030c: **environment.** Alice's main wallet had 2
  outputs marked unspent that the chain had spent: wallet2 unmarks the inputs of a pool transaction
  that disappears, and the test had flushed a recovery spend that conflicted with a mined late
  deposit. Haveno's take was refused by the arbitrator as a double spend (nothing moved). Repaired with
  `tests/phase4/fix_spent_flags.py` (`rescan_spent` on the stopped node's wallet, testnet daemon trusted).
- payoutguard-fee0030: identical payout confirmed with the agreed amounts, but Haveno did not poll
  inside the 6-block window, so the guard was not reached (FAIL plus a correction row). Window 40 blocks.
- payoutguard-fee0030b, mixedload-fee0030b: harness bug (the amount from the command line was a string;
  `MemoryError` in the quote call); no trade.
- payoutguard-fee0030d: the pool still held 377 mixed-rate transactions from a stopped run, the quote
  was at the top tier and the deposit was refused by the 0.05 VEY cap (correct). Pools now drained
  before each test.
- mixedload-fee0030: priming timed out on stale conflicting pool transactions (now flushed first).
  mixedload-fee0030c: the backlog (about 9 blocks of tiers 1-3) made the clearing rate tier 4, so the
  deposit was refused by the cap whatever the trader approved; the payout was never reached. Test
  changed to two phases; reruns fee0030d (found the status bug) and fee0031 PASS.
- mixedload-fee0030d: **a real bug.** The settlement status said the payout "pays 0 atomic units per
  weight unit" and counted every pool transaction as ahead of it, because `get_transactions` does not
  report a pool transaction's weight. Fixed in 0031 (fee and weight from the pool listing). The same
  run's phase-1 check expected 3 fee tiers although phase 1 is tiers 1-2 by design (threshold fixed).
- spend-seller-fee0030b, spend-buyer-fee0030b: Haveno's cached balance lagged the test spend by
  minutes; re-read later matched exactly (correction rows PASS).

Review of e29ead7 (0029, runs `-fee0029r`, `-fee0029s`, `-fee0029t`):

- recovery-seller-normal-fee0029r: **a real bug.** The release step used `rescan_spent`, which the
  wallet-rpc refuses without a trusted daemon; recovery stayed at `SWEEP_CONFIRMED` on every retry
  (fail-closed, nothing released). Run stopped and the FAIL row recorded. Fixed in the final 0029:
  spent state proven on daemon and wallet.
- recovery-seller-race-fee0029s: the arbitrator nacked the first dispute message ("Multisig import
  still needed ... after already importing", a Haveno race) and the seller closed the dispute; the
  test opened it only once (harness). Test now re-opens after a nack; rerun fee0029t PASS.
- recovery-buyer-outage-fee0029s: the wait for node A after restarting it did not catch the
  connection error (harness). Rerun fee0029t PASS.
- payoutevict-long-fee0029s: one check assumed one block per mining call (test assumption; correction
  row recorded).

Review fixes (0028, runs `-fee0029`, `-fee0028b`, `-fee0028c`):

- arbrestart-fee0029: the taker held its deposit request for 240 s, longer than Haveno's 180 s
  protocol timeout, so the trade timed out before the relay step (coverage FAIL; nothing relayed).
  The same run's funds check compared the maker's balance alone and FAILED, because the maker's
  offer re-opens after a failed take and its funds are reserved for it again; totals were unchanged
  (correction row PASS). Rerun with a 150 s hold and a kill instead of a graceful stop (fee0029b):
  on restart Haveno removes the arbitrator's unfunded trade, so the trade stops with nothing relayed.
  The relay step is therefore not reachable after an arbitrator restart; the missing-record path was
  tested directly instead (droprecord).
- approval-fee0029: the test took offers before they were on the buyer's book, and the maker's
  offers did not reappear after its restart (test design; 5 FAIL rows). approval-fee0029b: Haveno
  answered "temporarily unavailable" and limited TakeOffer to 3 calls a minute (test retries; 5 FAIL
  rows).
- approval-fee0028b: **a real bug.** A taker's attempt that failed after the maker had created its
  deposit used up the maker's approval, so the next, approved take failed (FAIL kept). Fixed in the
  final 0028 build: the maker's approval is consumed only when its deposit is committed.

Fee review (0022-0027):

- s8a final0021: deposits at the default tier were starved for an hour (fixed by 0022).
- s8a final0022: same-amount trade refused (harness). final0022b: the generator's wallet-rpc
  crashed, so the in-run payout did not unlock (harness).
- s15 oneside-fee0024: the arbitrator-only fault did not hold, because the taker re-publishes
  its deposit; then the test did not mine (test bug). 0024 now also stops the re-publish under
  the test flag.
- s15 small-fee0024: the backlog was measured against the last block weight, so on a quiet
  chain two pending deposits raised the tier (fixed by 0025). Costs from that run are not used.
- s15 load-fee0024: the seller's deposit (7,562 weight) was refused against an approval based on
  a 2,200-weight estimate (fixed by the 0026 dry-run quote).
- s15 oneside-fee0026: the seller could not open a dispute at once (Haveno: deposits pending),
  and Haveno's ruling over-allocated the one-sided escrow (fixed by 0027).
- s15 small 0.10: refused by the 2% limit. This is expected behaviour; it is recorded as a FAIL row
  because the trade did not start.

## Remaining limitations

- **s8b witness mismatch:** fixed in Haveno 0034 (`docs/PHASE4-RESULTS.md`, "Review of b09c8df"). Open around the
  witness after 0034 (agency reviews, `evidence/phase4/review-b09c8df/`):
  - the "witness required" rule is kept per trade in local state: a backup from before the first save made with the witness configured, or a
    consistent edit of both guard files, plus dropping the witness setting, gets past it (AppSec M2; mainnet needs a
    node-level policy);
  - the witness URL and identity are not pinned or authenticated, and the shared-token mode lets nodes write each
    other's records (AppSec M3);
  - a match on the saved acknowledgement checks no digest, and the witness does not keep payout records append-only
    (AppSec L1; reviewer i1);
  - a trade stays bound to its witness: while the witness is down, signing and operator recovery both refuse; there is
    no break-glass path (by design, fail closed; AppSec L2, reviewer m5);
  - the 1024-offer cap is not tested (reviewer m4);
  - the in-flight 0033 trade from s8b (`fnYvAOkm`) is still in RECOVERY REQUIRED and needs operator recovery; 0034 does
    not heal a trade that already stopped.
- **Fragmented maker wallet (s10c):** an expected refusal, not a pass: a 480 VEY trade is refused when the deposit
  (49 kB from ~100 small inputs) needs a fee over the unchanged 0.05 VEY cap. Fails closed; consolidate the wallet first.

- Review of 9507ffa: recovery of a TRAPPED deposit needs the arbitrator and an operator running
  `tools/recover_trapped.py`; reorgs deeper than 100 blocks after `FINAL` are not handled; `UNECONOMIC`
  was not reached in tests; the payout eviction is simulated with `flush_txpool`, not a real 3-day expiry.
- A wallet that sees a conflicting pool transaction disappear can mark already-spent outputs unspent
  again (wallet2 behaviour). Haveno's next deposit using such an output is refused as a double spend,
  so nothing is lost, but the trade fails until the wallet's spent flags are re-synced. Haveno's main
  wallet has no trusted daemon, so `rescan_spent` is not available to it; seen only after the test
  flushed such transactions by hand.
- Top-tier deposits are expensive on VEY (about 190 times tier 1). The limits stop a trade
  instead of overpaying, but a user who raises them pays about 45-60% of a 1 VEY-scale deposit.
- **Settlement under congestion is not established.** Payouts are not fee-raised. Under sustained
  top-tier load they are published but confirm only when the load eases (s15: none confirmed during
  15 minutes of load). Until the payout is mined the escrow outputs are unspent; until it unlocks
  the recipients cannot spend; a trade is not settled before that, and no time can be promised.
- Under the default limits, trading pauses during top-tier congestion at every trade size (section 6
  correction). Trades funded under load in s15 used raised limits.
- A deposit at the top tier has no guaranteed place among transactions at the same rate (section 7);
  traffic paying the top tier can delay it for as long as it lasts.
- The quote is a dry run. Between quote and deposit the pool can change, and the approval is
  checked against the actual fee, so the trade may stop and need a re-quote.
- The one-sided refund and the recovery were tested with an injected fault (test flag) and a
  copy held unrelayed on a second testnet node, not with a real double spend or a real pool drop.
- The refund of the committed party needs that party to open a dispute and the arbitrator to rule
  and sign. Only the release of the other party's own, uncommitted inputs is automatic.
- One-sided trades whose inputs were freed by the earlier 0028 build (test trades only) were later
  spent by other trades. 0029 finds those inputs spent by a transaction that is not one of its
  sweeps and stops at `PENDING` with a warning on each block; nothing is released or counted twice.
- If the wallet itself still flags a deposit input as spent (it saw the deposit in a pool) and
  `rescan_spent` is refused, that input cannot be swept and recovery stays `PENDING` (fail-closed).
  Not seen in the runs.
- **TRAPPED is not recovered automatically.** If the old deposit is mined before the recovery's
  spend (or a reorg puts it in place of the spend), it pays into an escrow that is already paid out.
  Haveno reports `TRAPPED`, releases nothing and keeps the escrow wallet. The trader and the
  arbitrator recover it with `tools/recover_trapped.py` (`docs/TRAPPED-RECOVERY.md`): an operator
  procedure that needs the arbitrator; the third-key path (other trader) and two late deposits in
  one escrow are not built or tested.
- The recovery spend (one input, 0030) pays a normal network fee. Under top-tier congestion it waits
  like any other default-fee transaction, the inputs stay reserved, and the window in which the old
  deposit could still be mined stays open for that long. A spend above the fee limit waits for the
  trader's approval (`FEE_APPROVAL_NEEDED`); an input not larger than its fee is `UNECONOMIC` and
  stays reserved. `UNECONOMIC` was not reached in the tests.
- The recovery is watched for reorgs until the spend is 100 blocks deep (`FINAL`); a deeper reorg is
  not handled. Recovery steps run once per new block, so nothing advances while no block arrives.
- Settlement under prolonged congestion stays open: 0029 keeps re-broadcasting the identical signed
  payout after an eviction and never builds a replacement, but it does not make it confirm. The
  6-block eviction test used a test hook to hold the re-broadcast; a real 3-day eviction was not run.
- An arbitrator restart between the two deposit requests stops the trade (Haveno removes the
  unfunded trade on startup), so the rebuilt relay check cannot be shown after a restart; it is
  shown on every relay, and its fail-closed path with an injected missing record.
- Expired approvals stay in the approvals file until that offer id is used again; they are never
  accepted (the expiry is checked on use).
- When a maker's approval has expired, the taker only sees a protocol timeout or a generic peer
  error, not the reason (the maker's log has it).
- A maker approval has no gRPC call to renew it; after it expires or is used, the maker must cancel
  and post the offer again.
- The 1 VEY minimum is a proposal and is not enforced.
- The load tests ran on a two-node testnet with self-transfers from one wallet; s15 used the top
  tier only, s16 mixed tiers 1-3 (section 5). Real traffic has more senders and other patterns.
