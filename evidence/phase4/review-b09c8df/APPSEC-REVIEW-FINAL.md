# AppSec review of Haveno patch 0034 (s8b fix): final report

Agent: msitarzewski/agency-agents "AppSec Engineer" (security/security-appsec-engineer.md), read-only. Three passes:
first cut, 0034b (a7f1add), 0034c (19fb9a6, final). Isolated VEY testnet only; mainnet on hold. Copied verbatim from
the agent's report.

**Method:** read-only throughout. I read the code, tests, evidence and docs. I ran nothing; every result below comes from reading the code and the recorded evidence.

**Material reviewed (final pass):**
- `/tmp/claude-0/p34/diff-0034.txt`
- `CairnportTradeSafety.java`, `CairnportTestHooks.java`
- `tools/witness/witness.py`
- `tests/phase4/guard_checks.sh`, `GuardChecks.java`, `s20_witness_ack.py`, `repro_ack_lag.sh`, `HookChecks.java`, `check_test_hooks.sh`
- `evidence/phase4/review-b09c8df/*` (including `LIVE-RESULTS.md`), `evidence/phase4/results.jsonl`
- `docs/PHASE4-RESULTS.md` ("Review of b09c8df"), `docs/FEE-REVIEW.md` ("Remaining limitations")

## Final verdict

**0034c does not weaken any protection 0033 had. It fixes s8b at its confirmed cause and adds one protection.**

- **Cause confirmed.** 0033 saved the witness acknowledgement one save late, so any save that did not reach the witness left a legitimate copy unable to recognise its own state at the witness. Evidence: `repro-ack-lag-0033.txt` and the live `p4-s20-unreachable-repro0033` both FAIL. The same cases PASS on 0034c, at class level and live (`p4-s20-unreachable-fix0034cc`).
- **Old-backup and clone protection is preserved at 0033 strictness.** The per-save random `saveId` (16 bytes, SecureRandom) makes the digest SHA-256(payoutsJSON | seq | saveId). An entry in `witnessOffered` therefore matches only a state this copy wrote, or a state in the exact snapshot both copies share. The first write by either copy after a split sends the other to RECOVERY, as under 0033.
- **Conflicting-payout protection is preserved.** `recordPayout` still requires a compare-and-set write accepted by the witness before anything is released.
- **Owner constraints are met.** No counter reset. The witness is accepted only when its seq is above the saved acknowledgement and at or below the local seq, with an exact (seq, digest) match. "Newer wins" is never used.
- **Added protection.** A trade the witness has protected refuses to sign when the node runs without `-Dcairnport.witnessUrl`. 0033 had no such refusal.
- **Evidence.**
  - Guard checks: 108/108 on 0034c. The first cut failed the fork and catch-up checks (4 FAIL), and 0034b failed the upgrade check.
  - Hook checks: 15/15.
  - Live s20 cases on 0034c, all PASS: a crash at each of the three stages, an over-cap refusal followed by a kill, a restart without the witness setting, a backup taken at the crash, and an unreachable witness.
  - Live reruns of s8b, s12, s19 and s16: PASS.

What remains open are existing limitations (M2, M3, L1, L2) that need fixing before mainnet, and minor test and documentation items. None of them blocks continuing on the isolated testnet.

### Pass-3 question: can an attacker strip `saveId` to force the legacy digest?

**No useful gain.**

1. Stripping it requires a consistent edit of both the anchor and the mirror. That level of access already allows the stronger L1 bypass: setting `witnessAcked` to the witness seq.
2. The legacy form affects only `digest()`, which is used in the current-seq comparison. Entries in `witnessOffered` keep their stored new-format digests. Any witness record written by 0034 has a new-format digest, so a stripped state matches less and forces itself into RECOVERY.
3. A stripped state never reaches the witness: `saveLocal` always sets a fresh `saveId` before any offer or PUT.
4. An unmodified 0033-era backup restored after the upgrade gets exactly 0033's matching rules (the acknowledged seq, or the current seq with a payouts-only digest), and only for its first load check. Once the live copy has written under 0034, the witness record is in the new format and the backup cannot match by digest. Confirmed by the fork and old-backup checks ("0033-era backup, conflicting allocation, blocked": PASS).

The legacy branch therefore reproduces 0033 behaviour exactly, for one load. It weakens nothing relative to 0033.

## Findings: all passes, final status

| ID | Severity | Issue | Exploit precondition | Recommendation | Origin | Final status (0034c) |
|---|---|---|---|---|---|---|
| M1 | Medium | In the first cut, the digest covered payouts only, so it was the same constant before any payout. Two copies of one snapshot (an old backup or a clone) accepted each other's witness writes. In the guard checks, a backup that caught up by local saves **signed and locked the live copy out** (`guard-checks-0034-firstcut.txt`). | A backup or clone runs against the witness before any payout | Add a per-save random id to the digest | New in the 0034 first cut | **Fixed** (`saveId` in 0034b/c; the fork and catch-up checks FAIL on the first cut and PASS on 0034b and 0034c) |
| M2 | Medium | The no-witness refusal (`witnessedBefore()`) is decided from local state. It can be bypassed in either of two ways, each combined with dropping `-Dcairnport.witnessUrl`: a backup taken before the first save with the witness configured, or a consistent edit of anchor and mirror that clears `witnessUsed`, `witnessAcked` and `witnessOffered`. | Local write access or an old backup, plus control of startup flags | Make the witness a node-level policy on VEY (refuse to create, take or sign a trade without one), or keep a witness-required marker plus the witness identity outside what Haveno's backups cover | Existing (0033 had no refusal at all; 0034 partly mitigates) | **Open**; documented |
| M3 | Medium | The witness URL and identity are not pinned, and the witness is not authenticated to the node. A fake witness can be set by a flag or reached over plain http. In `--token-file` shared-token mode, any node can read and write the other nodes' records, which allows a denial of service or records injected into an operator-recovery merge. | Control of flags or the network path, or holding the shared token | Pin the URL and server key in the anchor at trade init; use pinned TLS or witness-signed responses; make `--node-tokens` mandatory | Existing | **Open**; documented |
| L1 | Low | A match on the saved acknowledgement (`w.seq == witnessAcked`) compares no digest. The witness accepts any payouts list on a valid compare-and-set, so a consistently edited state can overwrite the witness record with fewer payout records. | Local write access to anchor and mirror | Persist `witnessAckedDigest` and compare it (cheap now that digests are unique); make LIVE payout records append-only in `witness.py` | Existing | **Open**; documented |
| L2 | Low | Fail-closed availability. A trade saved once with the witness configured is bound to that witness permanently. While the witness is down, signing and operator recovery both refuse, and there is no break-glass path. The cap-skip log was conditional. | Long or permanent witness outage | Document as intended, or add an operator-only break-glass that still requires the escrow-unspent check; always log the cap skip | Existing (the logging part is new) | **Partly fixed**: the cap re-read happens at most once per 60 s and the skip is always logged. The binding and the lack of break-glass remain by design; documented |
| L3 | Low | Test and evidence gaps: backup tests ran only after a payout; no live s20 evidence; no negative test for M2; the 1024-offer cap is untested | n/a | Add the tests and runs | Pass 1 | **Mostly fixed**: fork, catch-up, payout-record crash and upgrade checks added; live s20 all PASS on 0034c. **Open**: no M2 negative test, and the cap is untested (documented as reviewer m4) |
| L4 | Low | Evidence files had no jar hash or commit | n/a | Put the hash and commit at the top of each file | Pass 2 | **Mostly fixed**: the guard, hook and upgrade files now carry jar sha256 values. Remaining: the 0034c headers say "(0034c)" without the commit id 19fb9a6. The old 0033 jar `c4966a58` is labelled "(0033)" in `upgrade-check-0034b.txt` but "0033 first cut, same witness code as 0033 final" in `guard-checks-0034c.txt`; I did not verify that claim |
| L5 | Low | The checks "payout record/<stage>: copy from the crash ... blocked" only assert `refused(` | n/a | Assert the witness-mismatch reason | Pass 2 | **Open (cosmetic)**: the 0034c output does show the witness-mismatch reason, but the assertion would also accept a refusal by the local one-allocation rule |
| I1 | Info | `haltArmFile` deletes the file at its path when it fires. It is gated by CairnportTestHooks (VEY_TESTNET plus a TESTNET daemon) and listed in HookChecks (19/19). `-DarmBeforeRecord` is a harness-only property | Testnet plus flag control | Optionally restrict the path to a temp directory | New hook | **Open, accepted** |
| I2 | Info | With the first-cut digest, the payout-conflict guarantee depended on the `at` timestamp being part of the digest | A future refactor | Remove that dependency | Pass 1 | **Fixed** by `saveId` |
| I3 / N1 | Info, functional | 0034b changed the digest format, so a 0033 trade in flight with a lagging ack went to RECOVERY on upgrade (`upgrade-check-0034b.txt` FAIL) | A 0033 trade in flight at upgrade time | Use the legacy digest when `saveId == null` | Pass 2 (I3); Code Reviewer N1 | **Fixed** in 0034c (upgrade checks PASS). Stripping `saveId` gives an attacker nothing (see the pass-3 analysis above) |
| I4 | Info | A backup taken at a crash shares that snapshot's offers and `saveId`s with the live copy. Both can match until one of them writes, and the first write after the split decides. This is the same history and behaviour as 0033 | n/a | None | Inherent | **Accepted** (the backup-after-crash checks and the live `p4-s20-backup-fix0034c` show the backup stays blocked) |
| D1 | Low, docs | PHASE4-RESULTS says "another copy of the same snapshot (old backup, clone) never matches". That overstates it (see I4) | n/a | Reword to "never matches a state the other copy wrote after the snapshot" | Pass 3 | **Open** |
| D2 | Low, docs | The PHASE4-RESULTS section "Review of b09c8df" states "A trade the witness has protected is refused for signing while no witness is configured" with no qualifier. The M2 and M3 limits appear only in FEE-REVIEW | n/a | Add a one-line pointer to M2 next to that bullet | Pass 3 | **Open** |
| D3 | Low, records | (a) The placeholders `RERUN_S10C` and `RERUN_S8AC` in the Tests table are unfilled, so s10c and s8a/s8c are still unresolved and must not be counted as passed. (b) The docs list `p4-s20-unreachable-fix0034c` and `-fix0034cb` as "failed runs kept", but `results.jsonl` holds only OBSERVED infra rows for the first and no rows at all for the second. (c) The harness FAIL `p4-consolidate-fix0034c` appears in LIVE-RESULTS.md but is not mentioned in the docs | n/a | Fill in the placeholders or mark them pending; record the stopped runs as FAIL or reword "kept"; mention the consolidation FAIL | Pass 3 | **Open** |

## Do the docs state M2, M3, L1 and L2 accurately?

**`docs/FEE-REVIEW.md` "Remaining limitations": yes, accurately, with one wording nit.**
- M2 is correct. More precisely, "before the first witness write" means "before the first save made while the witness was configured", because an offered entry alone makes `witnessedBefore()` true.
- M3, covering both the unpinned, unauthenticated witness and the shared-token mode, is correct.
- L1 is correct.
- L2 is correct ("by design, fail closed").
- The untested cap and the in-flight s8b trade `fnYvAOkm` needing operator recovery are both correctly listed.

**`docs/PHASE4-RESULTS.md`: M2, M3, L1 and L2 are not stated in the "Review of b09c8df" section** (see D2).
- The older text at lines ~169-174 is still true: "the witness only helps if its operator is not the party restoring... authenticated per node". It covers only part of M3; pinning the witness and authenticating it to the node are not mentioned.
- The fix bullets overstate what `saveId` guarantees (D1).

## Summary for the record

- **Fixed:** s8b (cause confirmed), M1, I2, I3/N1.
- **Partly fixed:** L2 (logging and re-read), L3, L4.
- **Open, existing, documented:** M2, M3, L1, L2 (by design).
- **Open, minor:** L5, D1, D2, D3, I1.
- **Weakening relative to 0033:** none.
- **Recommendation:** continue on isolated testnet. Keep s10c and s8a/s8c unresolved until their reruns are recorded. Resolve M2 and M3 before any mainnet consideration.
