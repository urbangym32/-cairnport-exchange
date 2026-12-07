# Escrow safety spec: the three Phase 3c findings

Status (Phase 4, after the review of PR 1 at `b880922`): implemented at the
wallet layer in `tests/escrow.py` and **ported into Haveno**
(`haveno.core.trade.cairnport.CairnportTradeSafety`, patch series
`patches/haveno/0001..0013`). Haveno applies the rules at every place a trade
wallet creates or signs a payout (see `docs/REVIEW-FIXES.md` section 6 for the
list and for the paths that bypass it). The C++ wallet binaries do not carry
these rules. What was tested, and what was not, is in
`docs/REVIEW-FIXES.md` and `docs/PHASE4-RESULTS.md`. The original Phase 3c
text below is kept; where Phase 4 changed a design point it says so in the
residual-risk section.

## 1. Restored-backup guard (R5, R5b)

**Problem.** A wallet backup taken between a multisig sync and a signature can
sign a second, different payout for the same escrow. The second payout
conflicts with the first, and it reuses signing nonces, which can expose the
signer's key share (Phase 3c, `multisig-conflict`).

**Rule.**
- R5: a participant may sign only after a sync round (export, import, store)
  that is newer than the wallet's last open, last proposal and last signature.
  Every open counts as a possible restore, so a restore never has to be
  detected. The cost is one sync round per signature after an open.
- R5b: a participant may hold only one live payout per escrow. A second
  signature is refused until the first payout is `CONFIRMED` or
  `FAILED_CONFLICT` (rule 2 below), or an operator has recorded it as
  abandoned.
- Both records live in a guard file **outside** the wallet file. It is written
  atomically (temp file, fsync, rename), so it survives a crash, and a
  restored backup can't bring back an old "fresh" flag or erase a signed
  payout.

**Wallet layer (done):** `escrow.SignGuard`, `escrow.sign()`, and the
`vey.ON_OPEN` hook.

**Phase 4 (Haveno):**
- Persist the same two records per trade in Haveno's trade store, never in
  the wallet file.
- `Trade` must clear "fresh" whenever it opens the trade wallet, and set it
  after `importMultisigHex` has saved.
- The payout-signing paths (`processPayoutTx` and the dispute payout path in
  `DisputeManager`) must check both records first.
- Haveno saves before it imports today; it must also save after (R1).
- Abandoning a payout is an arbitrator-only action, and it is logged.

## 2. Lingering failed payouts (R8)

**Problem.** When one of two conflicting payouts loses (by reorg or by race),
the loser can stay in daemon pools for days as `kept_by_block`. A system that
only asks "is it in the pool?" waits forever (Phase 3c).

**Rule.** Classify a payout from the chain, not the pool:

| State | Condition |
| --- | --- |
| `CONFIRMED` | the tx is in a block on the main chain |
| `FAILED_CONFLICT` | any of its key images is spent on-chain, and the tx itself is not in the chain |
| `PENDING` | in the pool, and none of its key images is spent on-chain |
| `MISSING` | in neither, and its key images are unspent (never broadcast, or dropped) |

Key images are saved when the payout is broadcast, so a payout that has left
the pool can still be classified.

**Wallet layer (done):** `escrow.payout_state()` and `escrow.key_images()`.

**Phase 4 (Haveno):**
- In the trade's payout polling (`Trade` around line 3592, the
  `checkPool`/`payoutHeight` logic), add `FAILED_CONFLICT`. It moves the trade
  to dispute with the conflicting txid attached, instead of waiting.
- `MISSING` past a timeout re-broadcasts the saved signed tx if its inputs are
  still unspent.
- Uses daemon RPC `is_key_image_spent`, which monero-java already exposes.

## 3. Confirmation depth scaled to trade size, with reorg watch (R9)

**Problem.** Haveno treats deposits as unlocked after 10 confirmations
(`XmrWalletService.NUM_BLOCKS_UNLOCK`). On the testnet, a deposit with 23
confirmations was reversed by a longer chain. VEY's hash rate is small, so
renting enough hash power to do this on mainnet may be cheap.

**Rule.**
- Required confirmations = `max(10, ceil(2 × deposit ÷ block reward))`. Both
  values are in VEY, so the price cancels out. Rewriting the blocks then means
  giving up at least twice the trade value in block rewards.
- Hard cap: 720 confirmations (about 1 day). A larger trade is refused or must
  be split.
- `DepositWatch` remembers the hash of the block holding the deposit. If that
  block leaves the main chain, the trade becomes `PAUSED_REORG`. The count
  restarts from the new block, and the reorg is counted for alerting.
- The multiple (2), the minimum (10) and the cap (720) are operator
  settings. **They should be reviewed against VEY's mainnet hash rate and
  rental prices.** No such data was collected (live network access is off
  limits).

**Wallet layer (done):** `escrow.required_confirmations()` and
`escrow.DepositWatch`.

**Phase 4 (Haveno):**
- Replace the fixed `NUM_BLOCKS_UNLOCK` checks in `Trade`
  (`isDepositsUnlocked`, the state-derivation block near line 4324) with a
  per-trade requirement, stored in the trade when it is created.
- Both deposit txs (maker and taker) are watched.
- Payment-sent, payment-received and every payout create or sign are blocked
  while settlement is suspended by a reorg. Haveno's trade phase does not move
  backwards, so deposits that had already unlocked stay "unlocked" in the UI;
  the guard is what blocks settlement.
- The watch must not depend on the trade wallet being polled: the deposit's
  recorded block is checked against the daemon at every poll and before each
  confirm (patch 0011, added after s6 showed a 15-minute gap without it).
- An offer is refused at creation if its size exceeds the cap.

## What remains a residual risk

- A participant running **two live copies** of the same wallet at once
  (rather than restoring one) defeats R5 and R5b if each copy has its own guard
  file. Haveno must keep one guard per trade in its own data directory, and
  users must be told not to run two instances.
- Rule 3 makes attacks more expensive. It does not make them impossible.

### Added in Phase 4 (review of PR 1)

- **Order of checks.** Freshness is checked last, immediately before the
  signature, after the wallet is open and the payout validated, under one
  per-wallet lock. Every wallet open clears freshness.
- **Missing or unreadable guard for an existing escrow** requires operator
  recovery; it never becomes an empty history. Haveno keeps two copies (an
  anchor outside the data directory and a mirror inside it).
- **Full rollback needs the external witness:** a participant who restores the
  wallet **and every guard copy** to an old backup, or runs a copy on another
  host, is caught only by the witness (patch 0014: compare-and-set counter per
  node and trade, payout records written before release, signing refused on
  mismatch or when unreachable). Without the witness this stays undetectable
  locally. The witness must be held by someone other than the participant.
- **Direct wallet-rpc access** by the Haveno daemon's own process or by host
  root bypasses every rule; other processes of the Haveno uid and container root
  are refused (non-dumpable wallet-rpc, no capabilities; s11). Other access is refused: Haveno's wallet-rpc listens on
  127.0.0.1 with a random per-instance login (s11). Earlier text said it had
  no login; that was wrong.
- The wallet2 file write is not instrumented for crash tests; the guard's own
  writes are.
- Confirmation numbers (for example 58) are configured thresholds, not
  finality. See `docs/CONFIRMATIONS.md`.
