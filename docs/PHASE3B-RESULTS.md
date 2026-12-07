# Phase 3b: fixes for the Phase 3 findings, and the untested items

Date: 16 Nov 2026. Same binaries and isolated testnet as Phase 3
(`evidence/binary-SHA256SUMS.txt`). Isolation was re-checked before the run
(`evidence/isolation-20261116T194114Z.txt`). Every call went to the real
`veylorah-wallet-rpc` and `veylorahd`. Nothing was mocked. Raw rows are in
`evidence/phase3b-results.jsonl`, and the logs are `evidence/phase3b-run{1,2}.log`.

## The fixes

Both fixes live in `tests/escrow.py`. Phase 4 must carry them into Haveno's
trade wallet code.

| Finding | Fix |
| --- | --- |
| Imported multisig info is lost if the wallet is killed before `store` | `sync_round()` stores each wallet straight after `import_multisig_info`, then refreshes, runs `rescan_spent` and stores again. `sign()` stores after signing. |
| A restored stale backup needed a second, manual sync round | `sync()` repeats rounds until no participant reports `multisig_import_needed` (limit 3, then it raises). `propose()` retries through one more round on stale-data errors (limit 2) and never loops without bound. |

## Results

| Area | Case | Expected | Actual | Result |
| --- | --- | --- | --- | --- |
| Fix 1 | signer killed after `escrow.sync()`, restarted, signs | signs and pays out | 1 sync round, tx `605c9a03…c6e4` | PASS |
| Fix 2 | restore stale backup (showed 30 VEY, true 10), `escrow.sync()`, propose | correct balance, payout with no manual rounds | `sync()` used 2 rounds on its own, 0 propose retries, balance 10, tx `83b7f267…7d93` | PASS |
| Daemon double-spend | two plain txs spending one output | both built | built | PASS |
| | node-a gets A | accepted | OK | PASS |
| | node-a gets B while A is in its pool | rejected | `double_spend=true` | PASS |
| | node-b gets B after A is mined | rejected | `double_spend=true` | PASS |
| | chain state | A confirmed, B absent | A at 1018, B unknown | PASS |
| Multisig double-spend | one signer co-signs two conflicting payouts | (observed) | wallet refused the second: `-35 … stale data` | observed |
| Seed restore | restore buyer's multisig wallet from its seed only | 2/3 ready, same address | ready, same address, balance 10, `import_needed=true` | PASS |
| | spend with seed alone | refused | `-16 No transaction created` | PASS |
| | after one sync with the seller | balance right | 10 VEY, `import_needed=false` | PASS |
| | payout with seed-restored wallet + seller | accepted | tx `f32ecb85…6926` | PASS |
| Reorg | deposit block orphaned by a longer chain | deposit back in pool | node-a switched to node-b's chain, deposit in pool | PASS |
| | wallets after deposit reorg | none treat it as unlocked | all 3: balance 10, unlocked 0 | PASS |
| | deposit re-mined | full unlocked escrow | all 3 see 10 unlocked | PASS |
| | payout block orphaned | payout back in pool, not lost | in pool | PASS |
| | payout re-mined | confirmed once, escrow empty | at 1131, escrow 0 | PASS |

Run totals: run 1 had 21/22 pass. Run 2 re-ran the seed case only and had 7/7.

## Failure and what changed (not hidden)

Run 1, seed case: the deposit step failed with `-37 not enough unlocked money`
before the seed test began. The harness's funding wallet had been reopened
without a refresh, so it hadn't seen its latest unlocked change. Fix:
`fund()` refreshes the funding wallet before transferring. This was a
harness issue, not a VEY or multisig issue.

## What the seed answer means

A multisig wallet's seed restores the wallet, the escrow address and the
balance. It can't spend on its own: it needs fresh multisig info from a
partner first. The seed does **not** restore the trade contract, peer
identities, payment details, chat, dispute state or the partner's multisig
info. Haveno keeps those in its data directory, so **a recovery phrase alone
does not restore a pending trade**. Data directory backups remain essential.

## Still untested

> Update: re-run under the stricter escrow rules (run b5, 27/27), and the items
> below were then tested. See `docs/PHASE3C-RESULTS.md`.

- **Daemon rejection of a conflicting *multisig* payout.** The signer's wallet
  refused to co-sign a second conflicting payout before any daemon saw it.
  The plain-transaction test above shows the daemon rule itself works.
- **Kills during an RPC call**, as opposed to between calls.
- **Deep reorgs** (only ~10-15 block reorgs were tested), long confirmation
  delays and fee spikes.
- **Haveno's wallet patches and Haveno itself.** Everything here ran on the
  unpatched Veylorah core with test helpers, not Haveno.
