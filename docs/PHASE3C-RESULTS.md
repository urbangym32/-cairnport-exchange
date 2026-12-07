# Phase 3c: remaining items and security-review fixes

Date: 16 Nov 2026. Same binaries and isolated testnet as Phase 3. Every call
went to the real `veylorah-wallet-rpc` and `veylorahd`. Nothing was mocked.

Sources:
- Security findings and their fixes: `docs/SECURITY-REVIEW.md`.
- Raw rows: `evidence/phase3c-results.jsonl` (run ids `c2`–`c4`; run 1 was
  killed before it wrote rows, so its rows are only in its log) and
  `evidence/phase3b-results.jsonl` (`b3`–`b5`).
- Logs: `evidence/phase3c-run{1..4}.log` and `evidence/phase3b-run{3..5}.log`.
- Isolation: `evidence/isolation-20261116T212200Z.txt`, 111 PASS and 0 FAIL,
  including the new gateway, IPv6 and positive-control probes.

## Final results

Final runs: Phase 3b `b5` passed 27/27 and Phase 3c `c4` passed 46/46. Both
ran with the strict escrow rules (R1–R7 in `tests/escrow.py`). Setup and
deposit rows are left out of the tables; they all passed.

### Phase 3b re-run under the strict rules

| Case | Expected | Actual | Result |
| --- | --- | --- | --- |
| signer killed after sync, restarted, signs | pays out | tx `533db14d…209c` | PASS |
| restore stale backup, `escrow.sync()`, pay out | correct balance, payout | stale view 20 VEY → 10 after 1 round; tx `4b10caa0…6245` | PASS |
| daemon double-spend (plain tx), same node and other node | rejected | `double_spend=true` on both | PASS |
| seed restore | ready, same address, cannot spend alone, pays with a partner | as expected; tx `bc121664…e4cf` | PASS |
| 10–15 block reorgs of deposit and payout | back to pool, re-mined once | as expected | PASS |

The restore case needed 2 rounds in run b1 and 1 round in b5. `escrow.sync()`
handles both, which is the point of the fix.

### Conflicting multisig payout at the daemon

| Case | Expected | Actual | Result |
| --- | --- | --- | --- |
| `escrow.sign()` asked to co-sign a second payout | refused (R5) | refused: no sync since last signature | PASS |
| seller's own wallet asked the same | refused | `-35 … stale data` | PASS |
| `escrow.sign()` from a restored pre-signing backup | refused (R5) | refused | PASS |
| raw wallet sign from that backup | observed | **signed: two conflicting fully signed payouts exist** | observed |
| partitioned nodes each get one | each accepts | A on node-a, B on node-b | PASS |
| node-a gets B while A is in its pool | daemon rejects | `-36 … rejected by daemon` | PASS |
| after reconnect | only B (longer chain) confirmed | B at 9772; A back in pool | PASS |
| losing payout A | observed | **stays in both pools as `kept_by_block`** | observed |
| resubmit A | daemon rejects | rejected | PASS |
| escrow paid once | all 3 see 0 | 0 / 0 / 0 | PASS |

### Kills during an RPC call

| Call killed | Kill landed mid-call? | Recovery with `escrow.sync()` + payout | Result |
| --- | --- | --- | --- |
| `import_multisig_info` | yes | 2 sync rounds, payout, escrow 0 | PASS |
| `sign_multisig` | yes | re-proposed, payout, escrow 0 | PASS |
| `rescan_blockchain` | yes | payout, escrow 0 | PASS |
| `store` | **no**: 6 attempts at 0–0.3 s all landed after the call finished | payout, escrow 0 | **NOT TESTED mid-call** |

The wallet file opened every time. No kill corrupted a wallet.

### Deep reorg and delayed confirmation

| Case | Expected | Actual | Result |
| --- | --- | --- | --- |
| deposit with 23 confirmations orphaned by a 75-block-longer chain | leaves the chain | back in pool, nodes converged | PASS |
| wallets before vs after | before: unlocked; after: nothing unlocked | 2/2 unlocked → 2/0 | PASS |
| deposit re-mined; payout after deep reorg | works | tx `041c0014…5506` | PASS |
| deposit unmined for 5 minutes | stays in pool, never unlocked | 5 samples: pool, unlocked 0 | PASS |
| then mined | unlocked for all 3 | 2 VEY each | PASS |

### Strict payout check (security findings M1–M4, L4)

| Proposal | Expected | Actual | Old Phase 3 checker | Result |
| --- | --- | --- | --- | --- |
| whole fee pushed onto buyer | refused | refused: amounts ≠ exact split | **accepted** | PASS |
| whole fee pushed onto seller | refused | refused | **accepted** | PASS |
| wrong destination | refused | refused | refused | PASS |
| partial payout, change in escrow | refused | refused | refused | PASS |
| fee paid on top from change | refused | refused | refused | PASS |
| agreed payout | accepted | accepted, signed, confirmed `d906f6b3…08d6` | accepted | PASS |
| `tx_extra` parser: standard / unknown tag / plain payment id / truncated / padding | allow / refuse / refuse / refuse / allow | as expected | n/a | PASS |

## Failures along the way (not hidden)

| Run | What failed | Cause | Fix |
| --- | --- | --- | --- |
| c1 | conflict and kill cases: `transactions never left the pool` | The losing conflicting payout stays in the pool (`kept_by_block`), so `settle()` waited forever. This is a real finding (below). The run was stopped by hand, and its rows are only in `phase3c-run1.log`. | The test records the lingering tx, then flushes it (test harness only). |
| c2, b3 | almost every case | The stopped run left node-a mining (`Already mining`), and the funding wallet ran out. The new `WALLET_PASSWORD` check also broke the isolation daemon probe. | Miners stop before starting, the funding wallet was topped up from the buyer's test wallet, and the password check runs only when a wallet is opened. |
| c3, b4 | every payout: `dummy_outputs 1` | The first strict check refused wallet2's mandatory zero-amount dummy output, which it adds when a tx would have one output. | Allow exactly the dummy count wallet2 needs. |
| b4 | restore: `inputs 20 != escrow 10` | The case deposited 20 and paid out 10 twice. The new rule refuses payouts that leave change. | Two separate 10 VEY deposits. |

## Findings for the exchange design

1. **Never sign from a restored backup without a fresh sync (R5).** The test
   produced two conflicting, fully signed payouts this way. Signing two
   messages with the same nonces may also expose the signer's key share. That
   was not checked here, but it is the standard risk of nonce reuse.
2. **A losing conflicting payout stays in the pool.** After a reorg it stayed
   in both pools as `kept_by_block`. Monero keeps such transactions for days.
   The exchange must treat a pooled payout whose inputs are spent on-chain as
   failed.
3. **Haveno's 10-block unlock is not final.** A deposit with 23 confirmations
   was reversed by a longer chain. The deposit came back because it was still
   valid. An attacker with enough hash power could replace it with a conflicting
   spend instead. VEY's hash rate is small, so Phase 4/8 needs a confirmation
   policy scaled to trade size and reorg monitoring that pauses trades.
4. **Payouts must spend the whole escrow, with the fee split exactly as
   agreed.** The old checker let the proposer push the fee onto the other
   party.

## Still untested

- **Kill during `store`**: it always finished before the kill landed.
- **Fee spikes**: a two-node testnet can't create real fee pressure without a
  load generator.
- **Non-zero `unlock_time` refusal end to end**: stock wallet-rpc can't build
  one. The rule is in code and untested.
- **Missing tx weight refusal**: current wallets always report it.
- **Reorgs beyond ~75 blocks** and reorgs under real network latency.
- **Haveno itself and Haveno's wallet patches**: everything here ran on the
  unpatched Veylorah core with test scripts.
