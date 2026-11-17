# Phase 3d: fixes for the three findings, and the last testnet gaps

Date: 16–17 Nov 2026. Same binaries and isolated testnet. Real
`veylorah-wallet-rpc` and `veylorahd` only, nothing mocked. The rules are in
`tests/escrow.py` (R5, R5b, R8, R9) and specified in
`docs/SPEC-ESCROW-SAFETY.md`.

Sources:
- Rows: `evidence/phase3d-results.jsonl` (runs `d1`, `d2`).
- Logs: `evidence/phase3d-run{1,2}.log`.
- Regression runs: `phase3b-run{6,7}.log` and `phase3c-run{5,6}.log`.

> **Corrections after the independent review of PR 1 at `b880922` (17 Nov 2026).**
> The rows below are kept exactly as first reported; two of them claimed more
> than the evidence shows. See `docs/REVIEW-FIXES.md` for the corrected tests.
>
> 1. **"300-block reorg" (review item 1).** Node B's chain was 300 blocks
>    *longer*, but node A had mined only about 20 blocks after the fork (the fork height was not recorded)
>    (deposit at 10319, node A's top 10337, node B's top 10637). So only about
>    20 previously accepted blocks were detached, not 300. The test proved
>    recovery from a ~20-block reorg. The corrected test (`review_fixes.py
>    deepreorg`) records the common ancestor, old tip and new tip and asserts at
>    least 300 detached blocks.
> 2. **"Kill during `store`" (review item 4).** A `docker kill` that interrupted
>    an in-flight `store` RPC call does not show that the wallet file was being
>    written at that instant. The evidence supports this narrower claim:
>    *the wallet recovered after 8 kills that interrupted `store` RPC calls.*
>    Whether any kill landed inside the file write is unknown. The guard file's
>    own save stages are now instrumented and crash-tested (`review_fixes.py
>    savecrash`, `tests/phase4/guard_checks.sh`); wallet2's own write is not.

## Results (final run of each case)

| Area | Case | Expected | Actual | Result |
| --- | --- | --- | --- | --- |
| Guard (R5/R5b) | guard state read by a new process | fresh=False, 1 payout recorded | `False 1` | PASS |
| | restored backup signs before any sync | refused (R5) | refused | PASS |
| | restored backup, after a fresh sync, signs conflicting payout B | refused (R5b: A is live) | refused: payout A is `MISSING` (signed, not broadcast) | PASS |
| | payout A broadcast | confirmed, escrow paid once | `CONFIRMED`, all 3 see 0 | PASS |
| Lingering payout (R8) | A while partitioned | `PENDING`, then `CONFIRMED` on node-a | as expected | PASS |
| | A after node-b's longer chain wins | `FAILED_CONFLICT` while still in the pool | `FAILED_CONFLICT`, in_pool=true; B `CONFIRMED` | PASS |
| | A after it leaves the pool | still `FAILED_CONFLICT` | as expected (key images saved at broadcast) | PASS |
| Confirmation policy (R9) | required confirmations at reward 34.5 VEY | scales with size, capped | 1–100 VEY: 10; 1,000 VEY: 58; 10,000 VEY: 580 | PASS |
| 300-block reorg *(corrected: ~20 blocks detached, see above)* | deposit FINAL under the policy, then a 300-block-longer chain | nodes converge; watch `PAUSED_REORG`; nothing unlocked | as expected (node-b mined 300 blocks in 82 s) | PASS |
| | deposit re-mined | `FINAL` again, reorgs=1 | as expected | PASS |
| | payout afterwards | confirmed | confirmed | PASS |
| Kill during `store` *(corrected: recovery after interrupted `store` RPC calls, see above)* | 8 kills while `store` runs in a tight loop (~9 ms each) | wallet opens, multisig state intact | 8/8 kills hit an in-flight `store`; 8/8 wallets intact; no leftover `.new` files | PASS |
| | payout after 8 kills | confirmed | confirmed | PASS |
| Congestion | 103 priority-4 txs fill the pool | ≥ 700 kB in pool | 706,287 bytes | PASS |
| | strict payout check | accepted | accepted: the wallet raised its own fee 3.8× (tier 2) | PASS |
| | default-priority payout | confirms once blocks clear | confirmed within 2 blocks | PASS |
| | daemon fee estimate | observed | unchanged (follows the 100-block median) | observed |

Regression after the changes: Phase 3b `crash` + `restore` passed 6/6 (`b7`),
and Phase 3c `conflict` + `verify` passed 26/26 (`c5`) and `verify` 14/14
(`c6`).

## Failures along the way (not hidden)

| Run | What failed | Cause | Fix |
| --- | --- | --- | --- |
| d1 | guard: restored backup signed conflicting payout B | **A real bug in the new guard**: marking the wallet stale on open overwrote the record of signed payouts. | `SignGuard.set` updates the record in place. A payout record with no txid also counts as live. |
| d1 | linger: setup error | The test synced again after taking the backup, so the backup's nonces no longer matched. Test bug. | Back up after the final sync, as in Phase 3c. |
| d1 | congestion: strict check refused the payout | **A real finding.** Under backlog the wallet raises its own fee tier (×3.8), and the ±25%-of-estimate rule refused it. Haveno's own ±25% check would do the same. | Accept daemon tiers 1–3 (±25%), with an absolute cap of 0.05 VEY. |

## What changed for Phase 3c's crash test

A wallet reopened after a crash now needs a fresh sync before signing (R5).
The test shows imports survived the kill (`multisig_import_needed=false`). The
pre-crash tx set is refused, and re-sync plus re-propose pays out.

## Still untested

- **A sustained fee rise.** The estimate follows a 100-block median, so it
  needs 50+ full blocks of traffic. Only a short burst was tested.
- **Two live copies of one wallet with separate guard files.** This is
  residual risk, written up in the spec.
- **Reorgs beyond 300 blocks**, and reorgs under real network latency.
- **The confirmation-policy settings against VEY mainnet hash rate.** No
  mainnet data was used.
- **Haveno itself.** The Haveno side of each rule is specified in
  `docs/SPEC-ESCROW-SAFETY.md`, not built.
