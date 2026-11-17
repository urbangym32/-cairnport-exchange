# Fixes for the independent review of PR 1 (commit b880922)

Isolated testnet only. No mainnet, no real funds, no live VEY hosts. Each fix
below gives the change, the regression test, where the raw results are, and
what the test does **not** show. A PASS row is evidence for the specific
sequence it ran, not proof that the requirement holds in general; the
"Not shown" lines are part of the result.

Two code bases carry the fixes:

- **Python wallet-layer helper** `tests/escrow.py` (the reviewed protections
  from Phases 3c/3d). Its tests are in `tests/review_fixes.py`, results in
  `evidence/review-fixes/results.jsonl` (runs `r1`..`r4`).
- **Haveno itself** (`haveno-dex/haveno` v1.13.0 `6af6f0bd` plus the series in
  `patches/haveno/0001..0013`). The guard is
  `haveno.core.trade.cairnport.CairnportTradeSafety`. Its unit-level checks are
  `tests/phase4/guard_checks.sh` (results
  `evidence/review-fixes/haveno-guard-checks.txt`), and its full-workflow
  scenarios are `tests/phase4/s*.py` (results `evidence/phase4/results.jsonl`).

The core wallet binaries (wallet2 / wallet-rpc) carry only Haveno's two
upstream patches. **None of the Cairnport safeguards are in the C++ wallet.**
They are in Haveno's Java code, which is the only component that drives the
trade wallets in normal operation (see fix 6 for what bypasses it).

Earlier failing rows are kept in the results files; each section names them.

---

## 1. Reorganisation test: prove 300 accepted blocks were removed

**Finding.** The Phase 3d test built a competing chain 300 blocks longer. It
did not record the fork point, so it did not show that 300 blocks the wallet
had already accepted were detached.

**Change.** `tests/review_fixes.py deepreorg` (case `fix1-deep-reorg`):

1. Partitions node A from node B and records the **common ancestor** (height
   and hash, checked equal on both nodes).
2. Sends the escrow deposit on A, mines until the guard reports it `FINAL`,
   then keeps mining on A until A is at least ancestor + 300. Records the
   **old tip** (height, hash) and every block hash A accepted above the
   ancestor.
3. Mines on B (old tip − ancestor) + 10 blocks, then reconnects the nodes.
4. Records the **new tip**, counts how many of A's recorded blocks are no
   longer on the main chain at their height, and checks the old tip's hash is
   no longer on the main chain. **Asserts detached ≥ 300.**
5. Checks the deposit was reverted, that the guard went to `PAUSED_REORG`,
   that the deposit re-confirms on the new chain and returns to `FINAL` with
   `reorgs=1`, and that a payout then confirms.

**Report correction.** `docs/PHASE3D-RESULTS.md` now carries a correction box:
the Phase 3d reorg detached about 20 blocks (the fork height was not
recorded), so it was not a 300-block reorg. The original rows and their
evidence (`evidence/phase3d-*.{log,jsonl}`) are unchanged.

**Raw results.** `evidence/review-fixes/results.jsonl`, runs `r4`-`r6`, cases
`fix1-deep-reorg-300-detached: *`. Summary in `docs/PHASE4-RESULTS.md`.

**Finding from the deep reorg: wallets stop at 100 blocks.** wallet2 refuses
to follow a reorganisation deeper than its `max-reorg-depth` (default 100,
`ORPHANED_BLOCKS_MAX_COUNT`): refresh throws "reorg exceeds maximum allowed
depth" and the wallet stops syncing. This is fail-closed (a stuck wallet
cannot see new funds or build a payout from the new chain), but it needed an
operator. Haveno patches 0018-0021 now rescan and reopen a refusing wallet
automatically (s14 on 0021: 302 blocks detached, all three nodes recovered
by themselves, trade paid out with no dispute; see PHASE4-RESULTS). Runs:

- `r4`: 302 blocks detached (PASS); the next refresh threw and the case
  aborted (FAIL kept). Every wallet open during the reorg was stuck, including
  the Haveno nodes' main wallets on node A (`p4-deepreorg-aftermath` rows).
- `r5`: the test caught the refusal and rescanned (`rescan_blockchain`,
  hard). 300 blocks detached, the deposit watch went `PAUSED_REORG`, no
  wallet showed the deposit unlocked, and the deposit re-confirmed to `FINAL`
  with `reorgs=1` (all PASS). Two FAILs kept: the check expected every
  wallet to refuse, but a wallet that was closed during the partition (the
  seller's escrow wallet) follows normally (test bug); and after a hard rescan
  a multisig wallet reports "multisig, but not yet finalized" until it is
  closed and reopened, so the payout step aborted.
- `r6`: rescan, store, close and reopen. **6/6 PASS.** Ancestor 15822, old
  tip 16122, new tip 16135, 300 of 300 accepted blocks detached, old tip
  orphaned. Two escrow wallets and the seller's main wallet refused the
  reorg; after rescan and reopen all three escrow wallets were at the new
  tip. Deposit `PAUSED_REORG`, no wallet showed it unlocked, re-confirmed to
  `FINAL` with `reorgs=1`, then a payout confirmed.

Operator procedure after a reorg deeper than 100 blocks: stop the
application, rescan each affected wallet from scratch (or move its cache file
aside and keep the `.keys` file), reopen it, and let the guard treat it as
stale (a fresh multisig export is needed before any signature). For Haveno,
the main wallets were recovered by moving their cache files aside; trade
wallets would need the same and then a fresh multisig exchange. Raising
`max-reorg-depth` instead would let wallets follow deeper reorgs silently and
is not recommended without a review.

**Not shown.** Reorgs deeper than the tested depth. A reorg seen by Haveno
itself at that depth: the Haveno scenario `s6_reorg` detaches a shorter chain
(see PHASE4-RESULTS). Behaviour while a reorg races a payout broadcast.

**Haveno reorg scenario rewritten, and a detection gap it found (patches
0011 and 0012).** `tests/phase4/s6_reorg.py` now does the same bookkeeping inside a
live Haveno trade: partition before the take, record the common ancestor,
let the deposits unlock on node A, record the old tip and every block A
accepted, mine a longer chain on B, reconnect, record the new tip and count
detached blocks. Run 8 (0010 build) detached 25 blocks (ancestor 14866, old
tip 14891, new tip 14898) and put both deposits back in the pool, but
**neither party's guard suspended settlement within 15 minutes**, and the
buyer's payment-sent confirm was accepted. The seller's confirm then failed
in the wallet ("not enough unlocked money"), so no payout was signed, but
the guard did not do its job. Cause: Haveno's deposit watch ran inside
`setDepositTxs`, which the poll calls only when it reads the trade wallet's
transactions; after the deposits unlock that can be many minutes apart.
Patch 0011 adds `Trade.checkCairnportDepositsOnDaemon()`, which needs only
the daemon: for each deposit whose block the guard recorded, it compares the
main-chain block hash at that height and, if it differs, looks up the
deposit's current height (or pool status) and passes it to `watchDeposit`,
which suspends settlement. It runs at the start of every poll (before the
wallet is touched) and inside `isCairnportBlockingSettlement()`, so the
buyer's and seller's confirms check the chain first. Run 8's FAIL rows are
kept. Two of its checks were also wrong and are corrected for the rerun:
"deposits no longer treated as unlocked" asserted a Haveno trade phase,
which never moves backwards (now recorded as OBSERVED; the guard blocks
settlement instead), and "settlement resumes" waited on that same phase, so
it passed without a suspension ever happening (now it waits for the guard's
own "settlement resumed" event and requires that a suspension was seen).
Regression: `guard_checks.sh reorg` (5 checks) and the `s6_reorg` reruns.

- **Run 9 (0011 build).** 21 blocks detached. The buyer's guard suspended
  within 2 seconds and the buyer's confirm was refused (PASS). The seller's
  guard did **not** suspend (FAIL kept): the seller's trade was idling, and
  Haveno polls an idling trader's trade every 28 minutes, so the per-poll
  check did not run. The "settlement resumes" row failed for the same reason.
  The seller's confirm, which runs the daemon check first, came after the
  deposits had re-confirmed; the trade completed with the agreed amounts.
- **Patch 0012.** The daemon-only check also runs on every new block for
  idling trades (Haveno's idle block poller), and it now re-reads moved
  deposits from the daemon and resumes settlement when they reach the stored
  requirement again, without waiting for a wallet poll.
- **Run 10 (0012 build): all PASS.** 29 blocks detached (ancestor 15747,
  old tip 15776, new tip 15783), both deposits back in the pool. Both
  guards suspended within 5 seconds; the buyer's confirm was refused; the
  deposits were re-mined at 15784 and settlement resumed at 10:34:25, when
  the tip was at about 15800 (at least the required 10 confirmations, checked
  against block timestamps); the trade then paid out the agreed amounts.
  Not shown: the seller's confirm while suspended (the seller had nothing to
  confirm until the buyer could send), and a reorg after the buyer has
  confirmed payment.

## 2. Signing-check order: open, validate, then check freshness, under one lock

**Finding.** `sign()` checked freshness before `verify_payout()`, and
`verify_payout()` could reopen the wallet, which clears freshness. A wallet
could pass the check and then sign with nonces that a reopen had made unsafe.

**Change (Python).** `escrow.sign()` now holds a per-participant file lock
(`fcntl`) for the whole sequence: open the intended wallet, check it is the
registered wallet for this escrow, `verify_payout`, the one-allocation rule
(R5b), check the escrow is unspent, check the same wallet is still open, then
check freshness **immediately before** `sign_multisig`, mark it stale, record
the payout and store. `propose()` follows the same order.

**Change (Haveno, patch 0003).** `Trade.signMultisigWithGuard()` runs under
the trade's `walletLock`: `getWallet()` (opens the wallet if needed, and an
open clears freshness), then `requireFreshNow("sign a payout")`, then
`signMultisigTxHex`. Payout validation happens before this call inside the
same locked block. Both sign sites (normal payout and dispute payout) use it.

**Regression tests.**
- Python `switch`: sync the buyer's escrow wallet (fresh), open a different
  wallet, come back and sign without a new sync → refused (R5). Control: the
  PR 1 `sign()` (loaded from `git show b880922:tests/escrow.py`) **signs** the
  same sequence, which reproduces the defect. Then a fresh sync → signs.
- Haveno `guard_checks.sh` `reopen`: fresh export, wallet reopened before
  signing → `freshBeforeReopen=allowed afterReopen=refused`.

**Raw results.** `results.jsonl` runs `r1` (control path not yet split), `r2`
(**FAIL kept**: the control pointed at the wrong guard file, a test bug) and
`r3` (7/7, control reproduces the defect). `haveno-guard-checks.txt`.

**Not shown.** The Haveno sign path was not driven through a real
switch-away-and-back inside a live trade; the guard method was tested
directly. A JVM that opens the wallet through another code path between
validation and signing would still clear freshness, which makes the sign fail
closed (refused), not open.

## 3. Missing or rolled-back guard state must require recovery

**Finding.** For an existing escrow, a missing guard became an empty payout
history that a fresh sync could reactivate.

**Change (Python).** The guard keeps an `_escrows` index (participant +
multisig address → wallet name), written when the escrow is created
(`escrow.register`). Signing or proposing for an escrow requires its index
entry and its payout entry. A missing file, a missing entry, an unreadable
file (truncated, not JSON, wrong type) or a wallet whose name does not match
the registered one raises `RecoveryRequired`. A fresh sync does not clear it.
`escrow.recover()` is the only way out: an operator action that records the
reason, checks on-chain whether the escrow is still unspent, and marks the
history as unknown so the next payout must be the only one.

**Change (Haveno, patch 0004).** The guard is written twice: an **anchor**
outside the Haveno data directory (`<parent>/.cairnport-anchor/<name>/`) and a
**mirror** inside it (`<appDataDir>/cairnport/trade-safety/`). For a trade that
already has a multisig wallet: a missing or unreadable anchor, or both files
missing or unreadable, sets `recoveryRequired`; the mirror's history is kept
when only the anchor is bad. An anchor that is ahead of the mirror means the
data directory was restored from a backup: the wallet is marked stale (fresh
export needed). `BuyerProtocol.onPaymentSent` and every sign or proposal refuse
while recovery is required. The operator clears it by creating
`<appDataDir>/cairnport/recover/<tradeId>`; recovery checks the escrow on-chain.

**Regression tests.**
- Python: `guardgone` (entry deleted, file deleted, recovery with the escrow
  unspent then a payout, recovery after the escrow is spent), `corrupt`
  (truncated, not JSON, JSON list), `copy` (wallet copied under another name:
  sync, sign with a forged fresh flag, register the copy as a new escrow; all
  refused), `rollback` (wallet and guard both restored from an old backup).
- Haveno `guard_checks.sh`: corrupt-anchor, delete-anchor, delete-both,
  corrupt-both → `recoveryRequired=true nonceFresh=false` in all four.
- Haveno scenarios `s5_backup a` (old data directory restored mid-trade) and
  `s5_backup b` (anchor deleted mid-trade).

**Raw results.** `results.jsonl` run `r1`; `haveno-guard-checks.txt` (run 1, 23 checks) and `haveno-guard-checks-run2.txt` (28 checks, adds operator recovery);
`evidence/phase4/results.jsonl` runs `p4-s5_backup-*` (run2 has a **FAIL
kept**: the test read the guard before Haveno had loaded it).

**What local rollback protection cannot guarantee** (documented, OBSERVED).

*Update after review: the first two items below are now detected with the external rollback witness (patches 0014-0015, see PHASE4-RESULTS "Remaining gaps closed"); without the witness they still apply. The rows below are kept as recorded.*


- **Wallet and guard both rolled back while a signed payout is not yet
  broadcast.** If a participant restores both the wallet and every guard copy
  (anchor and mirror) to a backup taken before signing payout A, nothing local
  remains to show that A was signed. The test shows a conflicting payout B is
  then signed (`fix3-rollback-wallet-and-guard`, OBSERVED). Only one of A and B
  can confirm because they spend the same escrow, but a participant can choose
  which. Once A is in the pool or on-chain, the chain check refuses B (tested).
- **Copies on another host**, each with its own guard, are not visible to a
  local guard (OBSERVED row).
- The anchor sits next to the data directory, so it protects against a
  restore of the data directory alone, not against a restore of the whole
  disk or home directory.
- Closing these needs state outside the participant's control (for example
  the arbitrator refusing to co-sign a second allocation, or a counter held by
  the other parties). Not implemented.

## 4. Crash-test claim: instrument the save stages

**Finding.** Killing the process during a store RPC does not prove the
process stopped during a disk write.

**Change.** Both guards now inject the failure at the write itself:

- Python `SignGuard._save` writes `tmp`, fsyncs, renames, fsyncs the
  directory. `ESCROW_GUARD_HALT_AT=tmp-partial|tmp-written|replaced` makes the
  process `os._exit(77)` at that stage.
- Haveno `writeAtomic` does the same for each file;
  `-Dcairnport.test.haltAt=anchor-tmp-partial|anchor-tmp-written|anchor-replaced|mirror-tmp-partial|mirror-tmp-written|mirror-replaced`
  calls `Runtime.halt(77)` (no shutdown hooks, like `kill -9`).

**Regression tests.** Python `savecrash` (3 stages) and `guard_checks.sh`
(6 stages, each followed by a load in a new JVM). Expected and observed in
every case: never an empty history and never a fresh flag; at worst a
detected restore (anchor ahead of mirror) that makes the wallet stale.

**Report correction.** `docs/PHASE3D-RESULTS.md` now describes the earlier
evidence as **recovery after interrupted store RPC attempts**, not as
interruption during a disk write. The original rows are unchanged. The Haveno
scenario `s4_crash` is described the same way in PHASE4-RESULTS.

**Not shown.** The wallet2 wallet-file write (C++) is not instrumented; a
crash inside it is covered only by wallet2's own atomic-save behaviour and by
the guard treating every reopen as stale. Power loss (as opposed to a process
kill) was not simulated; fsync ordering is relied on.

## 5. Build failure propagation and reproducibility

**Change.** Both Dockerfiles set `SHELL ["/bin/bash", "-o", "pipefail", "-c"]`.
The build script is an `ARG` (`BUILD_SCRIPT`) only so the check below can
swap in a script that fails. Each build stage records its exact package list
(`dpkg-query`) into the image at `/opt/veylorah/src-build-packages.txt`.
`scripts/build-image.sh` accepts `NO_CACHE=1`.

**Regression tests.**
- `tests/build/check-build-failure.sh`: with `tests/build/failing-build.sh`
  (exits 3), both Dockerfiles fail (`exit=1`, no image tagged). Control: the
  PR 1 Dockerfile on the same script exits 0 and tags the image (the defect).
- `scripts/compare-clean-builds.sh`: two `--no-cache` builds, A and B.

**Raw results.** `evidence/review-fixes/build-failure-check.txt` (+ logs),
`evidence/review-fixes/clean-builds/` (COMPARISON.txt: binaries identical,
407 build packages identical, and identical to the image the tests ran).

**Not shown / variability.** apt package versions are **not pinned**; the base
image is pinned by digest but `apt-get update` takes whatever the Ubuntu
mirror serves that day. The two clean builds ran on the same host about 10
minutes apart, so matching binaries show the build is deterministic for one
set of inputs, not that it is reproducible over time or across hosts. The
recorded package list lets a later build be compared input by input. Pinning
(snapshot.ubuntu.com or a package lock) is left for Phase 9.

## 6. Safeguards in every Haveno signing path

**Finding.** The reviewed protections were Python helpers, not part of what
Haveno runs.

**Change.** Ported into Haveno (`CairnportTradeSafety`, patches 0001, 0003–0013)
and wired at every place a trade's multisig wallet creates or signs a payout:

| Path | Where | Guard applied |
| --- | --- | --- |
| Normal payout proposal (creating a multisig tx also signs the creator's half; the buyer creates it, and the seller re-creates it when needed) | `Trade.createPayoutTx` → `doCreatePayoutTx` → `Trade.createTx` | R5b one allocation, fee cap, `requireFreshNow` after the wallet is open, record CREATED |
| Normal payout signature (seller) | `Trade.processPayoutTx` → `doProcessPayoutTx` → `signMultisigWithGuard` | validation, R5b, fee cap, freshness right before signing, record SIGNED before release |
| Dispute payout proposal (arbitrator) | `DisputeManager` → `Trade.createDisputePayoutTx` → `createTx` | R5b (a newer ruling supersedes), freshness |
| Dispute payout signature (trader) | `Trade.processDisputePayoutTx` → `doProcessDisputePayoutTx` → `signMultisigWithGuard` | as for the normal signature |
| Submit, both kinds | `submitMultisigTxHex` call sites | classification: only a permanent rejection ends a payout; timeout or temporary refusal keeps it live (R8) |
| Retries | Haveno re-enters the same methods | the same guard; a retry after a reopen needs a fresh sync |
| Recovery (`recoverIfMissingWalletData` → `forceRestartTradeWallet`) | reopens the wallet | the reopen clears freshness; signing after recovery needs a fresh sync; a missing guard requires operator recovery |

**Regression tests.** Full-workflow Haveno scenarios (buyer, seller and
arbitrator in one isolated stack): `s1` success, `s2` disputes (buyer and
seller win), `s3` cancellation, `s4` crash mid-settlement, `s5` backup and
anchor loss, `s6` reorg, `s7` delayed payout (daemon paused, payout left
unmined, injected submit timeout and temporary rejection), `s8` fee cap and
sustained fee pressure, `s9` mainnet refused, `s10` confirmation threshold and
cap. Results: `docs/PHASE4-RESULTS.md`.

**Gap found by the scenarios and fixed (patch 0007).** In run 4 of `s5_backup b`
the guard correctly refused the seller's signature while recovery was
required, but Haveno's `SellerPreparePaymentReceivedMessage` then sent a
PaymentReceivedMessage **without** a payout (its nack flow). The buyer marked
that message processed, so after operator recovery the seller's resend was
ignored and the trade stalled. No funds moved, but recovery did not work end
to end. (That trade, GGVOWCM, completed on its own about an hour later,
after the whole Haveno stack had been restarted; its payout matched the agreed
terms and each guard held one allocation.) Patch 0007 refuses the seller's confirm
up front while recovery is required or settlement is suspended (as the
buyer's payment-sent already was), and makes the task fail instead of sending
a payout-less message. The FAIL row from run 4 is kept.

**Second gap, found by the rerun (patch 0008).** With 0007 the seller's
confirm was refused up front, but a pending operator recovery request was
only applied inside the signer, which was no longer reached, so the trade
stayed blocked (run 5 FAIL, kept). `Trade.isCairnportBlockingSettlement()`
now applies a pending request before the buyer's and seller's confirm checks.
Reviewing that code also showed that recovery accepted a chain state that
could not be read (no key images, or no daemon) as "unspent". It now refuses
unless the escrow's spent status was actually read. Regression:
`guard_checks.sh recover` (unknown, in pool, spent: refused; proven unspent:
applied), with a control run against the 0007 jar that shows the unknown
state being accepted (`evidence/review-fixes/haveno-guard-checks-recover-control.txt`).
**Third gap (patch 0009): retry loop on stale signing data.** In run 6, after
recovery the seller rebuilt the payout; the buyer, stale because creating the
first payout used its nonces, correctly refused once and exported fresh
multisig info. But Haveno delivers a PaymentReceivedMessage more than once.
Each older copy failed in wallet2 ("stale data", raised before any nonce is
used) and Haveno's nack path exported again every time, which invalidated
the payout the seller was rebuilding from the previous export. The trade
looped until Haveno stopped resending (no payout, no funds at risk). Patch
0009 re-exports on a nack only when the guard says the last export may have
been used, and treats any sign failure other than wallet2's stale-data
refusal as having used the nonces. Runs 5 and 6 rows for these trades are
kept (some were added after the fact because the script aborted on a
timeout; they say so). Run 7 is the final rerun on the 0009 build, including
the leftover trades from runs 5 and 6.

**Fourth gap (patch 0010): the same payout-less message after a fee-cap
refusal.** Run 7 of `s8_fees b` showed that 0007 covered only recovery and
suspension: a fee above the cap was refused correctly, but that refusal also
went through Haveno's nack flow, so after the cap was restored the trade
stalled the same way. 0010 makes the seller send nothing after **any** guard
refusal. `s8_fees b`, `s10_confirmations a`, `s5_backup b` and `s1_success`
were rerun on the 0010 build (run 8), with `s6_reorg` and `s8_fees a`. The
other scenarios' last runs (run 7) used the 0009 build; 0010 changes only
the seller's path after a guard refusal, which those scenarios do not reach
(checked in the seller's Haveno log: during run 7 only the `s8_fees b` trade
logged a guard refusal in that path).

**Fifth gap, found by the automated review of PR #2 (patch 0013).** Haveno
treats deposits as finalized at a fixed 30 confirmations, and a finalized
trade counts as unlocked. For a trade whose requirement is above 30, that
skipped the requirement. Control run on the 0012 build (`s10c`, required 37):
the deposits counted as unlocked at 31. 0013 finalizes at max(30,
requirement) and not while a reorg suspends settlement; `s10c` on the 0013
build did not unlock before 37.

**Final rerun.** After 0013, every scenario was rerun on the final build
(run 12, plus `s10c` as run 12b). All passed except the `s8a` load check
(see PHASE4-RESULTS); a few harness problems in runs 11 and 12 are recorded
as FAIL rows with their cause.

**Paths that bypass the guard.**
- **Direct wallet-rpc access.** Haveno runs one wallet-rpc process per trade
  wallet on `127.0.0.1`, each with its own random login (earlier text here
  said the testnet ran it without a login; that was wrong). s11 shows the
  port refuses calls without or with wrong credentials, is not reachable from
  another host, and that another uid cannot read the login. Since haveno-monero
  0003 the process is non-dumpable and the container drops all capabilities, so
  other processes of the Haveno uid and container root are refused too. The
  Haveno daemon itself and host root can still sign without the guard.
  (SECURITY-REVIEW L3.)
- **The C++ wallet itself** carries none of these checks; any other client of
  the wallet files bypasses them.
- **Dispute fee-estimate fallback** (`Trade.java`, only when the signed
  dispute tx reports no weight): it recreates the payout to estimate the fee.
  After signing the wallet is stale, so the guard refuses that re-creation and
  the code throws unless the payout is already published. This fails closed;
  it was not reached in tests because the wallet always reported weight.
- Non-multisig wallet transactions (withdrawals, offer funding, deposit
  creation) do not touch an escrow and are not guarded.

**Restoring a whole data directory mid-trade (s5_backup a).** The guard
detects the restore and treats the wallet as stale (run 4: detected 17 s
after the test's check, so that row is a FAIL kept for the timing bug; the
log line is quoted in PHASE4-RESULTS). Haveno's protocol state is not
restored with it: the restored seller had already acknowledged the buyer's
payment-sent message, so the buyer does not resend it and the restored seller
never learns of it. No payout is signed (checked: no payout tx for the escrow),
and the trade needs a dispute to finish. Restoring a data directory is
therefore safe but not a supported way to continue a trade.

**Not shown.** The Haveno sign and proposal path was exercised by real
trades, but switch-away-and-back and rollback were tested on the guard class,
not inside a live trade. Seller confirm does not auto-retry after a lost
daemon connection (s7a): the trade waits until the user confirms again.
