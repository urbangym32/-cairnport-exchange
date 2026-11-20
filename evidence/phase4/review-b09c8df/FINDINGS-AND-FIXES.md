# Review of b09c8df: findings and fixes

Final commit: see the PR head (this file is part of it). Haveno patch 0034 = commit 19fb9a6, daemon jar 2b49acb0…,
seednode c8e018fb…. Isolated testnet only; exchange mainnet on hold.

## Dave's items

| # | Asked for | Done | Evidence | Status |
| --- | --- | --- | --- | --- |
| 1 | Prioritise s8b; confirm the cause before the fix | Cause: the witness acknowledgement was saved one save late, so any save that missed the witness (witness unreachable at a restart, or a restart without the witness setting, which the old s8b harness did) left the copy unable to recognise its own state. Witness log: no request between seq 5 (10:54:15) and 11:00:31 | `repro-ack-lag-0033.txt` (2/2 FAIL on 0033), live `p4-s20-unreachable-repro0033` FAIL | Confirmed |
| 2 | Keep protection against old backups and conflicting payouts; no counter reset, no "newer wins" | 0034: states offered to the witness recorded in the same write; witness accepted only when it holds exactly one of them (seq above the saved ack, not above the local seq, same digest); digest includes a random id per save; legacy digest for 0033 files; refusal to sign a witnessed trade without the witness | Guard checks 108/108 (`guard-checks-0034c.txt`); fork and backup-catch-up checks FAIL on the first cut; s20 backup and s12 PASS live | Fixed |
| 3 | Crash before/after the witness accepts, before/after the ack is saved, after an over-cap refusal | Halt hooks witness-before-put, witness-accepted, ack-saved (testnet-gated) | Class level: 3 stages x 3 restart modes + payout-record crashes; live `p4-s20-halt-*`, `p4-s20-refused` PASS | Fixed (gap: no ack-saved crash right after a payout record at class level) |
| 4 | Legitimate restart resumes; old backup and conflicting payout stay blocked | | Live: s20 crash x3, witness down, no setting, over-cap refusal: each one payout; s20 backup and s12 blocked with one payout | Fixed |
| 5 | Restore arbitrator readiness; rerun the two timing cases, unresolved until they pass | Restart helpers (s15, s16) wait for the old process to exit before starting; the cause was a start while the old arbitrator still ran | `p4-s19-restart-fix0034cb`, `p4-s16-recovery-seller-spend-fix0034cb` PASS (rc 0) | Resolved |
| 6 | s10c: keep the fee cap; record the refusal as expected; show a large trade with suitable inputs | Cap unchanged. Seller wallet consolidated (117 -> 5 inputs, all subaddresses) and topped up | `p4-s10c-fix0034cc` PASS: 480 VEY, 40 confirmations, payout correct | Done |
| 7 | Correct the summary: passed, failed, expected refusals, blocked | `docs/PHASE4-RESULTS.md` full-suite table rewritten into those categories; s8 no longer implied passed | | Done |
| 8 | Reviewers check the focused fix and evidence | Code Reviewer and AppSec, 3 passes each on the then-current build; final pass on 0034c with live evidence and docs | `CODE-REVIEW-FINAL.md`, `APPSEC-REVIEW-FINAL.md`, `AGENT-REVIEWS.md` | Done |

## Reviewer findings fixed in this round

| ID | Finding | Fix |
| --- | --- | --- |
| M1 (both) | Payouts-only digest: an old backup or clone with no payouts yet could take the live copy's witness state | Random id per save in the digest (0034b) |
| N1 (Code Reviewer) | Digest change would stop in-flight 0033 trades on upgrade | Legacy digest for files without a save id (0034c) |
| m1, m2, m3 | Missing tests: payout-record crash, backup catch-up, over-cap crash | Added (class level and live) |
| m4 / L2 | Cap path never re-read the witness; noisy log | Re-read at most once a minute; log once |
| m6 | No halt after the 409 re-PUT | Added |
| L4 | Evidence without jar hash or commit | Headers added |
| D1-D4 | Doc placeholders, overstated wording, missing limitations | Corrected |

## Other results in this round

| Case | Result |
| --- | --- |
| s8a (`p4-s8ac-fix0034cc`) | Expected refusal: deposit fee 0.44 VEY over the 0.05 VEY limit under top-tier load; stopped before any deposit |
| s8c (`p4-s8c-fix0034c`) | PASS |
| s8b (`p4-s8-fix0034c`) | PASS |

## Still open (not fixed; fail closed)

- M2: "witness required" is per trade in local state; bypass needs an old backup or edits of both guard files plus dropping the setting. Needs a node-level policy before mainnet.
- M3: witness not pinned or authenticated to the node; shared-token mode lets nodes write each other's records.
- L1 / i1: a match on the saved acknowledgement checks no digest; witness payout records not append-only.
- L2 / m5: a trade stays bound to its witness; no break-glass or retirement procedure.
- m1 gap: no class-level ack-saved crash right after a payout record; m4: the offer cap is untested; L5: one check asserts only "refused".
- The 0033 s8b trade `fnYvAOkm` stays in RECOVERY REQUIRED (needs operator recovery).
- Earlier open items from previous rounds are unchanged (`docs/FEE-REVIEW.md`, "Remaining limitations").
