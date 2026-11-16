# Phase 3: 2-of-3 multisig results on the isolated VEY testnet

Date: 16 Nov 2026. Binaries: unmodified Veylorah candidate-2 core
(`veylorahd` `a5017c47…5d55`, `veylorah-wallet-rpc` `be970ddc…8e6f`; see
`evidence/binary-SHA256SUMS.txt`). Every call went to the real
`veylorah-wallet-rpc` and `veylorahd` on the isolated testnet. Nothing was
mocked. Raw rows are in `evidence/phase3-results.jsonl`, and the logs are
`evidence/phase3-run{1,2,3}.log`.

**Summary:** the multisig primitives Haveno needs work on VEY in this
environment. Setup, deposit detection, all three signing pairs, refusal of a
lone signer, the app-level payout check, tamper, duplicate, missing
participant, unlock, reopen, backup restore and interruption cases all
behaved as expected in the final runs.

What this does **not** prove: Haveno integration, behaviour under real network
latency or reorgs, behaviour with the Haveno wallet patches applied, or
production readiness.

## Final results

| Area | Case | Expected | Actual | Result |
| --- | --- | --- | --- | --- |
| Setup | 2-of-3 setup ×11 groups | all rounds complete; same address for all 3 | make + 2 exchange rounds every time; same address; `(2, 3, ready)` | PASS |
| Deposit | deposit seen by all 3 | balance = unlocked = deposit for all 3 | identical views in every group | PASS |
| Signing pairs | buyer+seller | pays agreed amounts | tx `b1a325c8…f2ee`, fee 0.0018 VEY split across the two outputs | PASS |
| | buyer+arbitrator | pays agreed amounts | tx `f7950064…5fec` | PASS |
| | seller+arbitrator | pays agreed amounts | tx `b0c051ee…b096` | PASS |
| Lone signer | buyer / seller / arbitrator submits unsigned set | rejected | `-33 Not enough signers signed this transaction` (all 3) | PASS |
| | each signs own proposal again | rejected | `-35 Transaction already signed by this private key` (all 3) | PASS |
| App payout check | wrong destination | checker refuses | refused: unexpected destination | PASS |
| | wrong amount | checker refuses | refused: buyer 8.9991 vs agreed 6 | PASS |
| | partial payout, change left in escrow | checker refuses | refused: unexpected destination (change) | PASS |
| | wrong destination signed by 2 and submitted | consensus accepts it | tx `04f723b0…c781` confirmed | PASS (shows the app check is the only guard) |
| Tamper | sign tampered tx set | rejected | `-34 Failed to parse multisig tx data` | PASS |
| | submit tampered signed tx | rejected | `-34 Failed to parse multisig tx data` | PASS |
| Duplicate | resubmit same signed tx | no second spend | same hash returned, one tx on chain | PASS |
| Double-spend | sign conflicting payout of same escrow | refused | wallet refused: `is marked as spent` | PASS (wallet level; see below) |
| Missing participant | arbitrator offline; buyer+seller sync and spend | accepted | tx `480a9834…8745` | PASS |
| Stale state | second spend without re-sync | refused | `-16 No transaction created` | PASS |
| | after re-sync | accepted | tx `ccacb522…bbd1` | PASS |
| Unlock | spend deposit with < 10 confirmations | refused | `-37 not enough unlocked money` | PASS |
| | spend more than escrow | refused | `-17 not enough money` | PASS |
| Reopen | close and reopen all 3 | same address, ready, same balances | as expected; payout tx `9de6dad2…21d7` | PASS |
| Backup restore | restore pre-spend file backup | opens; balance stale until re-sync | opens, ready; showed 30 VEY (true 10) | PASS |
| | after 1 re-sync round | (observed) | balance correct, but proposal refused (`-16`) | observed |
| | after 2nd re-sync round | payout works | tx `8fadf218…bae5d` | PASS |
| Interruption | signer saved, killed, restarted | can sign | signed | PASS |
| | signer killed **without** saving imports | refuses; needs re-sync | `-35 … stale data: export fresh multisig data` | PASS |
| | proposer killed before submit | fully signed tx still submits | tx `606c7c4f…2267` | PASS |
| | node-b restarted | re-syncs | 877 = 877 | PASS |

Run totals: run 1 had 56/59 pass, run 2 had 3/9, run 3 had 23/23. Run 3
repeated the three areas that failed earlier (tamper/double-spend, restore,
interrupt) after the harness fixes below. The other areas passed in run 1
and were not re-run.

## Failures and what changed (not hidden)

1. **Run 1, tamper case.** The harness built the conflicting proposal before
   the signer signed the first one. The wallet then refused the first
   signature with "This signature was made with stale data". This is correct
   Monero-family behaviour, the same failure mode as Haveno issue #1949.
   Fix: sign first, re-sync, then build the conflicting proposal.
2. **Run 1, restore case.** After restoring a stale backup, one multisig
   sync round left the balance correct but proposals still failed. A second
   round fixed it. This is kept as a finding: **recovery code must re-sync
   until proposals succeed, not just once.**
3. **Run 1, interrupt case.** The test expected a signer killed without
   saving to still sign. It can't: imported multisig info lives only in
   memory until `store`. The expectation was wrong and the test now covers
   both saved and unsaved. Finding: **the exchange must save after every
   multisig import.**
4. **Run 2, all three cases.** Deposits weren't unlocked after a fixed
   11-block mine. Daemon logs show the transaction was mined late: Dandelion++
   holds a node's own transactions in a stem phase before fluffing them.
   This is a test-harness timing issue. Fix: `vey.settle()` mines until both
   nodes' pools are empty, then 11 more blocks.

## Still untested

> Update: the fixes and most of these items were tested afterwards. See
> `docs/PHASE3B-RESULTS.md`.

- **Daemon-level double-spend rejection.** The conflicting payout was
  refused by the signer's wallet before it reached a daemon. A daemon test
  needs a signer that hasn't seen the first spend.
- **Restoring a multisig wallet from its seed**, as opposed to restoring
  wallet files. The brief's question "does a recovery phrase alone restore
  pending trades?" remains **unanswered and must not be assumed**.
- **Kills during an RPC call.** Kills happened between calls, not during one.
- **Reorgs, long confirmation delays and fee spikes.**
- **Haveno's wallet patches.** Everything here ran on the unpatched
  Veylorah core.

Fee note: every payout fee was about 0.0018 VEY. With `subtract_fee_from_outputs`
the fee is split across recipients, so the checker accepts amounts within one
fee of the agreed value. Haveno's real payout check has its own fee-split
rules, and they must be reviewed in Phase 4.
