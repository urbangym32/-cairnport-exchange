# Phase 4 results: Haveno on the isolated VEY testnet

Isolated testnet only. Mainnet trading and real deposits are disabled (the
daemon refuses every network except VEY_TESTNET, scenario s9). No live VEY
hosts, real wallets or real funds were used.

This report lists every run, including the failed ones. A PASS row shows that
one sequence behaved as expected on one build; it does not prove a
requirement in general. The "Status" column says what was actually tested,
and the "Limitations" section lists what was not.

## What was tested, and on which build

The stack is one container running Haveno v1.13.0 (`6af6f0bd` plus
`patches/haveno/0001..0013`): a seed node, an arbitrator, alice (buyer) and
bob (seller), against two isolated VEY nodes (A and B) running the patched
wallet binaries. `build/haveno/HAVENO-BUILDS.txt` maps each Haveno build
(commit, patch range, jar SHA-256) to the run ids that used it. The run id
is the `run` field of each row in `evidence/phase4/results.jsonl`.

The Haveno patches were added one by one as the scenarios (and, for 0013,
an automated review of PR #2) found defects. After the last patch, **every
scenario was rerun on the final build (0001-0013)** as run 12. Earlier runs,
including their failures, are kept in the results file and summarised below.

| Scenario | What it does | Final run (0001-0013) | Earlier failures kept |
| --- | --- | --- | --- |
| s1 success | buyer, seller, arbitrator; normal trade to payout | run12: 9 PASS, 3 OBSERVED | run11 (0012): balance check counted a top-up that unlocked mid-run (harness) |
| s2 dispute BUYER | buyer wins a dispute after a normal payout was proposed | run12: 8 PASS | run1: test counted records, not allocations |
| s2 dispute SELLER | seller wins a dispute | run12: 8 PASS | none |
| s3 cancel | offer cancelled; funds released; take refused | run12: 5 PASS | run11 (0012): aborted, leftover offers kept funds reserved (test bug, fixed) |
| s4 crash | seller then buyer killed with SIGKILL mid-trade | run12: 10 PASS | none |
| s5a restore old data directory | seller's data directory restored from an older backup mid-trade | run12: 6 PASS, 3 OBSERVED (trade stalls safely; settled by dispute) | run4: detection read too early |
| s5b guard anchor lost | anchor deleted; signing stops; operator recovery | run12: 8 PASS | runs 2, 4, 5, 6 (patches 0007-0009) |
| s6 reorg | deposits unlocked, then a longer chain detaches them | run12: 10 PASS, 1 OBSERVED | runs 4, 7, 8, 9 (patches 0011-0012) |
| s7a daemon unresponsive at submit | node A paused during the payout submit | run12: 4 PASS, 3 OBSERVED | none |
| s7b payout unmined | payout left in the pool for 10 minutes | run12: 4 PASS | run3: concurrent tests mined it |
| s7c submit timeout / temporary rejection | injected twice each | run12: 3 PASS + 1 OBSERVED each | none |
| s8a sustained fee pressure | loaded blocks before and during a trade | run12: 4 PASS, **1 FAIL** (7 of 13 blocks loaded), 1 OBSERVED | runs 7, 8: same check; fee estimate never rose in any run |
| s8b fee cap refusal | payout fee above the cap refused, then trade completes | run12: 4 PASS | run7 (patch 0010) |
| s9 mainnet refused | daemon refuses XMR_MAINNET, XMR_STAGENET, XMR_LOCAL | run12: 3 PASS | none |
| s10a threshold above 10 | trade needing more than 10 confirmations waits for them | run12: 3 PASS | none |
| s10b offer above the cap | offer needing more than the cap is refused | run12: 3 PASS | none |
| s10c threshold above 30 | trade needing 37 confirmations is not unlocked by Haveno's 30-block finalization | run12b: 3 PASS | control on 0012: **unlocked at 31 of 37** (the defect patch 0013 fixes); run12: aborted, seller funds not yet unlocked (harness) |

Guard unit checks (`tests/phase4/guard_checks.sh`, run against the jar):
33/33 on the final build (`evidence/review-fixes/haveno-guard-checks-run7-final0013.txt`).
Earlier runs are kept beside it.

## Defects found by the scenarios, and the failed rows kept

Each defect was fixed in its own Haveno patch and its own commit; the rows
that showed it are still in the results file.

| Run (line) | Failed check | Cause | Fix |
| --- | --- | --- | --- |
| s2 BUYER run1 (29) | alice held a normal and a dispute payout record, both LIVE | test bug: the check counted records; both records carry the same allocation (same amounts, only one can confirm) | check counts live allocations; run2 and run7 pass |
| s5b run2 (70) | guard state read before Haveno loaded it | test timing | test waits; later runs pass |
| s7b run3 (96) | payout mined during the 600 s window | concurrent Python tests mined blocks | run scenarios one at a time; run7 passes |
| s5a run4 (123) | restore detected 17 s after the check | test timing | test waits; run7 passes |
| s6 run4 (139-141), run8 (339-341), run9 | no suspension after the reorg (run9: the idling seller only); buyer confirm accepted in runs 4 and 8 | the reorg watch ran only when the trade wallet's txs were polled | patches 0011 and 0012 (daemon-only check, also on every block for idle trades); see S6 below |
| s5b run4 (205) | no payout after recovery | seller sent a PaymentReceivedMessage without a payout after the guard refused | patch 0007 |
| s5b run5 (158) | recovery never applied | recovery was applied only inside the signer, which was no longer reached | patch 0008 |
| s5b run6 (204), run5 leftover (206) | no payout after recovery | stale-export loop on duplicate messages | patch 0009 |
| s8a run7 (285), run8 | blocks stayed loaded through the trade | run7: load not mined (most likely Dandelion++ stem embargo); run8: 12 of 16 loaded | retuned to 150 s blocks; still below the 80% the test asks for; fee estimate never rose (see S8a) |
| s6 run7 (289) | scenario aborted | my manual diagnostic reopened the miner wallet mid-run (harness interference) | not a Haveno defect |
| s8b run7 | trade stalled after the fee-cap refusal (seen in the log; stuck trade settled afterwards) | same payout-less message after any guard refusal | patch 0010 |

| s10c control on 0012 | deposits treated as unlocked before the requirement | Haveno's 30-block finalization ran before the per-trade requirement when it is above 30 (found by the automated review of PR #2) | patch 0013; s10c run12b passes |
| s3 run11, s1 run11, s10c run12 | aborted or balance check off | leftover offers, a top-up unlocking mid-run, unfunded seller (harness) | test fixed or rerun; rows kept |

Rows marked "row added afterwards" were written after a script aborted on a
timeout; each says so and names the log it was taken from.

## S6: reorganisation in a live Haveno trade

The scenario partitions node A from node B before the trade is taken,
records the common ancestor, lets the deposits unlock on A, records the old
tip and every block A accepted, mines a longer chain on B, reconnects, and
counts the detached blocks.

| Run | Build | Detached | Suspension | Buyer confirm while suspended | Resume | Result |
| --- | --- | --- | --- | --- | --- | --- |
| run4 | 0001-0006 | (not counted; older test) | neither party within 15 min | accepted | n/a | 3 FAIL kept |
| run7 | 0001-0009 | n/a | n/a | n/a | n/a | aborted by my own diagnostic (FAIL kept) |
| run8 | 0001-0010 | 25 (ancestor 14866, old tip 14891, new tip 14898) | neither party within 15 min | accepted (the seller's confirm then failed in the wallet: "not enough unlocked money") | passed without a suspension (test bug) | 3 FAIL kept |
| run9 | 0001-0011 | 21 | buyer in 2 s; seller never (idling, polled every 28 min) | refused | FAIL (seller never suspended) | 2 FAIL kept |
| run10 | 0001-0012 | 29 (ancestor 15747, old tip 15776, new tip 15783) | both within 5 s | refused | after re-confirming to 10 in the new chain | all PASS |
| run12 | 0001-0013 | 38 (ancestor 18708, old tip 18746, new tip 18754) | both | refused | after re-confirmation | all PASS |

Haveno's trade phase stays "deposits unlocked" through a reorg (phases never
move backwards). Settlement is blocked by the guard instead. Details and
what is not shown are in `docs/REVIEW-FIXES.md` section 1.

## S8a: sustained fee pressure

A load generator sends wallet transactions continuously while a trade runs
from offer to payout. Two runs, both kept.

| Run | Build | Loaded blocks | Fee estimate (normal tier, atomic/byte) | Payout fee | Recipient amounts |
| --- | --- | --- | --- | --- | --- |
| run7 | 0001-0009 | 1 of 9 (FAIL) | 1,200,000 throughout | 0.0103 VEY | agreed terms minus own fee share (PASS) |
| run8 | 0001-0010 | 12 of 16, about 597,000 weight units each (FAIL: the test asks for 80%) | 1,200,000 throughout | 0.0104 VEY | agreed terms minus own fee share (PASS) |

Run 7's blocks were empty because the generator's transactions were not
mined while they were held in the Dandelion++ stem phase (most likely
cause; not proven). Run 8 used slower blocks (150 s) and kept blocks loaded
for three quarters of the trade.

**What this does and does not show.** Under load, deposits unlocked, the
payout fee stayed under the cap, each recipient got exactly the agreed amount
minus their own share of the fee, and the guard's recorded allocation equals
the contract terms. But **the daemon's fee estimate did not rise** in either
run: blocks were full by count but stayed under the size at which VEY's
dynamic fee increases, so the test did not produce a sustained fee
*increase*. The effect of a higher fee on recipient amounts is covered by
the fee cap scenario (s8b: a fee above the cap is refused rather than taken
from the agreed amounts, and the trade completes after the cap is restored)
and by the exact fee-split check that every completed trade runs. A fee
increase driven by the chain itself remains untested.

## Wallet-layer review tests (`tests/review_fixes.py`)

Results in `evidence/review-fixes/results.jsonl`, runs r1-r4. Details per
fix in `docs/REVIEW-FIXES.md`.

**300-block reorganisation (`deepreorg`, review fix 1).**

| Run | Detached | Result |
| --- | --- | --- |
| r4 | 302 of 302 | chain switch PASS; then wallets refused to refresh ("reorg exceeds maximum allowed depth", wallet2 stops at 100 blocks) and the case aborted (FAIL kept) |
| r5 | 300 of 300 | refusal handled by rescanning; deposit paused and re-confirmed (PASS). FAIL kept: a test bug (expected every wallet to refuse) and a multisig wallet that reports "not yet finalized" after a hard rescan until it is reopened |
| r6 | 300 of 300 | 6/6 PASS: ancestor 15822, old tip 16122, new tip 16135; refusal, rescan and reopen; deposit `PAUSED_REORG`, then `FINAL` with `reorgs=1`; payout confirmed |

The deep reorgs on node A also stopped the Haveno nodes' main wallets (rows
`p4-deepreorg-aftermath`); they were recovered by moving the wallet caches
aside and restarting. Reorgs deeper than 100 blocks are therefore
fail-closed but need an operator; see REVIEW-FIXES section 1.

## Requirements: status

"Status" describes what was tested. None of these is marked complete only
because a row says PASS.

| # | Requirement | Status |
| --- | --- | --- |
| 1 | Restored wallet and guard must not allow a conflicting payout; stop signing when state is unknown | Restored data directory: detected, wallet stale, no conflicting payout (s5a). Lost or corrupt guard: signing stops until operator recovery with the escrow proven unspent (s5b, guard checks). **Not protected:** restoring the wallet and every guard copy to a backup taken before a signed payout is broadcast, and wallet copies on another host (OBSERVED, REVIEW-FIXES section 3). |
| 2 | Permanent rejection vs uncertain or temporary; a timeout never releases funds or authorises another payout | Classification in the guard (12 guard checks), submit timeout and temporary rejection injected in a live trade (s7c), daemon paused at submit (s7a), payout left unmined (s7b); all rerun on the final build. |
| 3 | Confirmation formula documented; 58 is a configured threshold; reorgs detected and settlements suspended | Formula and assumptions in `docs/CONFIRMATIONS.md`. Threshold above 10 (s10a), above Haveno's 30-block finalization (s10c; the control run on the 0012 build unlocked at 31 of 37, fixed by patch 0013), cap (s10b). Reorg detection in Haveno failed in s6 runs 4, 8 and 9 and was fixed by patches 0011-0012; runs 10 and 12 passed: both parties suspended within seconds of a 29- and a 38-block reorg and resumed only after re-confirmation. Reorgs deeper than 100 blocks stop the wallets entirely (see below). |
| 4 | Buyer, seller, arbitrator workflows: success, disputes, cancellation, crashes, backup recovery, delayed transactions | All present (s1-s7, s10), all rerun on the final build (run 12). Crash test kills the process mid-trade; it does not show a kill during a specific disk write (the guard's own writes are instrumented in the guard checks). |
| 5 | Sustained fee increases; fee changes cannot change agreed recipient amounts | Fee cap refusal and recovery (s8b). Recipient amounts equal agreed terms minus each party's share of the fee in every completed trade (`payout_check`). Under load (s8a) amounts stayed exact, but the daemon's fee estimate never rose, so **a chain-driven sustained fee increase was not produced or tested**. |
| 6 | Earlier failures preserved; diff, commits, build instructions, scripts, raw results and limitations exported | This file, `docs/REVIEW-FIXES.md`, the raw JSONL files, and the review bundle. |

## Limitations

- **Mainnet suitability is not established.** The confirmation multiple, minimum and
  cap have not been checked against VEY's mainnet hash rate or rental prices.
- **Full local rollback** (wallet plus every guard copy) before a signed payout is
  broadcast, and wallet copies on another host, are not detectable locally.
- **Direct wallet-rpc access** on the host bypasses the guard; production needs
  RPC login and host restriction.
- **wallet2's own file write** is not instrumented for crash tests.
- **Reorgs** deeper than tested, and a reorg racing a payout broadcast, were not
  tested. Haveno's trade phase does not move backwards after a reorg; the guard
  blocks settlement instead.
- **Restoring a whole data directory mid-trade** is safe but stalls the trade;
  it needs a dispute to finish (s5a, settled by `settle_stuck.py`).
- **Seller confirm** does not retry by itself after a lost daemon connection (s7a).
- **apt package inputs** for the images are recorded but not pinned.
- The scenarios ran one at a time on one host. Concurrency between trades was not tested.

## How to rerun

See `docs/TESTNET.md` (stack setup and scenario commands) and the "Test
commands" section of the review bundle. Summary of every row:

```
python3 -I tests/summarise_results.py evidence/phase4/results.jsonl evidence/review-fixes/results.jsonl
```

The output at the time of writing is in `evidence/phase4/SUMMARY.md`.
