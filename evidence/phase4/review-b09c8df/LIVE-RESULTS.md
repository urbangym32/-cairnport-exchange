# Live testnet rows for the review of b09c8df (runs *-repro0033 on 0033, *-fix0034c* on 0034c)

Generated from evidence/phase4/results.jsonl. Isolated testnet only. Infra OBSERVED rows (offer retries) left out.

| Run | Case | Check | Result |
| --- | --- | --- | --- |
| p4-setup-repro0033 | setup | all Haveno nodes initialised on VEY_TESTNET | PASS |
| p4-setup-repro0033 | setup | arbitrator registered | PASS |
| p4-setup-repro0033 | binaries | every running monero-wallet-rpc is the patched build | PASS |
| p4-setup-repro0033 | setup | Haveno wallets use VEY testnet addresses (prefix 121 -> 'M') | PASS |
| p4-setup-repro0033 | setup | buyer and seller funded and unlocked | PASS |
| p4-setup-repro0033 | setup | payment accounts | PASS |
| p4-s20-unreachable-repro0033 | s20-witness-unreachable-restart | trade started | PASS |
| p4-s20-unreachable-repro0033 | s20-witness-unreachable-restart | witness down: seller refuses to sign (current state cannot be established) | PASS |
| p4-s20-unreachable-repro0033 | s20-witness-unreachable-restart | state before the restart with the witness back | PASS |
| p4-s20-unreachable-repro0033 | s20-witness-unreachable-restart | seller guard after restart: no recovery required | FAIL |
| p4-setup-fix0034c | setup | all Haveno nodes initialised on VEY_TESTNET | PASS |
| p4-setup-fix0034c | setup | arbitrator registered | PASS |
| p4-setup-fix0034c | binaries | every running monero-wallet-rpc is the patched build | PASS |
| p4-setup-fix0034c | setup | Haveno wallets use VEY testnet addresses (prefix 121 -> 'M') | PASS |
| p4-setup-fix0034c | setup | buyer and seller funded and unlocked | PASS |
| p4-setup-fix0034c | setup | payment accounts | PASS |
| p4-s20-halt-before-put-fix0034c | s20-crash-witness-before-put | trade started | PASS |
| p4-s20-halt-before-put-fix0034c | s20-crash-witness-before-put | seller crashed at witness-before-put | PASS |
| p4-s20-halt-before-put-fix0034c | s20-crash-witness-before-put | seller guard after restart: no recovery required | PASS |
| p4-s20-halt-before-put-fix0034c | s20-crash-witness-before-put | payout recipient amounts = agreed terms minus own share of fee | PASS |
| p4-s20-halt-before-put-fix0034c | s20-crash-witness-before-put | exactly one payout; seller guard not in recovery | PASS |
| p4-s20-halt-accepted-fix0034c | s20-crash-witness-accepted | trade started | PASS |
| p4-s20-halt-accepted-fix0034c | s20-crash-witness-accepted | seller crashed at witness-accepted | PASS |
| p4-s20-halt-accepted-fix0034c | s20-crash-witness-accepted | seller guard after restart: no recovery required | PASS |
| p4-s20-halt-accepted-fix0034c | s20-crash-witness-accepted | payout recipient amounts = agreed terms minus own share of fee | PASS |
| p4-s20-halt-accepted-fix0034c | s20-crash-witness-accepted | exactly one payout; seller guard not in recovery | PASS |
| p4-s20-halt-ack-saved-fix0034c | s20-crash-ack-saved | trade started | PASS |
| p4-s20-halt-ack-saved-fix0034c | s20-crash-ack-saved | seller crashed at ack-saved | PASS |
| p4-s20-halt-ack-saved-fix0034c | s20-crash-ack-saved | seller guard after restart: no recovery required | PASS |
| p4-s20-halt-ack-saved-fix0034c | s20-crash-ack-saved | payout recipient amounts = agreed terms minus own share of fee | PASS |
| p4-s20-halt-ack-saved-fix0034c | s20-crash-ack-saved | exactly one payout; seller guard not in recovery | PASS |
| p4-s20-refused-fix0034c | s20-overcap-refused-then-crash | trade started | PASS |
| p4-s20-refused-fix0034c | s20-overcap-refused-then-crash | over-cap payout refused, nothing published | PASS |
| p4-s20-refused-fix0034c | s20-overcap-refused-then-crash | seller killed after the refusal | PASS |
| p4-s20-refused-fix0034c | s20-overcap-refused-then-crash | seller guard after restart: no recovery required | PASS |
| p4-s20-refused-fix0034c | s20-overcap-refused-then-crash | payout recipient amounts = agreed terms minus own share of fee | PASS |
| p4-s20-refused-fix0034c | s20-overcap-refused-then-crash | exactly one payout; seller guard not in recovery | PASS |
| p4-s20-nowitness-fix0034c | s20-restart-without-witness-setting | trade started | PASS |
| p4-s20-nowitness-fix0034c | s20-restart-without-witness-setting | witnessed trade, seller without witness setting: refuses to sign, nothing published | PASS |
| p4-s20-nowitness-fix0034c | s20-restart-without-witness-setting | seller guard after restart: no recovery required | PASS |
| p4-s20-nowitness-fix0034c | s20-restart-without-witness-setting | payout recipient amounts = agreed terms minus own share of fee | PASS |
| p4-s20-nowitness-fix0034c | s20-restart-without-witness-setting | exactly one payout; seller guard not in recovery | PASS |
| p4-s20-backup-fix0034c | s20-backup-after-crash-stays-blocked | trade started | PASS |
| p4-s20-backup-fix0034c | s20-backup-after-crash-stays-blocked | backup taken right after the crash (holds unacknowledged witness states) | PASS |
| p4-s20-backup-fix0034c | s20-backup-after-crash-stays-blocked | seller guard after restart: no recovery required | PASS |
| p4-s20-backup-fix0034c | s20-backup-after-crash-stays-blocked | payout recipient amounts = agreed terms minus own share of fee | PASS |
| p4-s20-backup-fix0034c | s20-backup-after-crash-stays-blocked | exactly one payout; seller guard not in recovery | PASS |
| p4-s20-backup-fix0034c | s20-backup-after-crash-stays-blocked | restored backup is blocked by the witness (recovery required) | PASS |
| p4-s20-backup-fix0034c | s20-backup-after-crash-stays-blocked | restored copy signs nothing new; still exactly one payout | PASS |
| p4-s8-fix0034c | s8b-fee-cap-refusal | seller restarted with a test fee cap below the payout fee | PASS |
| p4-s8-fix0034c | s8b-fee-cap-refusal | seller refuses a payout whose fee exceeds the cap; nothing published | PASS |
| p4-s8-fix0034c | s8b-fee-cap-refusal | payout recipient amounts = agreed terms minus own share of fee | PASS |
| p4-s8-fix0034c | s8b-fee-cap-refusal | same agreed amounts settle once the fee is within the cap | PASS |
| p4-s12-witness-fix0034c | s12-witness-full-rollback | seller daemon runs with the external witness | PASS |
| p4-s12-witness-fix0034c | s12-witness-full-rollback | trade started | PASS |
| p4-s12-witness-fix0034c | s12-witness-full-rollback | seller data directory and guard anchor backed up together | PASS |
| p4-s12-witness-fix0034c | s12-witness-full-rollback | trade advanced after backup | PASS |
| p4-s12-witness-fix0034c | s12-witness-full-rollback | data directory and anchor restored (local copies agree) | PASS |
| p4-s12-witness-fix0034c | s12-witness-full-rollback | guard detects the rollback through the witness and requires recovery | PASS |
| p4-s12-witness-fix0034c | s12-witness-full-rollback | restored seller refuses to sign; no payout while recovery is required | PASS |
| p4-s12-witness-fix0034c | s12-witness-full-rollback | recovery applied after escrow proven unspent, witness records merged | PASS |
| p4-s12-witness-fix0034c | s12-witness-full-rollback | payout recipient amounts = agreed terms minus own share of fee | PASS |
| p4-s12-witness-fix0034c | s12-witness-full-rollback | exactly one payout tx after recovery | PASS |
| p4-s19-restart-fix0034c | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: only the buyer's deposit is on chain; the other is  | PASS |
| p4-s19-restart-fix0034c | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: the buyer opened a dispute; the arbitrator has it ( | PASS |
| p4-s19-restart-fix0034c | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: ruling refunds the buyer's whole escrow minus the p | PASS |
| p4-s19-restart-fix0034c | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: after the lost response the spend stays recorded (S | PASS |
| p4-s19-restart-fix0034c | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: Haveno killed; the spend flushed from both pools (n | PASS |
| p4-s19-restart-fix0034c | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: after the restart the identical signed spend (same  | PASS |
| p4-s19-restart-fix0034c | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: one confirmed spend of one deposit input invalidate | PASS |
| p4-s19-restart-fix0034c | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: RELEASED with the same spend; one spend ever signed | PASS |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | recovery seller-only spend: disposable wallet created on a separate wallet-rpc | PASS |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | recovery seller-only spend: only the seller's deposit is on chain; the other is kept off-chain | PASS |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | recovery seller-only spend: the seller opened a dispute; the arbitrator has it (the refund needs the arbitrato | PASS |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | recovery seller-only spend: ruling refunds the seller's whole escrow minus the payout fee | PASS |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | recovery seller-only spend: node B holds the signed deposit (unrelayed) during recovery | PASS |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | recovery seller-only spend: recovery RELEASED by itself | PASS |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | recovery seller-only spend: one confirmed spend of one deposit input invalidates the deposit (0030 spends only | PASS |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | recovery seller-only spend: every recovered output (the spend's output and the released inputs) sent to the di | PASS |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | recovery seller-only spend: disposable wallet received, confirmed and unlocked every recovered output | PASS |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | recovery seller-only spend: loser's balance = before - recovery fee - what it sent away; reservations unchange | PASS |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | recovery seller-only spend: the kept deposit broadcast after recovery is refused as a double spend and never m | PASS |
| p4-consolidate-fix0034c | harness | main wallet consolidated into large outputs (bob) | FAIL |
| p4-s19-restart-fix0034cb | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: only the buyer's deposit is on chain; the other is  | PASS |
| p4-s19-restart-fix0034cb | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: the buyer opened a dispute; the arbitrator has it ( | PASS |
| p4-s19-restart-fix0034cb | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: ruling refunds the buyer's whole escrow minus the p | PASS |
| p4-s19-restart-fix0034cb | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: after the lost response the spend stays recorded (S | PASS |
| p4-s19-restart-fix0034cb | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: Haveno killed; the spend flushed from both pools (n | PASS |
| p4-s19-restart-fix0034cb | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: after the restart the identical signed spend (same  | PASS |
| p4-s19-restart-fix0034cb | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: one confirmed spend of one deposit input invalidate | PASS |
| p4-s19-restart-fix0034cb | s19-review-f6b3f44 | accepted, response lost, restart, daemon forgot the spend: RELEASED with the same spend; one spend ever signed | PASS |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | recovery seller-only spend: disposable wallet created on a separate wallet-rpc | PASS |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | recovery seller-only spend: only the seller's deposit is on chain; the other is kept off-chain | PASS |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | recovery seller-only spend: the seller opened a dispute; the arbitrator has it (the refund needs the arbitrato | PASS |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | recovery seller-only spend: ruling refunds the seller's whole escrow minus the payout fee | PASS |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | recovery seller-only spend: node B holds the signed deposit (unrelayed) during recovery | PASS |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | recovery seller-only spend: recovery RELEASED by itself | PASS |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | recovery seller-only spend: one confirmed spend of one deposit input invalidates the deposit (0030 spends only | PASS |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | recovery seller-only spend: every recovered output (the spend's output and the released inputs) sent to the di | PASS |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | recovery seller-only spend: disposable wallet received, confirmed and unlocked every recovered output | PASS |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | recovery seller-only spend: loser's balance = before - recovery fee - what it sent away; reservations unchange | PASS |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | recovery seller-only spend: the kept deposit broadcast after recovery is refused as a double spend and never m | PASS |
| p4-s20-unreachable-fix0034cc | s20-witness-unreachable-restart | trade started | PASS |
| p4-s20-unreachable-fix0034cc | s20-witness-unreachable-restart | witness down: seller refuses to sign (current state cannot be established) | PASS |
| p4-s20-unreachable-fix0034cc | s20-witness-unreachable-restart | state before the restart with the witness back | PASS |
| p4-s20-unreachable-fix0034cc | s20-witness-unreachable-restart | seller guard after restart: no recovery required | PASS |
| p4-s20-unreachable-fix0034cc | s20-witness-unreachable-restart | payout recipient amounts = agreed terms minus own share of fee | PASS |
| p4-s20-unreachable-fix0034cc | s20-witness-unreachable-restart | exactly one payout; seller guard not in recovery | PASS |
| p4-consolidate-fix0034cb | harness | main wallet consolidated into large outputs (bob) | PASS |
| p4-s8ac-fix0034cb | s8a-sustained-fee-pressure | traffic running before trade | OBSERVED |
| p4-fund-bob-fix0034c | harness | seller topped up with 2 large outputs from the test miner (300 VEY) | PASS |
| p4-consolidate-fix0034cc | harness | main wallet consolidated into large outputs (bob) | FAIL |
| p4-s10c-fix0034cc | s10c-threshold-above-finalization-30 | stored requirement matches max(10, ceil(2 x escrow / reward)) and exceeds 30 | PASS |
| p4-s10c-fix0034cc | s10c-threshold-above-finalization-30 | deposits not treated as unlocked before the threshold | PASS |
| p4-s10c-fix0034cc | s10c-threshold-above-finalization-30 | payout recipient amounts = agreed terms minus own share of fee | PASS |
| p4-s8ac-fix0034cc | s8a-sustained-fee-pressure | traffic running before trade | OBSERVED |
| p4-s8c-fix0034c | s8c-fee-rise-mid-trade | trade agreed and funded with an empty pool | PASS |
| p4-s8c-fix0034c | s8c-fee-rise-mid-trade | traffic running after the trade was agreed | OBSERVED |
| p4-s8c-fix0034c | s8c-fee-rise-mid-trade | payout fee rose with the chain load (at least 2x the no-load payout fee on this build) | PASS |
| p4-s8c-fix0034c | s8c-fee-rise-mid-trade | payout recipient amounts = agreed terms minus own share of fee | PASS |
| p4-s8c-fix0034c | s8c-fee-rise-mid-trade | payout fee within cap | PASS |
| p4-s8c-fix0034c | s8c-fee-rise-mid-trade | guard allocation equals contract terms (fee rise not folded into agreed amounts) | PASS |
