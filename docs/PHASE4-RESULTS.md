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
Patches 0014-0015 (external rollback witness) came after run 12; the witness
cases, s1, s2 SELLER and s12 ran on that build (see "Remaining gaps closed").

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
| s8a sustained fee pressure | loaded blocks before and during a trade | run12: 4 PASS, **1 FAIL** (7 of 13 blocks loaded), 1 OBSERVED | runs 7, 8: same check. Earlier text said the fee never rose; that was wrong (see S8a) |
| s8c fee rise mid-trade | trade agreed with an empty pool, then sustained load until the payout | run1 (0013): 5 PASS, 1 OBSERVED; payout fee 3.84x the no-load fee | none |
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
| s8a run7 (285), run8 | blocks stayed loaded through the trade | run7: load not mined (most likely Dandelion++ stem embargo); run8: 12 of 16 loaded | retuned to 150 s blocks; still below the 80% the test asks for. (This row first said the fee estimate never rose; corrected in S8a) |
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
the contract terms.

**Correction.** Earlier versions of this file said the fee estimate "never
rose" and that a chain-driven fee increase was not produced. That was wrong.
The per-tier fee rates (1.2M, 4.6M, 19M, 230M atomic units per byte) did stay
the same, but Haveno pays at the wallet's default priority, and wallet2 moves
that from tier 1 to tier 2 when the pool has a backlog or the last 10 blocks
are over 80% of the full-reward zone (`adjust_priority`). Under load the
payout fee was 0.0103-0.0104 VEY against 0.0027 VEY with no load (s1 run12 on
the same code path): a rise of about 3.8x, which is exactly 4.6M / 1.2M.

## S8c: a fee rise between agreement and payout

s8c (`tests/phase4/s8_fees.py c`, run `p4-s8_fees-c-run1`, build 0001-0013)
agrees and funds a trade with an empty pool, then runs sustained traffic
(150 s blocks, 558 transactions) until after the payout.

| Check | Result |
| --- | --- |
| trade agreed and funded with an empty pool | PASS (0 pool transactions) |
| payout fee rose with the load | PASS: 10,391,400,000 against 2,703,600,000 no-load (3.84x) |
| recipient amounts = agreed terms minus own fee share | PASS (buyer 7.5929551, seller 0.9837687 VEY; fee split 5,195,700,000 each) |
| payout fee within the cap | PASS (cap 0.05 VEY) |
| guard allocation equals the contract terms | PASS |

So a fee increase driven by the chain itself, after the amounts were agreed,
was absorbed by the fee split and did not change the agreed amounts. Limits:
this is the wallet's tier step (3.8x), not a rise of the base fee rate
(that needs blocks above the 100-block median, which the generator did not
sustain), and the fee cap (s8b) is what stops a larger rise.

## Remaining gaps closed after review (patches 0014-0015)

**Rollback witness.** Patch 0014 adds an optional external witness to the guard
(`-Dcairnport.witnessUrl`, token from `-Dcairnport.witnessTokenFile`, patch 0015).
The witness (`tools/witness/witness.py`) is a monotonic counter per node and
trade: every guard save is written to it as a compare-and-set on the last
sequence number this copy saw acknowledged, and it fsyncs before replying. A
payout record must reach it before the signature or proposal is kept or sent.
Signing is refused while local state does not match it, or while it cannot be
reached. Operator recovery (escrow proven unspent) merges its payout records,
so an allocation recorded only at the witness still blocks a conflicting one.

| Test | Result |
| --- | --- |
| Guard checks, witness cases (`guard_checks.sh`) | run1 (0014): 3 FAIL kept, match patterns missed the `Cairnport:` message prefix, behaviour correct; run2 (0014) and run3 (0015, deployed jar): 41/41 PASS |
| ...old backup of the wallet dir and every guard copy restored | detected on load, signing refused; the same restore without the witness is not detected (control) |
| ...copy of the same backup on another host | refused |
| ...recovery | merges the witness record; the conflicting allocation is still refused |
| ...witness unreachable | signing refused |
| s12 live trade: seller's data directory and anchor restored together mid-trade | run1 aborted (witness container could not write its volume: harness defect, FAIL kept); run2 did not start (syntax error, FAIL kept); run3: 7 PASS, 1 FAIL. Detected (`local seq 5, last acknowledged 4, witness seq 7`), confirm refused, no payout; recovery applied with the witness records merged. The FAIL: no payout after recovery, because the restored data directory put Haveno's trade back before payment-sent and it did not relearn it (the s5a stall, not a guard refusal); settled by dispute (`p4-settle-stuck-witness-s12run3`) |
| s1 success and s2 dispute (SELLER) with the witness on | 11 PASS, 3 OBSERVED; 8 PASS |

What this does not cover: the witness only helps if its operator is not the
party restoring the backup. On testnet it is a container on the same host;
in production it must be held by another party (the arbitrator or a separate
service), authenticated per node (the shared bearer token here is testnet
only). A crash after signing but before the witness write leaves the witness
behind; the nonce rule (fresh multisig export after every wallet open) still
applies then. The trade still stalls after a whole data-directory restore and
needs a dispute.

**Direct wallet-rpc access.** Earlier docs said Haveno's wallet-rpc had no
login; that was wrong. s11 (`p4-s11-run1`) checked all 25 running Haveno
wallet-rpc processes: bound to 127.0.0.1, random per-instance login not in the
arguments and its config file deleted, 401 without or with wrong credentials,
unreachable from another host, environment and memory unreadable by another
uid (176 PASS). Residual: root or the Haveno uid can read the login from memory.

**Fee rise** and **apt pinning**: see S8c above and `evidence/remaining/pinning/RESULT.md`.

## Final gaps closed (Haveno 0016-0022, haveno-monero 0003, monero-java 0002)

Builds: Haveno 0001-0019 (daemon jar `1ac44446...`), then 0001-0021 (`682c2c1f...`) for the deep-reorg
fix, then 0001-0022 (`42b425e8...`, monero-java 0.8.65-vey2 `64fab9dc...`) for deposits under load; wallet-rpc `6a5c5eee...` (haveno-monero 0003; veylorahd and wallet-cli unchanged). Run ids end
in `-final0019*` or `-final0021`.

| Gap | Change | Result |
| --- | --- | --- |
| Trade stalled after a whole data-directory restore (s5a run12, s12 run3) | 0016: the buyer re-sends its signed PaymentSentMessage every few minutes (default 10, testnet 2) until the payout is published; a seller that has it ACKs again | s12 (data directory and anchor restored, witness on): 10 PASS, recovery then **payout without a dispute**, exactly one payout. s5a (data directory restored): 9 PASS, 1 OBSERVED, **payout without a dispute** |
| Witness credential shared by all nodes | Witness `--node-tokens` (stores only SHA-256 hashes); 0017: each node reads `witness-%n`; witness container described as run by a party other than the traders | s13: 8 PASS. No or wrong credential 401; bob's and the arbitrator's credentials get 403 on alice's records; stale write 409 |
| wallet-rpc login readable from memory by root or the Haveno uid | haveno-monero 0003: wallet-rpc calls `prctl(PR_SET_DUMPABLE, 0)`; Haveno container runs with `cap_drop: ALL` and `no-new-privileges` | s11: for every wallet-rpc, another process of the same uid and root in the container are refused (`/proc/<pid>/mem`); container root has empty effective and bounding capability sets. setup's binary check first FAILED because `/proc/<pid>/exe` is unreadable for a non-dumpable process (row kept); the check now uses the hash plus the file's change time before process start (`p4-binaries-final0019`, PASS) |
| Reorgs deeper than 100 blocks needed an operator rescan | 0018: a wallet that refuses the reorg is rescanned from the daemon, reopened and (trade wallets) re-imports multisig info, at most once per 10 minutes; settlement stays suspended by the daemon-only deposit check. 0020-0021: Haveno syncs RPC wallets in the background, so the refusal only reached it as "Sync timeout called"; after a sync timeout Haveno now runs one direct refresh to read the wallet's own error, before any force close | s14 final0019 (run id rejected), final0019b (seller funds reserved by leftover offers), final0019c and final0019d: FAIL kept. The 300-block reorg ran and the trade completed, but Haveno never saw the refusal (wallet-rpc logged it; 0018 did not fire), so its main wallets stayed stuck. On 0021 the stuck wallets of all three nodes detected the refusal and rescanned and reopened themselves with no operator step (22:01-22:11Z, `p4-deepreorg-autorescan-final0021`, PASS). Full trade on 0021 (`p4-s14-final0021`): deposits unlocked, 302 blocks detached, all three nodes rescanned and reopened their main wallets again by themselves (23:36Z), and the trade paid out the agreed amounts minus each fee share with **no dispute** (PASS). Failures kept from that run: the in-run refusal check read the wrong log (FAIL; re-read from monero-wallet-rpc.log: PASS, and s14 now reads that log), and the seller's first ConfirmPaymentReceived hit the 600 s gRPC deadline right after the rescans (FAIL); one retry by hand published the payout (`p4-s14-final0021-retry`, PASS). This run did not check separately whether the trade wallets refused and were rescanned, so the trade-wallet rescan path is not shown live |
| s8a: 80% of blocks loaded | The generator first splits the miner's funds into ~900 spendable outputs and logs sends and errors per block | Load check now **PASS**, completion still **FAIL** (p4-s8_fees-a-final0021): mining only after 450 own sends kept 50/50 blocks (24008-24057) full at 87 txs each. The trade's deposits were not unlocked after 3600 s; every block was full of priority-4 traffic and Haveno publishes deposits at its default priority, so they were most likely outbid for the whole hour. No funds at risk (the trade waits). Earlier final0019/0019b/0019c FAILs are kept. Fixed by Haveno 0022 + monero-java 0002 (below) |
| s8a: deposits starved under load (final0021) | 0022: when the daemon's pool holds at least one full block, deposit and reserve txs use wallet2's top fee tier (monero-java 0.8.65-vey2 adds that tier; `-Dcairnport.depositTopTierUnderLoad=false` turns it off). The arbitrator accepts a fee in the default band or the top-tier band, never below the default | `p4-s8_fees-a-final0022b`, same top-tier load (all blocks full): deposits **unlocked under load** (PASS), payout recipient amounts = agreed terms minus own fee share (PASS), payout fee within cap (PASS), no dispute. Cost: each party's deposit fee was 0.487 VEY, paid from its own security deposit (about half of it at this trade size). Kept: final0022 FAIL (6.85 matched the still-open final0021 trade and Haveno refuses same-amount trades; harness), and "payout unlocked under load" FAIL: the generator's own wallet-rpc crashed (exit 139, 03:01Z) and no blocks were mined after 02:51, so the payout could not confirm (harness, not fee starvation). The payout still pays the default fee, capped at 0.05 VEY; a payout under continued top-tier load was not tested. After the miner wallet was restarted and the backlog mined out, the payout unlocked (28 blocks, 116 s; PASS). |

What still cannot be fixed here: the Haveno daemon holds every login (and
the wallet passwords) in its own memory, and its uid can read the wallet
files, so anything running as the Haveno user, or root on the host, can
bypass the guard. The uid is the trust boundary; production must run nothing
else under it. On testnet the three nodes share one container and uid, so the
per-node witness credentials show the witness's checks, not isolation between
the nodes.

## Fee review (Haveno 0023-0030, s15, s16)

Full write-up with every number: `docs/FEE-REVIEW.md`. Runs `p4-s15-*-fee0024` to `-fee0027b`.

| Item | Change | Result |
| --- | --- | --- |
| Top fee rate | 0023: deposits use the lowest tier above the pool's clearing rate; top tier (230M atomic/byte, ~190x tier 1) only when nothing cheaper clears | Under top-tier load a deposit cost 0.487 VEY (1 input) to 0.643 VEY (2 inputs); no load 0.0025 VEY |
| Who pays | 0023: deposit fee paid on top by the depositor; escrow holds exactly the agreed amounts | Escrow = agreed deposits on all 12 s15 trades (PASS); payout = agreed minus own half of payout fee (PASS) |
| Quote, approval, limits | 0023/0026: `GetDepositFeeQuote` (dry run), `approved_max_deposit_fee`, limit min(approval, 0.05 VEY, 2% of amount); over the limit the trade stops before funds are committed | No approval, low approval and default limits under load all refused with balances unchanged and the offer open (PASS). 0024 weight estimate refused a 7,562-weight deposit (FAIL kept, fixed by 0026) |
| One deposit committed | 0027: a one-sided escrow is refunded whole to the party that funded it | Seller got 8.0366688 of 8.0385 escrow, buyer 0 (PASS); fee0026 stuck trade refunded too. FAIL kept: fee0026 ruling over-allocated; buyer balance only correct after close and restart |
| Payouts under congestion | none (default fee, 0.05 VEY cap) | Cooperative, arbitrated and restart payouts published with exact amounts (PASS); none confirmed during 15 more minutes of load; all unlocked after the load stopped |
| Small trades | proposed 1 VEY minimum (not enforced) | 0.26 VEY: 3.96% all fees; 1.01: 1.58%; 5.01: 0.84%; 0.10 refused by the 2% limit |

### Review of 76f4c40 (Haveno 0028)

Builds and runs: `build/haveno/HAVENO-BUILDS.txt` (0028 first cut for `-fee0029*`, 0028b, final 0028 for `-fee0028c`); guard checks 41/41 on each.

| Finding | Change | Result |
| --- | --- | --- |
| 1. Funds of the party whose deposit never committed not released without close and restart | Released by the trader itself once the payout confirms without its deposit (superseded by 0029: unsafe, it trusted pool absence) | Seller-only and buyer-only refunds on 0028 and on the final build: refund exact, the other party's balance and reservations as before the trade with no close or restart (PASS) |
| 2. Relay check used an in-memory record | Rebuilt from the deposit txs in the arbitrator's pool and the verified fee saved with the trade; fail closed | Missing maker or taker record: nothing relayed, no funds moved (PASS, final build). Arbitrator restart between the requests: Haveno drops the unfunded trade, nothing relayed (PASS); first run outlasted Haveno's timeout and had a wrong funds check (FAIL kept) |
| 3. Earlier approval reusable | Role, time and expiry; used once; revoked by an unapproved request, a fee refusal (taker) and cancel; maker approval used only when its deposit is committed | All PASS on the final build, including after a taker restart. FAIL kept: a taker's failed attempt used up the maker's approval on the first cut (fixed); two test-harness runs (offers not yet visible, TakeOffer rate limit) |
| 4. Larger-trade explanation | Corrected | Under the defaults a top-tier deposit is refused at every trade size; congestion runs used raised limits |
| Settlement | Not changed | A published payout is not settlement; under top-tier load payouts confirm only after the load stops |

### Review of e29ead7 (Haveno 0029)

Builds and runs: `build/haveno/HAVENO-BUILDS.txt` (0029 first cut for `-fee0029r`, final 0029 `2d42f65` for `-fee0029s` and `-fee0029t`); guard checks 41/41 on each. Details: `docs/FEE-REVIEW.md` sections 4 and 5.

| Finding | Change | Result |
| --- | --- | --- |
| 1. A retained deposit broadcast later could trap funds | Release only after the dropped deposit's inputs are spent back to the trader's wallet and buried 10+ blocks; a mined deposit gives `TRAPPED` and nothing is released | Copy kept on a second node and broadcast after recovery: refused as a double spend, never mined (seller-only and buyer-only, PASS). Broadcast during recovery and mined: `TRAPPED`, still `TRAPPED` 12 blocks later (PASS) |
| 2. No retry after a failed rescan | Persisted states, a step advances only on success, retried on each block or poll | Daemon down 125 s at the release step: logged, still pending, released after reconnect with no Haveno restart (PASS); Haveno killed mid-recovery: resumed, same spend (PASS). FAIL kept: `rescan_spent` needs a trusted daemon, first build never released (fixed) |
| 3. Spendability | Recovery transactions spend the specific released outputs | Key images and hashes recorded for 4 runs, 11-59 confirmations; balance = before minus sweep fees (PASS) |
| 4. Wording | PR description and docs | refund needs dispute and ruling; release of the other party's inputs is automatic; "25-32 VEY" sentence removed |
| 5. Congestion settlement | Evicted payout re-broadcast as the identical signed tx; no revert to a replacement payout | Same hash confirmed with agreed amounts after eviction (1 and 6 blocks, PASS). Settlement under prolonged congestion stays **open** |

### Review of 9507ffa (Haveno 0030)

Builds and runs: `build/haveno/HAVENO-BUILDS.txt` (0030 first cut for `-fee0030`, final 0030 `c9c9832` for
`-fee0030b`..`-fee0030e`, 0031 `7be11fe` for `-fee0031`); guard checks 41/41 on each. Case `s16-review-9507ffa`
(`tests/phase4/s16_review_9507ffa.py`). Per-item table with expected and observed results, failed runs
and limitations: `docs/FEE-REVIEW.md` ("Review of 9507ffa").

| Item | Change | Result |
| --- | --- | --- |
| 1. TRAPPED recovery | One-sided escrow wallets kept; `tools/recover_trapped.py` (trader + arbitrator, 2-of-3) | Late deposit mined after a reorg: `TRAPPED`, tool paid it back minus the network fee, confirmed and unlocked (PASS, twice) |
| 2. Reorgs during recovery | Spend watched each block to 100 blocks deep; orphaned spend: back to `SWEEP_SENT`/`PENDING`, inputs reserved again | After `RELEASED`: `TRAPPED` (PASS). At `SWEEP_CONFIRMED`: `PENDING`, spent again, released only after the new spend was buried (PASS) |
| 3. Payout no-revert guard | Test hook removes the payout from the wallet's records too | Revert path reached, guard held the state through a seller restart, identical payout confirmed with agreed amounts (PASS) |
| 4. Spendable recovered funds | Test hook sends the recovered outputs on | Disposable wallet received, confirmed (12, 16) and unlocked them (PASS) |
| 5. Recovery-fee approval and limits | Fee limit min(0.05 VEY, 2%); `ApproveRecoveryFee`; `UNECONOMIC` | Above the limit: waits, a too-small approval refused, approval used (PASS); `UNECONOMIC` not reached |
| 6. Mixed-rate congestion | `settlement_status`: "Awaiting confirmation: ..." with the reason, no deadline | Funded within the default limits and approvals under mixed load; payout showed "Awaiting confirmation" with the real fee rate and queue, no deadline, confirmed with agreed amounts (PASS, 0031). 0030 status showed rate 0 (bug, fixed in 0031 `7be11fe`) |
| 7. State wording | Docs (FEE-REVIEW sections 5 and 7) | done |
| 8. FCFS claim | Checked against VEY `tx_pool`; removed | not guaranteed |

### Review of 8972622 (Haveno 0032)

Build `d8db85e` (0032), guard checks 41/41. Targeted tests only: case `s17-review-8972622`
(`tests/phase4/s17_review_8972622.py`), mocked `tests/test_recover_trapped.py`, one live TRAPPED recovery. Details:
`docs/FEE-REVIEW.md` ("Review of 8972622"); agent reviews: `evidence/phase4/review-8972622/AGENT-REVIEWS.md`.

| Finding | Change | Result |
| --- | --- | --- |
| 1. Release too early after a reorg | Depth rechecked in the watch block and right before release; below it, back to `SWEEP_SENT` | Held release and failed-then-retried release, spend re-mined at depth 5 and 7 of 40: not released; released only at 40+ (PASS, both) |
| 2. TRAPPED tool signing policy | Required `--max-fee`/`--min-amount`; one tx, only the trader, no unlock time, no change, whole balance = the late deposit, 10+ confirmations | Mocked 17/17 (7 of 10 fail on 8972622); live payout 1.0078214 VEY, fee 0.0016786 (PASS) |
| 3. Crash before the spend hash is saved | Hash saved before relaying | JVM halted after the broadcast: record already held the hash; after restart the same spend reached `RELEASED` (PASS) |
| 4. Tool wallet-rpc without login | Random digest login, private work dir, server checks before the password is sent | No login / wrong login 401, nothing on the command line, config deleted (PASS; first run FAIL kept, digest client fixed) |

### Review of f6b3f44 (Haveno 0033)

Build `82430d1` (0033), guard checks 41/41, hook checks 15/15. Targeted tests first (cases `s19-review-f6b3f44`,
`s18-multisig-tamper`, tool identity and login checks, `s17`/`s16` reruns), then one full suite on this build (runs
`*-final0033`, section below). Details, failed runs and remaining limitations: `docs/FEE-REVIEW.md` ("Review of
f6b3f44"); agent reviews of the first cut and of the final version: `evidence/phase4/review-f6b3f44/`.

| Asked for | Change | Result |
| --- | --- | --- |
| Accepted relay, lost response | Signed hex saved before relay; identical re-broadcast; replacement only after two invalid rejections | Lost response, restart with the spend forgotten by both daemons, spend visible only on another node: one spend, same hash, released (PASS; two first runs FAIL kept, harness) |
| Test hooks on mainnet | Allow-list VEY_TESTNET plus a daemon that reported TESTNET; MAINNET sticky off; not compiled out | Ignored on every other network and daemon type, works only on the testnet (15/15) |
| Signing vs `describe_transfer` | Source verified; tool checks payment id, extra, input origin | Tampered sets refused or signed as proposed; a second payment-id nonce is shown but not signed (finding; tool refuses it) |
| RPC identity | One listener, our uid, child alive and listening; inode of the child when readable | 8/8 as a user, 3/3 as root, nothing sent to impostors |
| Record durability, wallet updates | fsync + atomic move + directory fsync; stale memory reloaded; failed wallet updates retried | Save failure before broadcast: not broadcast, reloaded, one spend, wallet update retried, same after restart (PASS) |
| Final-version review | Code Reviewer and AppSec, read-only | No blocker, no path that loses funds; continue testnet piloting only |

#### Full suite on the final 0033 build (runs `*-final0033`)

Daemon jar `a1b44f87…`, seednode `c15aa335…`, wallet tool at `1bc23a4`. Isolated testnet only.

Corrected summary (review of b09c8df). "Suite finished" did not mean "all tests passed": s8 failed, and some cases
did not run to the end.

| Category | Cases |
| --- | --- |
| **Passed** | setup; s1; s2 buyer and seller; s3; s4; s5a, s5b; s6; s7a-c; s9; s10a, s10b; s11; s12; s13; s14; s15 load, arbitrator restart, dropped record (maker, taker), approval, payout eviction; s15 quote and one-sided refund (seller 6/6, buyer 6/6) on their second runs; s16 reorg, reorg during confirm, fee limit, payout guard, mixed load; s17 halt, slow depth, depth failure; s18 11/11; s19 lost response, delayed visibility, durable record; wallet-layer checks 44/44 |
| **Failed: product** | **s8b**: after a refused over-cap payout and a restart the seller stopped in RECOVERY REQUIRED (3 of 3 runs). Fixed in Haveno 0034, see "Review of b09c8df" |
| **Failed: harness** (criterion or harness fixed, kept as FAIL rows) | s15 quote and one-sided refund first runs (stale 0028 expectations); s19 restart (note read after it was overwritten); s16 spend, twice (checked before the spends were 10 deep) |
| **Expected refusals** (protection working, not a pass of the trade) | s10c 480 VEY: refused by the unchanged 0.05 VEY payout fee cap because the maker wallet was fragmented (49 kB deposit); s15 small 0.1 VEY: below the 1 VEY minimum |
| **Blocked / not run** | s8a and s8c (the s8 script stopped at s8b, so they never ran on 0033); reruns of s19 restart and s16 spend ("arbitrator not initialised": the harness restarted nodes before the old processes had exited). Both reruns since passed on 0034c, see "Review of b09c8df" |

Harness fixes made during the run (no product change): distinct trade amounts per run, a script that cancels stale offers,
a script that flushes dead pool transactions after reorg tests, retry of "payment sent" on the account-details race, and
s15 one-sided expectations updated to the 0030+ behaviour.

**Finding s8b (not caused by 0033, reproduced 3 of 3).** The seller refused a payout whose fee was over the cap
(correct). After a restart with the normal cap the trade went to RECOVERY REQUIRED: "guard state does not match the
external witness (local seq 11, last acknowledged 4, witness seq 5)". Failed closed, no funds moved. Cause and fix:
next section.

### Review of b09c8df: s8b fixed (Haveno 0034)

**Cause, confirmed before the fix.** Two parts, both shown in evidence:
1. The guard saved the witness acknowledgement one save late (accepted write N is recorded as acknowledged only by
   save N+1). After any save that did not reach the witness, the copy no longer recognised the state the witness held,
   which was its own, and stopped. Reproduced on 0033 at class level with a plain restart while the witness was
   unreachable, and with a restart without the witness setting (`tests/phase4/repro_ack_lag.sh`,
   `evidence/phase4/review-b09c8df/repro-ack-lag-0033.txt`), and live (`p4-s20-unreachable-repro0033`, FAIL kept).
2. The trigger in s8b: the harness restarted the seller with `CAIRNPORT_JAVA_OPTS` replaced, which dropped
   `-Dcairnport.witnessUrl`. The witness log shows no request for the trade between 10:54:15 (seq 5 accepted) and
   11:00:31; the seller saved seq 6-11 locally. s8 and s10b now append options instead.

**Fix (0034, commit 19fb9a6; first cuts 60fbc61 and a7f1add kept in HAVENO-BUILDS).**
- Every state offered to the witness is recorded (seq and digest) in the same local write, before the PUT. On load,
  and once after a refused write, the witness is accepted only if it holds exactly one of those states, with
  seq above the saved acknowledgement and not above the local seq. No counter is reset and the newer record is never
  adopted; operator recovery is unchanged.
- The digest covers payouts, seq and a random id per save, so another copy of the same snapshot (old backup, clone)
  never matches a state the other copy wrote after the snapshot; until one of them writes to the witness both hold
  the same states, and the first write decides (as on 0033). (Agency reviewers, round 1: with a payouts-only digest, a backup that caught up by local saves
  signed and locked out the live copy; `guard-checks-0034-firstcut.txt` shows it.) A state written by 0033 keeps the
  payouts-only digest, so in-flight trades upgrade without recovery (round 2; `upgrade-check-0034b.txt` shows the
  failure before the fix).
- A trade the witness has protected is refused for signing while no witness is configured. The rule is kept in local
  guard state, so a backup from before the first save with the witness configured, or an edit of both guard files,
  gets past it (open limitation M2, below).

**Tests.**

| Test | Result |
| --- | --- |
| Guard checks, 0034c (`guard-checks-0034c.txt`) | 108/108: crash at witness-before-put, witness-accepted, ack-saved (at the load-time save) x restart with witness up, witness down then up, without the witness setting; crash at witness-before-put and witness-accepted while recording the payout (no ack-saved crash after a payout record); witness back while running; fork before any payout; backup caught up by local saves; 0033 trade upgraded; every backup from the crash or before the record blocked |
| Hook checks, 0034c | 15/15 (new hook `haltArmFile` gated like the others) |
| Live s20 crash at witness-before-put, witness-accepted, ack-saved (`p4-s20-halt-*-fix0034c`) | PASS 3/3: restart without recovery, exactly one payout |
| Live s20 over-cap refusal, seller killed, normal restart (`p4-s20-refused-fix0034c`) | PASS: one payout |
| Live s20 restart without the witness setting (`p4-s20-nowitness-fix0034c`) | PASS: refused to sign; with the setting, one payout |
| Live s20 backup taken at the crash, restored after the payout (`p4-s20-backup-fix0034c`) | PASS: blocked by the witness, no second payout |
| Live s8b with the harness fixed (`p4-s8-fix0034c`) | PASS |
| Live s12 old backup (`p4-s12-witness-fix0034c`) | PASS: blocked, recovery, one payout |
| Live s20 witness down across a restart (`p4-s20-unreachable-fix0034cc`) | PASS: signing refused while down; after the restart (saved ack 4, witness 5, local 9) no recovery, one payout. On 0033 the same case FAILS (`p4-s20-unreachable-repro0033`) |
| s19 restart, s16 spend reruns (`p4-s19-restart-fix0034cb`, `p4-s16-recovery-seller-spend-fix0034cb`) | PASS (rc 0, every check). Two earlier runs on 0034c also passed every check but hit "arbitrator not initialised" in the node restart at the end; the restart helpers in s15 and s16 now wait for the old process to exit |
| s10c 480 VEY with suitable inputs (`p4-s10c-fix0034cc`), fee cap unchanged | PASS: required confirmations 40 (escrow 624 VEY), not unlocked before 40, payout = agreed terms minus each share of a 0.0012 VEY fee. Seller wallet first consolidated (117 -> 5 inputs, `p4-consolidate-fix0034cb`) and topped up with 2 x 150 VEY from the test miner (it held 385 VEY, less than the trade needs). `p4-consolidate-fix0034cc` FAIL is the harness criterion "fewer outputs after" on an already consolidated wallet (6 -> 6), not a product result |
| s8a sustained fee pressure (`p4-s8ac-fix0034cc`) | **Expected refusal**: under top-tier load the deposit fee (0.44 VEY) exceeds the 0.05 VEY limit, so the trade stops before any deposit is committed ("re-quote and approve to retry"). s8a predates the 0023 fee limit; the approval path under load is s15 |
| s8c fee rise mid-trade (`p4-s8c-fix0034c`) | PASS: payout fee rose 3.5x with the load (0.0095 VEY, within the 0.05 cap); recipients = agreed terms minus each share; guard allocation = contract terms |

Runs that did not complete: `p4-s20-unreachable-fix0034c` (offer reused an amount from a stopped run) and `-fix0034cb`
(offer publish timeout) stopped before any check, so they have no FAIL rows (only OBSERVED infra rows for the first).
`p4-consolidate-fix0034c` FAIL (harness: `sweep_all` swept one subaddress only, 114 -> 117 outputs); rerun
`-fix0034cb` PASS (117 -> 5) with `subaddr_indices_all`. s20 runs on the first cut and 0034b were stopped when the
reviewers' findings changed the build. `p4-s8ac-fix0034c` stopped before any check (the test miner wallet was being
rescanned after the deep-reorg test). `p4-s10c-fix0034cb` and `p4-s8ac-fix0034cb` stopped before any check because the
session disk filled (wallet saves failed; freed by pruning the Docker build cache; the wallets were checked intact and
the nodes restarted).

**Open after 0034** (all addressed in 0035-0036; see "Phase 4 closure" below) (agency reviews, `evidence/phase4/review-b09c8df/CODE-REVIEW-FINAL.md`, `APPSEC-REVIEW-FINAL.md`):
- M2: the "witness required" rule is per trade in local state (see above); mainnet needs a node-level policy.
- M3: the witness URL and identity are not pinned or authenticated to the node; shared-token mode lets nodes write
  each other's records.
- L1 / i1: a match on the saved acknowledgement checks no digest (a witness that lost its data while nothing was
  acknowledged is accepted); the witness does not keep payout records append-only.
- L2 / m5: a trade stays bound to its witness; while it is down, signing and operator recovery refuse; there is no
  break-glass or witness-retirement procedure (fail closed, by design).
- m1: no ack-saved crash right after a payout record at class level; payout-record crashes not combined with the
  witness-down and no-setting restarts. m4: the 1024-offer cap is untested. m6: no test crashes through the 409 path.
- The 0033 s8b trade `fnYvAOkm` stays in RECOVERY REQUIRED; 0034 does not heal a trade that already stopped.

## Phase 4 closure (Haveno 0035-0036)

The closure work is in `evidence/phase4/closure/`:
- `FINDINGS-CHECKLIST.md` lists every finding from the earlier rounds and the 0035 reviews, merged into bugs (B1-B10), missing tests (T1-T14), documentation corrections (D1-D8) and operations (O1), each with its fix and evidence.
- `BACKLOG.md` lists the architectural limitations (K1-K16), with their impact and the phase that must address them.
- `REVIEW-0035.md` lists the findings of the reviews of 0035 and what was done about each one.

**Final build.** Haveno `1911e50` (patches 0001-0036):
- daemon.jar `a82f5dac…059b69f`
- seednode.jar `5795644e…552eb3`

The container printed the same hashes at the start of the suite. The fee limits are unchanged. The checks against conflicting payouts and old backups were tightened, and none was relaxed.

**What 0035 and 0036 change.** These are the "Open after 0034" items above:
- **Node witness policy.** A node refuses to offer, take, sign, record or recover without a witness and its own key. Since 0036 this also covers the maker accepting a take, the arbitrator joining a trade or signing an offer, and the republishing of open offers. This closes M2.
- **Witness v2.** Requests and answers carry per-node HMAC keys, a nonce and a time, and a replay cache stops reuse. Bearer and shared-token modes are removed. The URL and key fingerprint are pinned per trade. Payout records are append-only. This closes M3, L1 and i1. The witness still proves itself with the node's own key; that is backlog K1.
- **Acknowledgement integrity.** The acknowledged digest is persisted and compared, and a 404 after use counts as a mismatch. Every witness payout record must also be held locally. Since 0036, a record marked settled or superseded frees the escrow only with evidence: settled requires the escrow spent on-chain, and superseded requires a newer recorded ruling. A rejected status cannot be checked locally, so it is only limited to arbitrator-ruling payouts, whatever the ruling's date (backlog K2; final reviews CR-F1, AS-F1).
- **Recovery persistence.** Files are 0600, and a failed save leaves no `.tmp` behind. Rejection counters are persisted, and the back-off runs from 60 s to 6 h with an attention note from the 5th rejection. A relayed hash that differs from the planned one stops recovery for operator review. So does the 3-spends limit. A resume file must be newer than the stop it answers.
- **Settings and hooks.** Safety settings can only be tightened off VEY_TESTNET, and never before Config exists. The hooks are checked by a bytecode and constant-pool scan of the jar under test.
- **Recovery tool.** There is no default password, the password file must be 0600, `ring_size` must be 16, and `dummy_outputs` must be at most 1.
- **O1.** The 0033 s8b trade `fnYvAOkm` was recovered by operator recovery, with the escrow proven unspent. Its payout `ec6590b4…` was mined at block 60617, and the amounts equal the agreed terms.

**Unit and tool checks on 1911e50:**
- guard checks 138/138, including the upgrade of an in-flight 0034c trade (`guard-checks-0036.txt`). After the final reviews, `guard-checks-0036b.txt` gives 140/140 on the same jar. It adds the REJECTED-status case for a ruling payout, which documents K2, and its LIVE baseline. A first attempt at that rerun had no old-era witness set for the upgrade check, so its 3 upgrade checks failed. That output was overwritten, and the rerun with the setting passed;
- hook checks 24/24;
- `recover_trapped.py` unit tests 29/29;
- listener identity as the vey user 8/8 and as root 3/3;
- the auth check passed.

Two runs are kept although they are not product results: `guard-checks-0036-wrong-oldjar-path.txt` (the harness pointed at a jar that did not exist) and `hook-checks-0036-spacing-fail.txt` (the harness compared counts with different spacing).

**Full suite on 1911e50 (runs `*-final0036`, reruns with suffix b/c/d).** Result categories:
- **PASS:** the check behaved as required.
- **EXPECTED_REFUSAL:** the build correctly refused, for example a fee over the limit before any deposit. It is not a completed trade.
- **OBSERVED:** a measurement or an infrastructure note.
- **FAIL:** the check did not hold. Every FAIL row is kept.

| Scenario | Result | Notes |
| --- | --- | --- |
| setup | 6 PASS | |
| s1 success | 9 PASS, 3 OBSERVED | guard records |
| s2 BUYER, SELLER | 8 PASS each | |
| s3 cancel | 5 PASS | |
| s4 crash | 10 PASS | |
| s5 backup (a, b) | 17 PASS, 1 OBSERVED | |
| s6 reorg | 10 PASS, 1 OBSERVED | |
| s7 delayed (a, b, c, ct) | 14 PASS, 5 OBSERVED | The first s7c attempt stopped before any check (rc 1). The harness restarted bob with replaced Java options, which dropped the witness setting, so the node policy correctly refused to offer. The harness was fixed and c and ct were rerun under the same run id. |
| s8 fees (b, a, c) | s8b 4 PASS, 1 OBSERVED; s8a+c (`p4-s8ac-final0036`) 5 PASS, 1 EXPECTED_REFUSAL, 2 OBSERVED | The first s8 attempt stopped before any check, for the same reason as s7. s8a under top-tier load: the deposit fee (0.44 VEY) is over the 0.05 VEY limit, so the trade is refused before any deposit. It is an expected refusal, not a trade. |
| s9 mainnet refused | 3 PASS | |
| s10 a, b | 9 PASS | The first attempt stopped before any check: bob was short of funds. |
| s10c 480 VEY | `-final0036d`: 3 PASS | Required confirmations 41 (escrow 624 VEY), not unlocked at 35, unlocked at 44, payout equals the agreed terms minus each share of the fee. Earlier attempts stopped before any check, for two reasons: bob was short of funds, and the test miner wallet hung in a transfer after its post-reorg rescan. Bob was then funded from alice's Haveno wallet. |
| s11 wallet-rpc access | 572 PASS, 2 OBSERVED | |
| s12 witness rollback | 10 PASS | |
| s13 witness auth | 14 PASS | |
| s14 deep reorg in Haveno | 7 PASS, 2 OBSERVED | |
| s15 quote, load, oneside x2, arbrestart, droprecord x2, approval | all PASS (6 OBSERVED fee rows in load, 7 take retries in approval) | |
| s15 small | `final0036`: 0.26-5.01 PASS, **0.1 FAIL**; reruns: 0.1 EXPECTED_REFUSAL | At 0.1 VEY the deposit fee (0.0023 VEY) is over the 2% limit (0.0002 VEY), and the take is refused before any deposit. The first run logged this as a FAIL. The test now records it as an EXPECTED_REFUSAL. The 0.26 FAIL in `-final0036c` was a same-amount collision with trade `71372` (0.26 VEY), which an earlier stopped run left open. 0.26 passed in `-final0036`. |
| s15 payoutevict | `-final0036e`: 4 PASS | The evicted payout came back as the identical signed tx. There was no replacement and no revert, and the amounts equal the agreed terms. Runs `-final0036` and `-b` logged only OBSERVED take retries ("temporarily unavailable", a same-amount collision with leftover trades); `-c` and `-d` stopped before any check. |
| s16 recovery spend, feelimit, reorg, reorgconf | 11, 7, 11, 8 PASS | |
| s16 payoutguard, mixedload | `final0036`: payoutguard stopped before any check, and mixedload stopped after 1 PASS (a reserve tx was a double spend after a pool flush left wallet spent flags stale). Reruns `-final0036b`: 5 PASS; 8 PASS, 1 OBSERVED. | The harness now runs `fix_spent_flags.py` before every scenario. |
| s17 halt, depth slow, depth fail | 6 PASS + 1 OBSERVED, 9, 10 PASS | |
| s18 multisig tamper | 12 PASS | Every tampered set is refused, including the sources case ("global index mismatch"). |
| s19 lost, restart, delayed, durable | 6, 8, 8, 8 PASS | |
| s20 unreachable, halt x3, refused, nowitness, backup | 6, 5, 5, 5, 6, 5, 7 PASS | |
| s20 makerpolicy | 2 PASS, **1 FAIL kept** | See T14 below. |
| s21 mismatch, uneconomic, backoff | 7 PASS each | backoff: delays 5, 10, 20, 40, 80, 160 s (test base), attention note from the 5th, no replacement |
| s21 invalid | `final0036`: 4 PASS, then it stopped (no recovery step without new blocks). `-final0036b`: 8 PASS | The test now mines one block once no spend is in the pool. |
| s21 maxspends | `final0036`: 3 PASS, stopped (same cause). `-final0036b`: 7 PASS, **1 FAIL** (no stale resume file set aside, because no recovery step ran during the review). `-final0036c`: 8 PASS | The test now mines during the review and writes the resume file while the node is stopped. |
| review_fixes (wallet layer, run `final0036`) | 44 PASS | |

**Trades left open by stopped runs** (final review CR-F3). These were settled with `tests/phase4/settle_leftovers.py`, run `p4-leftovers-final0036`, 7 PASS:
- **`71372` (0.26 VEY) and `ugwui` (10.97 VEY).** The maker's deposit was never relayed, because a stopped s21 run had left the arbitrator's `relayOnlyDeposit` test hook set. The buyer opened a dispute, and the arbitrator refunded its whole deposit minus the payout fee: 0.0983192 of 0.1 VEY, and 1.6438203 of 1.6455 VEY. The seller received nothing from escrow.
- **`44782` (12.97 VEY).** An earlier payoutevict attempt stopped when the test miner wallet hung. The trade was finished normally, and the payout equals the agreed terms minus each party's share of the fee.

The miner wallet had hung in a `transfer` call for over an hour after its rescan, at 100% CPU. It was restarted. Since then the bob top-up for s10c comes from alice's Haveno wallet (`topup.py bob 700 200 alice`).

**T14 (s20 makerpolicy, FAIL kept).** The check expected a refusal line from the republish path. That path is never reached on this testnet. Haveno republishes open offers only after it gets a price from an external feed, and the isolated network has none (bob's log: "Exhausted price provider list"). The restarted maker's offer therefore left the book. The take failed with "offer not found", and no trade was created on the maker. Nothing was signed, but the check did not exercise the new code. A bytecode check of the jar shows that the three new call sites call the policy. Both reviewers reviewed them.

**Harness changes made during the suite.** None of these weakens a product check:
- witness options are kept on restarts (s7);
- expected fee refusals are logged as EXPECTED_REFUSAL (s8a, s15 small);
- `fix_spent_flags.py` runs before each scenario;
- s21 mines one block when its spends have left the pool;
- `rescan_wallet.py` rescans the test miner wallet after the deep reorg;
- `topup.py` funds bob from the test miner.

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
aside and restarting. Reorgs deeper than 100 blocks were therefore
fail-closed but needed an operator (REVIEW-FIXES section 1). Since 0018-0021
Haveno rescans and reopens the wallets itself (s14 on 0021, above).

## Requirements: status

"Status" describes what was tested. None of these is marked complete only
because a row says PASS.

| # | Requirement | Status |
| --- | --- | --- |
| 1 | Restored wallet and guard must not allow a conflicting payout; stop signing when state is unknown | Restored data directory: detected, wallet stale, no conflicting payout (s5a). Lost or corrupt guard: signing stops until operator recovery with the escrow proven unspent (s5b, guard checks). Restoring the wallet and every guard copy to an old backup, and copies on another host: detected through the external witness (patch 0014; guard checks and s12 run3), signing refused until recovery. Earlier status "not protected" applied before 0014. **Depends on** the witness being held by someone other than the party restoring. |
| 2 | Permanent rejection vs uncertain or temporary; a timeout never releases funds or authorises another payout | Classification in the guard (12 guard checks), submit timeout and temporary rejection injected in a live trade (s7c), daemon paused at submit (s7a), payout left unmined (s7b); all rerun on the final build. |
| 3 | Confirmation formula documented; 58 is a configured threshold; reorgs detected and settlements suspended | Formula and assumptions in `docs/CONFIRMATIONS.md`. Threshold above 10 (s10a), above Haveno's 30-block finalization (s10c; the control run on the 0012 build unlocked at 31 of 37, fixed by patch 0013), cap (s10b). Reorg detection in Haveno failed in s6 runs 4, 8 and 9 and was fixed by patches 0011-0012; runs 10 and 12 passed: both parties suspended within seconds of a 29- and a 38-block reorg and resumed only after re-confirmation. Reorgs deeper than 100 blocks stop the wallets entirely (see below). |
| 4 | Buyer, seller, arbitrator workflows: success, disputes, cancellation, crashes, backup recovery, delayed transactions | All present (s1-s7, s10), all rerun on the final build (run 12). Crash test kills the process mid-trade; it does not show a kill during a specific disk write (the guard's own writes are instrumented in the guard checks). |
| 5 | Sustained fee increases; fee changes cannot change agreed recipient amounts | Fee cap refusal and recovery (s8b). Recipient amounts equal agreed terms minus each party's share of the fee in every completed trade (`payout_check`). Chain-driven rise mid-trade (s8c): payout fee 3.84x the no-load fee, agreed amounts unchanged. The earlier statement that the fee never rose under load was wrong (s8a also paid about 3.8x; corrected in S8a). **Not produced:** a rise of the base fee rate itself (blocks above the 100-block median); a rise beyond the cap is refused (s8b). |
| 6 | Earlier failures preserved; diff, commits, build instructions, scripts, raw results and limitations exported | This file, `docs/REVIEW-FIXES.md`, the raw JSONL files, and the review bundle. |

## Limitations

- **Mainnet suitability is not established.** The confirmation multiple, minimum and
  cap have not been checked against VEY's mainnet hash rate or rental prices.
- **Full rollback** (wallet plus every guard copy) and copies on another host are
  detected only with the external witness, and only if the witness is not under
  the restoring party's control (per-node credentials since 0017, s13). A crash
  between signing and the witness write leaves it behind (the nonce rule still applies).
  Since 0035 every node requires the witness (node policy), and requests and answers
  are authenticated with per-node HMAC keys. The witness still proves itself with
  the node's own key, and a fabricated arbitrator ruling in the local guard files
  is not detected (`evidence/phase4/closure/BACKLOG.md` K1, K2).
- **Architectural backlog.** The limitations that remain after the closure, with their
  impact and the phase that must address each one, are in `evidence/phase4/closure/BACKLOG.md`.
- **Direct wallet-rpc access** is refused to other uids, other processes of the
  Haveno uid and container root (s11). The Haveno daemon itself and host root can
  still bypass the guard.
- **wallet2's own file write** is not instrumented for crash tests.
- **Reorgs** deeper than tested, and a reorg racing a payout broadcast, were not
  tested. Haveno's trade phase does not move backwards after a reorg; the guard
  blocks settlement instead.
- **Restoring a whole data directory mid-trade** completes without a dispute
  since 0016 (s5a, s12 final0019); runs before 0016 stalled and were settled by dispute.
- **Fees and settlement:** a published payout is not settlement; payouts are not fee-raised and wait out top-tier congestion; under the default limits trading pauses during top-tier congestion; top-tier deposits cost 45-60% of a ~1 VEY security deposit; the 1 VEY minimum is not enforced; the one-sided refund was shown with an injected fault only (`docs/FEE-REVIEW.md`).
- **Seller confirm** does not retry by itself after a lost daemon connection (s7a).
- **apt package inputs** are pinned to an Ubuntu snapshot (20261117T000000Z); the pinned rebuild matched the tested images package for package and byte for byte (VEY binaries). Not repeated on another host.
- **Fees under load:** in s8a (0022) each party paid 0.487 VEY out of its own security deposit.
  Since 0023 the fee is paid on top and limited (fee review above). Payouts pay the default fee
  (cap 0.05 VEY); in s15 they were published under top-tier load but confirmed only after it eased.
- The scenarios ran one at a time on one host. Concurrency between trades was not tested.

## How to rerun

See `docs/TESTNET.md` (stack setup and scenario commands) and the "Test
commands" section of the review bundle. Summary of every row:

```
python3 -I tests/summarise_results.py evidence/phase4/results.jsonl evidence/review-fixes/results.jsonl
```

The output at the time of writing is in `evidence/phase4/SUMMARY.md`.
