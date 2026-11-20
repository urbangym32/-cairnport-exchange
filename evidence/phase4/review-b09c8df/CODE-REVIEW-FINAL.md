# Final code review: Haveno patch 0034 for s8b (0034c, haveno commit 19fb9a6)

Agent: msitarzewski/agency-agents "Code Reviewer" (engineering/engineering-code-reviewer.md), read-only (no edits,
builds, test runs, network or git writes). Final pass of three: first cut 60fbc61, 0034b a7f1add, 0034c 19fb9a6.
Copied verbatim from the agent's report; line numbers refer to CairnportTradeSafety.java at 0034c.

## Verdict

**Code: approve for continued isolated-testnet testing. Docs: two corrections needed (D1, D2) before the record is final. Mainnet stays on hold.**

s8b is fixed, with its cause confirmed before the fix. All three owner constraints are met: witness protection against old backups and conflicting payouts is preserved (the fork and catch-up checks, plus live s20 backup and s12 old-backup), no counter reset, and no "accept whichever is newer" outside the unchanged, operator-gated recovery path. Every crash point the owner asked for passes live; at class level only the ack-saved crash immediately after a payout record is still missing (m1, partly fixed). Remaining code items are minor or info and all fail closed: m4 (untested), m5, i1, i4.

## Evidence verified

- **Cause confirmed before the fix:** `repro-ack-lag-0033.txt` shows 0033 going to RECOVERY REQUIRED with "local seq 4 saved ack 1 | witness seq 2", both with the witness unreachable at restart and with a restart that drops `-Dcairnport.witnessUrl`. Live, the 0033 reproduction `p4-s20-unreachable-repro0033` FAILs as expected at "seller guard after restart: no recovery required"; the FAIL row is kept. The same repro on 0034c signs in both variants (`repro-ack-lag-0034c.txt`).
- **Class level:** `guard-checks-0034c.txt` 108 PASS / 0 FAIL (jar 2b49acb0, matching `hook-checks-0034c.txt` 15/15). The fixes are shown to be real: `guard-checks-0034-firstcut.txt` fails exactly the 4 fork and catch-up checks (M1), and `upgrade-check-0034b.txt` fails the upgrade check (N1) using a real 0033 jar. On 0034c the upgrade passes (`guard-checks-0034c.txt` lines 113-115).
- **Live on 0034c** (`LIVE-RESULTS.md`, checked against `results.jsonl`): every check PASS for s20 crash at witness-before-put, witness-accepted and ack-saved; over-cap refusal, kill and restart; no witness setting; backup restored after the crash; witness down across a restart (`p4-s20-unreachable-fix0034cc`, where the raw row shows local seq 9, saved ack 4, witness seq 5 and offered [4..9]: exactly the s8b pattern, now resuming); s8b; s12 old backup; s19 restart; s16 spend. One harness FAIL (`p4-consolidate-fix0034c`, 114 -> 117 outputs), followed by `-fix0034cb` PASS (117 -> 5).

## Safety argument (final state)

Each state that may reach the witness is recorded as `{seq, digest}` in the same atomic anchor and mirror write, before the PUT (lines 480-495, and 340-358 for unrecorded states). On load, at signing, or after a 409, the witness is accepted only if:
- it equals the saved acknowledgement (line 318),
- it is the current state with the same digest (line 319), or
- it is a recorded state with exactly the same seq and digest, where `witnessAcked < seq <= local seq` (lines 323-333).

The digest is SHA-256 of payouts, seq and a random 16-byte saveId per save (lines 406-417). Two copies of the same snapshot (an old backup, or a clone) therefore diverge from their first save after the split, and neither can claim the other's state. A file written by 0033 has no saveId and keeps the payouts-only digest. That reproduces 0033's own match exactly, so trades in flight upgrade without recovery and nothing is weakened.

There is no path to two conflicting payouts. A payout is released only after the witness accepts it, the witness's compare-and-set orders concurrent writers, and the loser's re-read can only match states it wrote itself, so it goes to recovery. There is one retry only, and a second 409 also goes to recovery.

## Findings (all passes, final status)

| ID | Pass | Severity | Final status | Location | Issue | Resolution / remaining action |
|---|---|---|---|---|---|---|
| M1 | 1 | major | **fixed** | lines 152-166, 406-417, 480-483 | The digest covered only payouts. A backup or fork with the same payouts that caught up by local saves matched the witness state, signed, and forced the live copy into recovery. | 0034b added a random saveId to the digest, and the comment was corrected. Proven by the first-cut FAIL followed by 0034b/c PASS on "fork before any payout" and "backup caught up by local saves". Live: `p4-s20-backup-fix0034c` and `p4-s12-witness-fix0034c` PASS. |
| N1 | 2 | major (upgrade, fail-closed) | **fixed** | line 409 (`digest()`) | The 0034b digest never matched a 0033 file whose acknowledgement lagged, which is the normal state after any 0033 shutdown. Every in-flight witnessed 0033 trade would go to RECOVERY REQUIRED on its first load. | 0034c uses the legacy payouts-only digest when `saveId == null`. `saveLocal` always sets a saveId, so only unmodified 0033 files take this path, at 0033's own strength. Proven by `upgrade-check-0034b.txt` FAIL and `guard-checks-0034c.txt` lines 113-115 PASS. A backup from the 0033 era is still blocked (line 115). |
| m1 | 1 | minor | **partly fixed** | `guard_checks.sh` payout-record section; `GuardChecks.java` `-DarmBeforeRecord` | The original crash matrix only halted at the save during load, never around the payout record. | Crashes at witness-before-put and witness-accepted now hit the PUT in `recordPayout`. All checks pass: the record is kept, the same allocation is re-signed, a conflicting allocation is refused, and older copies are blocked. **Still open:** no ack-saved crash after a payout record, and no witness-down or no-setting restart variants of the payout-record crashes. Live s20 covers all three stages at the confirm-payment step, but the arm file catches the first matching PUT, which is not necessarily the payout record's. |
| m2 | 1 | minor | **fixed** | `guard_checks.sh` | No test of a backup catching up by local saves. | Test added. It detects the first cut (FAIL) and passes on 0034b/c. |
| m3 | 1 | minor | **fixed (live only)** | s20 `refused` | No test of a crash after an over-cap refusal. | `p4-s20-refused-fix0034c`: refusal, nothing published, kill, restart with no recovery, exactly one payout; `p4-s8-fix0034c` PASS. There is no class-level equivalent. That is acceptable because the fee check does not touch guard state. |
| m4 | 1 | minor | **partly fixed** | lines 345-357, 481 | At the 1024 recorded-state cap, background saves never re-read the witness and logged the skip on every save. | 0034b re-reads the witness and prunes on a match. 0034c rate-limits that re-read to once per 60 s and logs only once while the message is the last event. **Still open:** the cap has no test, and it cannot be overridden for testing. |
| m5 | 1 | minor | **open** | lines 297-301, 340, 402-404 | `witnessedBefore()` has no operator override for retiring a witness, and operator recovery does not clear it. Because the flag is per trade, a backup from before the witness was used, or a hand-edited anchor plus mirror, gets past it. | Not fixed in code; it fails closed. Document the procedure for retiring a witness, or add a logged operator flag. Consider a node-level "witness required" marker in the anchor root. **Not listed in the docs' limitations (D2).** |
| m6 | 1 | minor | **fixed** (no test drives it) | line 376 | No halt hook after the re-PUT on the 409 path. | Hook added. No guard check crashes through the 409 path (optional). |
| i1 | 1 | info | **open** | line 318 | `w.seq == witnessAcked` is accepted without a digest check, so a witness that lost its data while `witnessAcked == 0` is accepted. This predates 0034. | Not fixed. It is narrow. Optional: when the trade has used the witness, treat a 404 or seq 0 as a mismatch. Should be listed in the limitations (D2). |
| i2 | 1 | info | **fixed** (via N1) | | Compatibility with guard files from before 0034. | Covered by the legacy-digest path and the upgrade check. A trade already stuck in RECOVERY on 0033 (the original s8b trade) is correctly not healed automatically and needs operator recovery. |
| i3 | 1 | info | **no action** | lines 361, 364, 376, 495-496, 536-550 | Placement of the test halt hooks and the arm-file gate. | Correct. Hooks are gated to VEY_TESTNET with a TESTNET daemon (hook checks 15/15). |
| i4 | 1 | info | **open (accepted)** | `witnessPut`, `witnessMatches`, `offered` | Correct today because every caller holds the lock, but nothing enforces it. Network calls run under the lock: up to 2 GETs and 2 PUTs on the 409 path, plus one GET per minute at the cap. | Not fixed. Optional: `assert Thread.holdsLock(this)`. |
| D1 | 3 | minor (record accuracy) | **open** | `docs/PHASE4-RESULTS.md` l.356-357 | The test table contains unfilled placeholders: "s10c with suitable inputs: RERUN_S10C" and "s8a, s8c: RERUN_S8AC". These are not honest statuses, and the owner asked for passed, failed, expected refusals and blocked to be kept separate. | Replace each with "not yet run (pending)" or with the actual run id and result. The consolidation s10c needs is done (`p4-consolidate-fix0034cb` PASS), but s10c itself has no row yet. |
| D2 | 3 | minor (limitations) | **open** | `docs/PHASE4-RESULTS.md` "Limitations" and requirement 1; `docs/FEE-REVIEW.md` "Remaining limitations" | Neither limitations list states what 0034 leaves open: m5 (no witness-retirement override; the per-trade flag can be bypassed by a pre-witness backup or a local edit), i1, m1's missing ack-saved crash after a payout record, and m4's untested cap. The test table's wording ("crash at … ack-saved …; crash while recording the payout") can be read as covering ack-saved after a payout record, which it does not. FEE-REVIEW is about fees, so leaving the witness items out of it is defensible. | Add these items to the PHASE4 Limitations section and qualify the guard-checks row. The other 0034 claims match the evidence. |
| D3 | 3 | info | **open** | `docs/PHASE4-RESULTS.md` "Failed runs kept" paragraph | No rows are actually kept for these runs. `p4-s20-unreachable-fix0034c` has only 5 OBSERVED "take offer retried" rows, and `-fix0034cb` has none in `results.jsonl`. The harness FAIL `p4-consolidate-fix0034c` (114 -> 117 outputs) is in `LIVE-RESULTS.md` but not mentioned in the doc. | Reword as "aborted before any check (no FAIL rows)" and list the consolidate FAIL with its passing rerun. |
| D4 | 3 | info | **open** | `docs/PHASE4-RESULTS.md` summary table "Blocked / not run" | The summary still lists the s19 restart and s16 spend reruns as blocked. | They have now passed on 0034c and 0034cb, both runs passing every check. The doc says the first run hit "arbitrator not initialised" during the restart at the end, which is not visible in the rows. Add a cross-reference, or move them once the record is final. |

## Doc claims checked and found accurate

- The two-part cause, the repro files, and the kept live 0033 FAIL.
- The fix description, including the legacy-digest note and the attribution to reviewer rounds 1 and 2.
- Guard checks 108/108 and hook checks 15/15 on 0034c.
- Every live PASS claimed for s20, s8, s12, s19 and s16. The s20 unreachable figures ("saved ack 4, witness 5, local 9") match the raw row.
- The existing limitation "a crash between signing and the witness write leaves it behind" is still true and still stated.

## Not covered by this review

The other items in the owner's instructions remain open in the docs: restoring arbitrator readiness after the deep-reorg test, the two incomplete timing-case reruns, and the s10c large trade with suitable inputs.
