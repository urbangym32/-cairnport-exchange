### evidence/phase4/results.jsonl

| Run | Case | PASS | FAIL | OBSERVED | EXPECTED_REFUSAL |
| --- | --- | --- | --- | --- | --- |
| p4-setup1 | setup | 3 | 0 | 0 | 0 |
| p4-setup1 | binaries | 1 | 0 | 0 | 0 |
| p4-setup2 | setup | 5 | 0 | 0 | 0 |
| p4-setup2 | binaries | 1 | 0 | 0 | 0 |
| p4-s1-run2 | infra | 0 | 0 | 3 | 0 |
| p4-s1-run3 | s1-success | 8 | 0 | 3 | 0 |
| p4-s2_dispute-BUYER-run1 | s2-dispute-buyer | 7 | 1 | 0 | 0 |
| p4-s2_dispute-SELLER-run1 | s2-dispute-seller | 8 | 0 | 0 | 0 |
| p4-s3_cancel-run1 | s3-cancel | 5 | 0 | 0 | 0 |
| p4-s4_crash-run1 | s4-crash | 1 | 0 | 0 | 0 |
| 20261117T021931Z | s4-crash | 0 | 0 | 1 | 0 |
| p4-s2_dispute-BUYER-run2 | s2-dispute-buyer | 8 | 0 | 0 | 0 |
| 20261117T022056Z | setup | 0 | 0 | 1 | 0 |
| p4-s5_backup-a-run2 | infra | 0 | 0 | 5 | 0 |
| p4-s9-run1 | s9-mainnet-refused | 3 | 0 | 0 | 0 |
| p4-s5_backup-b-run2 | infra | 0 | 0 | 1 | 0 |
| 20261117T022434Z | s4-crash-run1-resume | 2 | 0 | 0 | 0 |
| p4-s5_backup-b-run2 | s5b-anchor-lost | 5 | 1 | 0 | 0 |
| p4-s4_crash-run3 | s4-crash | 10 | 0 | 0 | 0 |
| p4-s6_reorg-run3 | s6-reorg | 1 | 0 | 0 | 0 |
| p4-s7_delayed-a-run3 | infra | 0 | 0 | 3 | 0 |
| p4-s7_delayed-a-run3 | s7a-daemon-unresponsive-at-submit | 4 | 0 | 3 | 0 |
| p4-s7_delayed-b-run3 | s7b-payout-unmined | 3 | 1 | 0 | 0 |
| p4-setup3-newjar | setup | 5 | 0 | 0 | 0 |
| p4-setup3-newjar | binaries | 1 | 0 | 0 | 0 |
| p4-s6-run3-leftover | s6-reorg-run3-leftover | 2 | 0 | 0 | 0 |
| p4-s1_success-run4 | s1-success | 9 | 0 | 3 | 0 |
| p4-s5_backup-a-run4 | s5a-restore-old-datadir | 5 | 1 | 3 | 0 |
| p4-s5_backup-b-run4 | s5b-anchor-lost | 6 | 1 | 0 | 0 |
| p4-s6_reorg-run4 | s6-reorg | 8 | 3 | 0 | 0 |
| p4-setup4-fix6jar | setup | 5 | 0 | 0 | 0 |
| p4-setup4-fix6jar | binaries | 1 | 0 | 0 | 0 |
| p4-s5_backup-b-run5 | infra | 0 | 0 | 2 | 0 |
| p4-s5_backup-b-run5 | s5b-anchor-lost | 5 | 1 | 0 | 0 |
| p4-s5_backup-a-run5 | infra | 0 | 0 | 5 | 0 |
| p4-s1_success-run5 | s1-success | 9 | 0 | 3 | 0 |
| p4-setup5-final | setup | 5 | 0 | 0 | 0 |
| p4-setup5-final | binaries | 1 | 0 | 0 | 0 |
| p4-settle-stuck | s5a-run4-stuck-after-restore | 4 | 0 | 1 | 0 |
| p4-settle-stuck | s5b-run4-stuck-after-payoutless-message | 4 | 0 | 2 | 0 |
| p4-s5_backup-b-run6 | s5b-anchor-lost | 6 | 1 | 0 | 0 |
| p4-s5_backup-a-run6 | s5a-restore-old-datadir | 5 | 0 | 0 | 0 |
| p4-s5b-run5-leftover | s5b-run5-leftover-recovery-at-confirm | 0 | 1 | 0 | 0 |
| p4-setup6-final | setup | 5 | 0 | 0 | 0 |
| p4-setup6-final | binaries | 1 | 0 | 0 | 0 |
| p4-leftovers-final | s5b-run5-leftover-after-0009 | 2 | 0 | 0 | 0 |
| p4-leftovers-final | s5b-run6-leftover-after-0009 | 2 | 0 | 0 | 0 |
| p4-settle-stuck | s5a-run6-stuck-after-restore | 4 | 0 | 1 | 0 |
| p4-s5_backup-b-run7 | s5b-anchor-lost | 8 | 0 | 0 | 0 |
| p4-s5_backup-a-run7 | s5a-restore-old-datadir | 6 | 0 | 3 | 0 |
| p4-s1_success-run7 | s1-success | 9 | 0 | 3 | 0 |
| p4-s7_delayed-b-run7 | s7b-payout-unmined | 4 | 0 | 0 | 0 |
| p4-s7_delayed-c-run7 | s7c-submit-timeout-x2 | 3 | 0 | 1 | 0 |
| p4-s7_delayed-ct-run7 | s7c-submit-temporary-x2 | 3 | 0 | 1 | 0 |
| p4-settle-stuck | s5a-run7-stuck-after-restore | 4 | 0 | 1 | 0 |
| p4-s8_fees-b-run7 | s8b-fee-cap-refusal | 2 | 0 | 0 | 0 |
| p4-s10_confirmations-b-run7 | s10b-offer-refused-above-cap | 3 | 0 | 0 | 0 |
| p4-s2_dispute-BUYER-run7 | s2-dispute-buyer | 8 | 0 | 0 | 0 |
| p4-s8_fees-a-run7 | s8a-sustained-fee-pressure | 4 | 1 | 1 | 0 |
| p4-s6_reorg-run7 | s6-reorg | 2 | 1 | 0 | 0 |
| p4-setup7-final0010 | setup | 10 | 0 | 1 | 0 |
| p4-setup7-final0010 | binaries | 2 | 0 | 0 | 0 |
| p4-leftovers-final | s6-run7-leftover | 2 | 0 | 0 | 0 |
| p4-settle-stuck | s8b-run7-stuck-after-payoutless-message | 1 | 0 | 1 | 0 |
| p4-s8_fees-b-run8 | s8b-fee-cap-refusal | 4 | 0 | 0 | 0 |
| p4-s10_confirmations-a-run8 | s10a-threshold-above-10 | 3 | 0 | 0 | 0 |
| p4-s5_backup-b-run8 | s5b-anchor-lost | 8 | 0 | 0 | 0 |
| p4-s1_success-run8 | s1-success | 9 | 0 | 3 | 0 |
| p4-s6_reorg-run8 | s6-reorg | 6 | 3 | 0 | 0 |
| p4-s8_fees-a-run8 | s8a-sustained-fee-pressure | 4 | 1 | 1 | 0 |
| p4-deepreorg-aftermath | deepreorg-aftermath | 1 | 0 | 1 | 0 |
| p4-setup8-final0011 | setup | 5 | 0 | 0 | 0 |
| p4-setup8-final0011 | binaries | 1 | 0 | 0 | 0 |
| p4-s6_reorg-run9 | s6-reorg | 8 | 2 | 1 | 0 |
| p4-setup9-final0012 | setup | 10 | 0 | 1 | 0 |
| p4-setup9-final0012 | binaries | 2 | 0 | 0 | 0 |
| p4-s6_reorg-run10 | s6-reorg | 10 | 0 | 1 | 0 |
| p4-deepreorg-aftermath-r6 | deepreorg-aftermath | 0 | 0 | 2 | 0 |
| p4-setup10-after-r6 | setup | 5 | 0 | 0 | 0 |
| p4-setup10-after-r6 | binaries | 1 | 0 | 0 | 0 |
| p4-leftovers-final0012 | s6-run8-leftover | 2 | 0 | 0 | 0 |
| p4-s9_mainnet_refused-run11 | s9-mainnet-refused | 3 | 0 | 0 | 0 |
| p4-s1_success-run11 | s1-success | 8 | 1 | 4 | 0 |
| p4-s3_cancel-run11 | s3-cancel | 2 | 1 | 0 | 0 |
| p4-s10_confirmations-c-control0012 | s10c-threshold-above-finalization-30 | 2 | 1 | 0 | 0 |
| p4-setup11-final0013 | setup | 10 | 0 | 1 | 0 |
| p4-setup11-final0013 | binaries | 2 | 0 | 0 | 0 |
| p4-s10_confirmations-c-run12 | s10c-threshold-above-finalization-30 | 0 | 1 | 0 | 0 |
| p4-s10_confirmations-a-run12 | s10a-threshold-above-10 | 3 | 0 | 0 | 0 |
| p4-s10_confirmations-b-run12 | s10b-offer-refused-above-cap | 3 | 0 | 0 | 0 |
| p4-s9_mainnet_refused-run12 | s9-mainnet-refused | 3 | 0 | 0 | 0 |
| p4-s1_success-run12 | s1-success | 9 | 0 | 3 | 0 |
| p4-s3_cancel-run12 | s3-cancel | 5 | 0 | 0 | 0 |
| p4-s2_dispute-BUYER-run12 | s2-dispute-buyer | 8 | 0 | 0 | 0 |
| p4-s2_dispute-SELLER-run12 | s2-dispute-seller | 8 | 0 | 0 | 0 |
| p4-s4_crash-run12 | s4-crash | 10 | 0 | 0 | 0 |
| p4-s5_backup-b-run12 | s5b-anchor-lost | 8 | 0 | 0 | 0 |
| p4-s5_backup-a-run12 | s5a-restore-old-datadir | 6 | 0 | 3 | 0 |
| p4-s6_reorg-run12 | s6-reorg | 10 | 0 | 1 | 0 |
| p4-s7_delayed-a-run12 | s7a-daemon-unresponsive-at-submit | 4 | 0 | 3 | 0 |
| p4-s7_delayed-b-run12 | s7b-payout-unmined | 4 | 0 | 0 | 0 |
| p4-s7_delayed-c-run12 | s7c-submit-timeout-x2 | 3 | 0 | 1 | 0 |
| p4-s7_delayed-ct-run12 | s7c-submit-temporary-x2 | 3 | 0 | 1 | 0 |
| p4-s8_fees-b-run12 | s8b-fee-cap-refusal | 4 | 0 | 0 | 0 |
| p4-s8_fees-a-run12 | s8a-sustained-fee-pressure | 4 | 1 | 1 | 0 |
| p4-s10_confirmations-c-run12b | s10c-threshold-above-finalization-30 | 3 | 0 | 0 | 0 |
| p4-s1_success-run12b | s1-success | 8 | 1 | 4 | 0 |
| p4-settle-stuck-final0013 | s5a-run12-stuck-after-restore | 4 | 0 | 1 | 0 |
| p4-setup12-gapfix | setup | 5 | 0 | 0 | 0 |
| p4-setup12-gapfix | binaries | 1 | 0 | 0 | 0 |
| p4-s8_fees-c-run1 | s8c-fee-rise-mid-trade | 5 | 0 | 1 | 0 |
| p4-s11-run1 | s11-walletrpc-access | 176 | 0 | 2 | 0 |
| p4-setup13-witness | setup | 5 | 0 | 0 | 0 |
| p4-setup13-witness | binaries | 1 | 0 | 0 | 0 |
| p4-s12-witness-run1 | s12-witness-full-rollback | 5 | 1 | 0 | 0 |
| p4-setup14-witness | setup | 5 | 0 | 0 | 0 |
| p4-setup14-witness | binaries | 1 | 0 | 0 | 0 |
| p4-s1_success-witness-run1 | s1-success | 9 | 0 | 3 | 0 |
| p4-s12-witness-run2 | s12-witness-full-rollback | 0 | 1 | 0 | 0 |
| p4-s2_dispute-witness-run1 | s2-dispute-seller | 8 | 0 | 0 | 0 |
| p4-settle-stuck-witness | s12-run1-stuck-after-restore | 4 | 0 | 1 | 0 |
| p4-s12-witness-run3 | s12-witness-full-rollback | 8 | 1 | 0 | 0 |
| p4-settle-stuck-witness-s12run3 | s12-run3-stuck-after-restore | 4 | 0 | 1 | 0 |
| p4-setup15-final0019 | setup | 5 | 0 | 0 | 0 |
| p4-setup15-final0019 | binaries | 0 | 1 | 0 | 0 |
| p4-s11-final0019 | s11-walletrpc-access | 56 | 0 | 2 | 0 |
| p4-s13-final0019 | s13-witness-per-node-auth | 8 | 0 | 0 | 0 |
| p4-s12-witness-final0019 | s12-witness-full-rollback | 10 | 0 | 0 | 0 |
| p4-binaries-final0019 | binaries | 1 | 0 | 0 | 0 |
| p4-s5_backup-a-final0019 | s5a-restore-old-datadir | 9 | 0 | 1 | 0 |
| p4-s8_fees-a-final0019 | s8a-sustained-fee-pressure | 4 | 1 | 1 | 0 |
| p4-s14-final0019 | s14-deep-reorg-auto-rescan | 1 | 2 | 0 | 0 |
| p4-s8_fees-a-final0019b | s8a-sustained-fee-pressure | 0 | 1 | 1 | 0 |
| p4-s14-final0019b | infra | 0 | 0 | 5 | 0 |
| p4-s14-final0019c | s14-deep-reorg-auto-rescan | 5 | 2 | 2 | 0 |
| p4-s8_fees-a-final0019c | s8a-sustained-fee-pressure | 0 | 1 | 2 | 0 |
| p4-s14-final0019d | s14-deep-reorg-auto-rescan | 5 | 2 | 2 | 0 |
| p4-deepreorg-autorescan-final0021 | s14-deep-reorg-auto-rescan | 2 | 0 | 0 | 0 |
| p4-s8_fees-a-final0021 | s8a-sustained-fee-pressure | 1 | 1 | 1 | 0 |
| p4-s14-final0021 | s14-deep-reorg-auto-rescan | 5 | 2 | 2 | 0 |
| p4-s14-final0021-retry | s14-deep-reorg-auto-rescan | 2 | 0 | 0 | 0 |
| p4-setup-final0022 | setup | 5 | 0 | 0 | 0 |
| p4-setup-final0022 | binaries | 1 | 0 | 0 | 0 |
| p4-s8_fees-a-final0022 | s8a-sustained-fee-pressure | 0 | 1 | 1 | 0 |
| p4-s8_fees-a-final0022 | infra | 0 | 0 | 5 | 0 |
| p4-s8_fees-a-final0022b | s8a-sustained-fee-pressure | 4 | 1 | 3 | 0 |
| p4-setup-fee0024 | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0024 | binaries | 1 | 0 | 0 | 0 |
| p4-s15-quote-fee0024 | s15-fee-review | 10 | 0 | 1 | 0 |
| p4-s15-quote-fee0024 | s15-fee-review no load | 1 | 0 | 0 | 0 |
| p4-s15-oneside-fee0024 | s15-fee-review | 1 | 1 | 0 | 0 |
| p4-s15-small-fee0024 | s15-fee-review | 4 | 3 | 5 | 0 |
| p4-s15-small-fee0024 | s15-fee-review small 1.0 | 1 | 0 | 0 | 0 |
| p4-s15-small-fee0024 | s15-fee-review small 2.0 | 1 | 0 | 0 | 0 |
| p4-s15-load-fee0024 | s15-fee-review | 4 | 1 | 2 | 0 |
| p4-setup-fee0025 | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0025 | binaries | 1 | 0 | 0 | 0 |
| p4-setup-fee0026 | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0026 | binaries | 1 | 0 | 0 | 0 |
| p4-s15-oneside-fee0026 | s15-fee-review | 3 | 2 | 0 | 0 |
| p4-s15-small-fee0026 | s15-fee-review | 10 | 1 | 11 | 0 |
| p4-s15-small-fee0026 | s15-fee-review small 0.26 | 1 | 0 | 0 | 0 |
| p4-s15-small-fee0026 | s15-fee-review small 0.51 | 1 | 0 | 0 | 0 |
| p4-s15-small-fee0026 | s15-fee-review small 1.01 | 1 | 0 | 0 | 0 |
| p4-s15-small-fee0026 | s15-fee-review small 2.01 | 1 | 0 | 0 | 0 |
| p4-s15-small-fee0026 | s15-fee-review small 5.01 | 1 | 0 | 0 | 0 |
| p4-s15-load-fee0026 | s15-fee-review | 20 | 0 | 6 | 0 |
| p4-s15-load-fee0026 | s15-fee-review load cooperative | 1 | 0 | 0 | 0 |
| p4-s15-load-fee0026 | s15-fee-review load arbitrated | 1 | 0 | 0 | 0 |
| p4-s15-load-fee0026 | s15-fee-review load restart | 1 | 0 | 0 | 0 |
| p4-setup-fee0027 | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0027 | binaries | 1 | 0 | 0 | 0 |
| p4-s15-oneside-fee0027 | s15-fee-review | 1 | 0 | 0 | 0 |
| p4-s15-oneside-fee0027b | s15-fee-review | 5 | 1 | 0 | 0 |
| p4-setup-fee0029 | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0029 | binaries | 1 | 0 | 0 | 0 |
| p4-s15-oneside-seller-fee0029 | s15-fee-review | 7 | 0 | 0 | 0 |
| p4-s15-oneside-buyer-fee0029 | s15-fee-review | 7 | 0 | 0 | 0 |
| p4-s15-arbrestart-fee0029 | s15-fee-review | 4 | 2 | 0 | 0 |
| p4-s15-approval-fee0029 | s15-fee-review | 7 | 6 | 0 | 0 |
| p4-s15-arbrestart-fee0029b | s15-fee-review | 5 | 0 | 1 | 0 |
| p4-s15-approval-fee0029b | s15-fee-review | 7 | 6 | 0 | 0 |
| p4-setup-fee0028b | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0028b | binaries | 1 | 0 | 0 | 0 |
| p4-s15-droprecord-maker-fee0028b | s15-fee-review | 2 | 0 | 0 | 0 |
| p4-s15-droprecord-taker-fee0028b | s15-fee-review | 2 | 0 | 0 | 0 |
| p4-s15-approval-fee0028b | s15-fee-review | 12 | 1 | 0 | 0 |
| p4-s15-approval-fee0028b | infra | 0 | 0 | 14 | 0 |
| p4-setup-fee0028c | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0028c | binaries | 1 | 0 | 0 | 0 |
| p4-s15-approval-fee0028c | s15-fee-review | 16 | 0 | 0 | 0 |
| p4-s15-approval-fee0028c | s15-fee-review approval c | 1 | 0 | 0 | 0 |
| p4-s15-oneside-seller-fee0028c | s15-fee-review | 7 | 0 | 0 | 0 |
| p4-s15-oneside-buyer-fee0028c | s15-fee-review | 7 | 0 | 0 | 0 |
| p4-s15-droprecord-maker-fee0028c | s15-fee-review | 2 | 0 | 0 | 0 |
| p4-s15-droprecord-taker-fee0028c | s15-fee-review | 2 | 0 | 0 | 0 |
| p4-setup-fee0029r | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0029r | binaries | 1 | 0 | 0 | 0 |
| p4-s15-recovery-seller-normal-fee0029r | s15-fee-review | 6 | 1 | 0 | 0 |
| p4-setup-fee0029s | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0029s | binaries | 1 | 0 | 0 | 0 |
| p4-s15-recovery-seller-normal-fee0029s | s15-fee-review | 10 | 0 | 0 | 0 |
| p4-s15-recovery-buyer-normal-fee0029s | s15-fee-review | 10 | 0 | 0 | 0 |
| p4-s15-payoutevict-fee0029s | s15-fee-review | 3 | 0 | 0 | 0 |
| p4-s15-payoutevict-fee0029s | s15-fee-review payout evicted | 1 | 0 | 0 | 0 |
| p4-s15-payoutevict-long-fee0029s | s15-fee-review | 3 | 1 | 1 | 0 |
| p4-s15-payoutevict-long-fee0029s | s15-fee-review payout evicted for 6 blocks | 1 | 0 | 0 | 0 |
| p4-s15-recovery-seller-race-fee0029s | s15-fee-review | 2 | 1 | 0 | 0 |
| p4-s15-recovery-buyer-outage-fee0029s | s15-fee-review | 5 | 1 | 0 | 0 |
| p4-s15-recovery-seller-restart-fee0029s | s15-fee-review | 10 | 0 | 0 | 0 |
| p4-s15-recovery-seller-race-fee0029t | s15-fee-review | 6 | 0 | 0 | 0 |
| p4-s15-recovery-buyer-outage-fee0029t | s15-fee-review | 9 | 0 | 0 | 0 |
| p4-setup-fee0030 | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0030 | binaries | 1 | 0 | 0 | 0 |
| p4-s16-recovery-seller-spend-fee0030 | s16-review-9507ffa | 9 | 2 | 0 | 0 |
| p4-s16-recovery-buyer-spend-fee0030 | s16-review-9507ffa | 10 | 1 | 0 | 0 |
| p4-s16-recovery-seller-feelimit-fee0030 | s16-review-9507ffa | 7 | 0 | 0 | 0 |
| p4-s16-recovery-seller-reorg-fee0030 | s16-review-9507ffa | 10 | 1 | 0 | 0 |
| p4-s16-recovery-buyer-reorgconf-fee0030 | s16-review-9507ffa | 5 | 1 | 0 | 0 |
| p4-s16-payoutguard-fee0030 | s16-review-9507ffa | 3 | 1 | 1 | 0 |
| p4-s16-payoutguard-fee0030 | s16-review-9507ffa payout guard | 1 | 0 | 0 | 0 |
| p4-s16-mixedload-fee0030 | s16-review-9507ffa | 0 | 1 | 0 | 0 |
| p4-setup-fee0030b | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0030b | binaries | 1 | 0 | 0 | 0 |
| p4-s16-recovery-seller-spend-fee0030b | s16-review-9507ffa | 11 | 1 | 0 | 0 |
| p4-s16-recovery-buyer-spend-fee0030b | s16-review-9507ffa | 11 | 1 | 0 | 0 |
| p4-s16-recovery-seller-reorg-fee0030b | s16-review-9507ffa | 11 | 0 | 0 | 0 |
| p4-s16-recovery-buyer-reorgconf-fee0030b | s16-review-9507ffa | 5 | 1 | 0 | 0 |
| p4-s16-payoutguard-fee0030b | s16-review-9507ffa | 0 | 1 | 0 | 0 |
| p4-s16-mixedload-fee0030b | s16-review-9507ffa | 1 | 1 | 0 | 0 |
| p4-s16-recovery-buyer-reorgconf-fee0030c | s16-review-9507ffa | 0 | 1 | 0 | 0 |
| p4-harness-fixspent-fee0030c | harness | 2 | 0 | 0 | 0 |
| p4-s16-payoutguard-fee0030c | s16-review-9507ffa | 0 | 1 | 0 | 0 |
| p4-s16-payoutguard-fee0030d | s16-review-9507ffa | 0 | 1 | 0 | 0 |
| p4-s16-mixedload-fee0030c-stopped | s16-review-9507ffa | 0 | 1 | 0 | 0 |
| p4-s16-payoutguard-fee0030e | s16-review-9507ffa | 4 | 0 | 0 | 0 |
| p4-s16-payoutguard-fee0030e | s16-review-9507ffa payout guard | 1 | 0 | 0 | 0 |
| p4-s16-mixedload-fee0030c | s16-review-9507ffa | 1 | 1 | 2 | 0 |
| p4-s16-recovery-buyer-reorgconf-fee0030d | s16-review-9507ffa | 8 | 0 | 0 | 0 |
| p4-s16-mixedload-fee0030d | s16-review-9507ffa | 4 | 2 | 2 | 0 |
| p4-s16-mixedload-fee0030d | s16-review-9507ffa mixed-rate load | 1 | 0 | 0 | 0 |
| p4-setup-fee0031 | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0031 | binaries | 1 | 0 | 0 | 0 |
| p4-s16-mixedload-fee0031 | s16-review-9507ffa | 7 | 0 | 1 | 0 |
| p4-s16-mixedload-fee0031 | s16-review-9507ffa mixed-rate load | 1 | 0 | 0 | 0 |
| p4-setup-fee0032 | setup | 6 | 0 | 0 | 0 |
| p4-setup-fee0032 | binaries | 2 | 0 | 0 | 0 |
| p4-setup-fee0032b | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0032b | binaries | 1 | 0 | 0 | 0 |
| p4-s17-toolauth-fee0032 | s17-review-8972622 | 0 | 1 | 1 | 0 |
| p4-s17-depth-slow-fee0032 | s17-review-8972622 | 9 | 0 | 0 | 0 |
| p4-s17-depth-fail-fee0032 | s17-review-8972622 | 10 | 0 | 0 | 0 |
| p4-s17-halt-fee0032 | s17-review-8972622 | 6 | 0 | 0 | 0 |
| p4-s16-recovery-seller-reorg-fee0032 | s16-review-9507ffa | 11 | 0 | 0 | 0 |
| p4-s17-toolauth-fee0032b | s17-review-8972622 | 1 | 0 | 0 | 0 |
| p4_s18_tamper_a | s18-multisig-tamper | 9 | 1 | 0 | 0 |
| p4_s18_tamper_b | s18-multisig-tamper | 10 | 1 | 0 | 0 |
| p4-setup-fee0033 | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0033 | binaries | 1 | 0 | 0 | 0 |
| 20261119T201333Z | harness | 1 | 0 | 0 | 0 |
| 20261119T201425Z | harness | 1 | 0 | 0 | 0 |
| p4_s18_tamper_c | s18-multisig-tamper | 2 | 1 | 0 | 0 |
| p4_s18_tamper_d | s18-multisig-tamper | 10 | 1 | 0 | 0 |
| p4-setup-fee0033b | setup | 5 | 0 | 0 | 0 |
| p4-setup-fee0033b | binaries | 1 | 0 | 0 | 0 |
| p4-s19-lost-fee0033b | s19-review-f6b3f44 | 6 | 0 | 0 | 0 |
| p4-s19-restart-fee0033b | s19-review-f6b3f44 | 4 | 1 | 0 | 0 |
| p4-s19-delayed-fee0033b | s19-review-f6b3f44 | 7 | 1 | 0 | 0 |
| p4-s19-durable-fee0033b | s19-review-f6b3f44 | 8 | 0 | 0 | 0 |
| p4-s17-halt-fee0033b | s17-review-8972622 | 6 | 0 | 0 | 0 |
| p4-s17-depth-fail-fee0033b | s17-review-8972622 | 9 | 1 | 0 | 0 |
| p4-s16-recovery-seller-reorg-fee0033b | s16-review-9507ffa | 9 | 1 | 0 | 0 |
| p4-s19-restart-fee0033c | s19-review-f6b3f44 | 8 | 0 | 0 | 0 |
| 20261119T224007Z | harness | 1 | 0 | 0 | 0 |
| 20261119T224100Z | harness | 1 | 0 | 0 | 0 |
| p4_s18_tamper_f | s18-multisig-tamper | 3 | 0 | 0 | 0 |
| p4-s19-delayed-fee0033c | s19-review-f6b3f44 | 8 | 0 | 0 | 0 |
| p4-s16-recovery-seller-reorg-fee0033c | s16-review-9507ffa | 11 | 0 | 0 | 0 |
| 20261119T230518Z | harness | 1 | 0 | 0 | 0 |
| 20261119T230602Z | harness | 1 | 0 | 0 | 0 |
| p4-setup-final0033 | setup | 5 | 0 | 0 | 0 |
| p4-setup-final0033 | binaries | 1 | 0 | 0 | 0 |
| p4-s1-final0033 | s1-success | 10 | 0 | 3 | 0 |
| p4-s2-seller-final0033 | infra | 0 | 0 | 1 | 0 |
| 20261119T231130Z | harness | 1 | 0 | 0 | 0 |
| 20261119T231219Z | harness | 1 | 0 | 0 | 0 |
| p4-setup-final0033b | setup | 5 | 0 | 0 | 0 |
| p4-setup-final0033b | binaries | 1 | 0 | 0 | 0 |
| p4-s17-depth-fail-fee0033d | s17-review-8972622 | 10 | 0 | 0 | 0 |
| p4-s2-buyer-final0033 | s2-dispute-buyer | 8 | 0 | 0 | 0 |
| p4-s2-seller-final0033 | s2-dispute-seller | 8 | 0 | 0 | 0 |
| p4-s3-final0033 | s3-cancel | 5 | 0 | 0 | 0 |
| p4-s4-final0033 | s4-crash | 10 | 0 | 0 | 0 |
| p4-s5-final0033 | s5a-restore-old-datadir | 9 | 0 | 1 | 0 |
| p4-s5-final0033 | s5b-anchor-lost | 8 | 0 | 0 | 0 |
| p4-s6-final0033 | s6-reorg | 10 | 0 | 1 | 0 |
| p4-s7-final0033 | s7a-daemon-unresponsive-at-submit | 4 | 0 | 3 | 0 |
| p4-s7-final0033 | s7b-payout-unmined | 4 | 0 | 0 | 0 |
| p4-s7-final0033 | s7c-submit-timeout-x2 | 3 | 0 | 1 | 0 |
| p4-s7-final0033 | s7c-submit-temporary-x2 | 3 | 0 | 1 | 0 |
| p4-s8-final0033 | s8b-fee-cap-refusal | 2 | 0 | 1 | 0 |
| p4-setup-final0033c | setup | 5 | 0 | 0 | 0 |
| p4-setup-final0033c | binaries | 1 | 0 | 0 | 0 |
| p4-s8-final0033b | infra | 0 | 0 | 5 | 0 |
| p4-s9-final0033 | s9-mainnet-refused | 3 | 0 | 0 | 0 |
| p4-s10-final0033 | s10b-offer-refused-above-cap | 3 | 0 | 0 | 0 |
| p4-s11-final0033 | s11-walletrpc-access | 155 | 0 | 2 | 0 |
| p4-s12-final0033 | s12-witness-full-rollback | 11 | 0 | 0 | 0 |
| p4-setup-final0033e | setup | 5 | 0 | 0 | 0 |
| p4-setup-final0033e | binaries | 1 | 0 | 0 | 0 |
| p4-s10-final0033b | s10b-offer-refused-above-cap | 3 | 0 | 0 | 0 |
| p4-s10-final0033b | s10a-threshold-above-10 | 3 | 0 | 0 | 0 |
| p4-s11-final0033b | s11-walletrpc-access | 227 | 0 | 2 | 0 |
| p4-s13-final0033 | s13-witness-per-node-auth | 8 | 0 | 0 | 0 |
| p4-s15-quote-final0033 | s15-fee-review | 6 | 1 | 0 | 0 |
| p4-s15-load-final0033 | s15-fee-review | 20 | 0 | 6 | 0 |
| p4-s15-load-final0033 | s15-fee-review load cooperative | 1 | 0 | 0 | 0 |
| p4-s15-load-final0033 | s15-fee-review load arbitrated | 1 | 0 | 0 | 0 |
| p4-s15-load-final0033 | s15-fee-review load restart | 1 | 0 | 0 | 0 |
| p4-s15-oneside-seller-final0033 | s15-fee-review | 4 | 3 | 0 | 0 |
| p4-s15-oneside-buyer-final0033 | s15-fee-review | 4 | 3 | 0 | 0 |
| p4-s15-small-final0033 | s15-fee-review | 10 | 1 | 11 | 0 |
| p4-s15-small-final0033 | s15-fee-review small 0.26 | 1 | 0 | 0 | 0 |
| p4-s15-small-final0033 | s15-fee-review small 0.51 | 1 | 0 | 0 | 0 |
| p4-s15-small-final0033 | s15-fee-review small 1.01 | 1 | 0 | 0 | 0 |
| p4-s15-small-final0033 | s15-fee-review small 2.01 | 1 | 0 | 0 | 0 |
| p4-s15-small-final0033 | s15-fee-review small 5.01 | 1 | 0 | 0 | 0 |
| p4-s15-arbrestart-final0033 | s15-fee-review | 4 | 0 | 0 | 0 |
| p4-s15-droprecord-maker-final0033 | s15-fee-review | 2 | 0 | 0 | 0 |
| p4-s15-droprecord-taker-final0033 | s15-fee-review | 2 | 0 | 0 | 0 |
| p4-s15-approval-final0033 | s15-fee-review | 13 | 0 | 0 | 0 |
| p4-leftover-approval-c-final0033 | leftover | 2 | 0 | 0 | 0 |
| p4-s16-recovery-seller-spend-final0033 | s16-review-9507ffa | 10 | 1 | 0 | 0 |
| p4-s16-recovery-seller-feelimit-final0033 | s16-review-9507ffa | 3 | 0 | 0 | 0 |
| 20261120T041640Z | harness | 1 | 0 | 0 | 0 |
| 20261120T041729Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-recovery-seller-reorg-final0033 | s16-review-9507ffa | 11 | 0 | 0 | 0 |
| 20261120T043229Z | harness | 1 | 0 | 0 | 0 |
| 20261120T043318Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-recovery-buyer-reorgconf-final0033 | s16-review-9507ffa | 8 | 0 | 0 | 0 |
| 20261120T050009Z | harness | 1 | 0 | 0 | 0 |
| 20261120T050058Z | harness | 1 | 0 | 0 | 0 |
| 20261120T050222Z | harness | 1 | 0 | 0 | 0 |
| 20261120T050309Z | harness | 1 | 0 | 0 | 0 |
| p4-setup-final0033g | setup | 5 | 0 | 0 | 0 |
| p4-setup-final0033g | binaries | 1 | 0 | 0 | 0 |
| 20261120T050427Z | harness | 1 | 0 | 0 | 0 |
| 20261120T050514Z | harness | 1 | 0 | 0 | 0 |
| 20261120T051450Z | harness | 1 | 0 | 0 | 0 |
| 20261120T051549Z | harness | 1 | 0 | 0 | 0 |
| p4-setup-final0033h | setup | 5 | 0 | 0 | 0 |
| p4-setup-final0033h | binaries | 1 | 0 | 0 | 0 |
| 20261120T051739Z | harness | 1 | 0 | 0 | 0 |
| 20261120T051825Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-mixedload-final0033c | s16-review-9507ffa | 7 | 0 | 1 | 0 |
| p4-s16-mixedload-final0033c | s16-review-9507ffa mixed-rate load | 1 | 0 | 0 | 0 |
| 20261120T053637Z | harness | 1 | 0 | 0 | 0 |
| 20261120T053725Z | harness | 1 | 0 | 0 | 0 |
| p4-s17-halt-final0033 | s17-review-8972622 | 6 | 0 | 0 | 0 |
| 20261120T054626Z | harness | 1 | 0 | 0 | 0 |
| 20261120T054714Z | harness | 1 | 0 | 0 | 0 |
| p4-s17-depth-slow-final0033 | s17-review-8972622 | 9 | 0 | 0 | 0 |
| 20261120T061835Z | harness | 1 | 0 | 0 | 0 |
| 20261120T061922Z | harness | 1 | 0 | 0 | 0 |
| p4-s17-depth-fail-final0033 | s17-review-8972622 | 10 | 0 | 0 | 0 |
| 20261120T065118Z | harness | 1 | 0 | 0 | 0 |
| 20261120T065209Z | harness | 1 | 0 | 0 | 0 |
| p4_s18_tamper_final0033 | s18-multisig-tamper | 11 | 0 | 0 | 0 |
| 20261120T065418Z | harness | 1 | 0 | 0 | 0 |
| 20261120T065504Z | harness | 1 | 0 | 0 | 0 |
| p4-s19-lost-final0033 | s19-review-f6b3f44 | 6 | 0 | 0 | 0 |
| 20261120T070300Z | harness | 1 | 0 | 0 | 0 |
| 20261120T070348Z | harness | 1 | 0 | 0 | 0 |
| p4-s19-restart-final0033 | s19-review-f6b3f44 | 7 | 1 | 0 | 0 |
| 20261120T071336Z | harness | 1 | 0 | 0 | 0 |
| 20261120T071424Z | harness | 1 | 0 | 0 | 0 |
| p4-s19-delayed-final0033 | s19-review-f6b3f44 | 8 | 0 | 0 | 0 |
| 20261120T072427Z | harness | 1 | 0 | 0 | 0 |
| 20261120T072515Z | harness | 1 | 0 | 0 | 0 |
| p4-s19-durable-final0033 | s19-review-f6b3f44 | 8 | 0 | 0 | 0 |
| 20261120T073605Z | harness | 1 | 0 | 0 | 0 |
| 20261120T073648Z | harness | 1 | 0 | 0 | 0 |
| p4-s15-quote-final0033b | s15-fee-review | 10 | 0 | 1 | 0 |
| p4-s15-quote-final0033b | s15-fee-review no load | 1 | 0 | 0 | 0 |
| 20261120T074148Z | harness | 1 | 0 | 0 | 0 |
| 20261120T074235Z | harness | 1 | 0 | 0 | 0 |
| p4-s15-oneside-seller-final0033b | s15-fee-review | 6 | 0 | 0 | 0 |
| 20261120T074942Z | harness | 1 | 0 | 0 | 0 |
| 20261120T075037Z | harness | 1 | 0 | 0 | 0 |
| p4-s15-oneside-buyer-final0033b | s15-fee-review | 6 | 0 | 0 | 0 |
| 20261120T075710Z | harness | 1 | 0 | 0 | 0 |
| 20261120T075758Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-recovery-seller-spend-final0033b | s16-review-9507ffa | 10 | 1 | 0 | 0 |
| 20261120T080943Z | harness | 1 | 0 | 0 | 0 |
| 20261120T081042Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-recovery-seller-feelimit-final0033b | s16-review-9507ffa | 7 | 0 | 0 | 0 |
| 20261120T082031Z | harness | 1 | 0 | 0 | 0 |
| 20261120T082120Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-payoutguard-final0033b | s16-review-9507ffa | 4 | 0 | 0 | 0 |
| p4-s16-payoutguard-final0033b | s16-review-9507ffa payout guard | 1 | 0 | 0 | 0 |
| 20261120T083059Z | harness | 1 | 0 | 0 | 0 |
| 20261120T083149Z | harness | 1 | 0 | 0 | 0 |
| p4-s8-final0033c | s8b-fee-cap-refusal | 2 | 0 | 1 | 0 |
| 20261120T090503Z | harness | 1 | 0 | 0 | 0 |
| 20261120T090551Z | harness | 1 | 0 | 0 | 0 |
| p4-s14-final0033 | s14-deep-reorg-auto-rescan | 7 | 0 | 2 | 0 |
| 20261120T095147Z | harness | 1 | 0 | 0 | 0 |
| 20261120T095235Z | harness | 1 | 0 | 0 | 0 |
| p4-setup-final0033i | setup | 5 | 0 | 0 | 0 |
| p4-setup-final0033i | binaries | 1 | 0 | 0 | 0 |
| 20261120T095353Z | harness | 1 | 0 | 0 | 0 |
| 20261120T095444Z | harness | 1 | 0 | 0 | 0 |
| 20261120T101210Z | harness | 1 | 0 | 0 | 0 |
| 20261120T101302Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-recovery-seller-spend-final0033c | s16-review-9507ffa | 1 | 0 | 0 | 0 |
| 20261120T103041Z | harness | 1 | 0 | 0 | 0 |
| 20261120T103130Z | harness | 1 | 0 | 0 | 0 |
| p4-s15-approval-final0033b | s15-fee-review | 16 | 0 | 0 | 0 |
| p4-s15-approval-final0033b | s15-fee-review approval c | 1 | 0 | 0 | 0 |
| 20261120T104729Z | harness | 1 | 0 | 0 | 0 |
| 20261120T104820Z | harness | 1 | 0 | 0 | 0 |
| p4-s15-payoutevict-final0033b | s15-fee-review | 3 | 0 | 0 | 0 |
| p4-s15-payoutevict-final0033b | s15-fee-review payout evicted | 1 | 0 | 0 | 0 |
| 20261120T105123Z | harness | 1 | 0 | 0 | 0 |
| 20261120T105210Z | harness | 1 | 0 | 0 | 0 |
| p4-s8-final0033d | s8b-fee-cap-refusal | 2 | 0 | 1 | 0 |
| 20261120T122535Z | harness | 1 | 0 | 0 | 0 |
| 20261120T122628Z | harness | 1 | 0 | 0 | 0 |
| p4-setup-repro0033 | setup | 5 | 0 | 0 | 0 |
| p4-setup-repro0033 | binaries | 1 | 0 | 0 | 0 |
| 20261120T122812Z | harness | 1 | 0 | 0 | 0 |
| 20261120T122903Z | harness | 1 | 0 | 0 | 0 |
| p4-s20-unreachable-repro0033 | s20-witness-unreachable-restart | 3 | 1 | 0 | 0 |
| 20261120T123712Z | harness | 1 | 0 | 0 | 0 |
| p4-setup-fix0034 | setup | 5 | 0 | 0 | 0 |
| p4-setup-fix0034 | binaries | 1 | 0 | 0 | 0 |
| p4-s20-unreachable-fix0034 | s20-witness-unreachable-restart | 1 | 0 | 0 | 0 |
| 20261120T125849Z | harness | 1 | 0 | 0 | 0 |
| p4-setup-fix0034b | setup | 5 | 0 | 0 | 0 |
| p4-setup-fix0034b | binaries | 1 | 0 | 0 | 0 |
| 20261120T130828Z | harness | 1 | 0 | 0 | 0 |
| 20261120T130908Z | harness | 1 | 0 | 0 | 0 |
| p4-setup-fix0034c | setup | 5 | 0 | 0 | 0 |
| p4-setup-fix0034c | binaries | 1 | 0 | 0 | 0 |
| p4-s20-unreachable-fix0034c | infra | 0 | 0 | 5 | 0 |
| 20261120T131305Z | harness | 1 | 0 | 0 | 0 |
| 20261120T132342Z | harness | 1 | 0 | 0 | 0 |
| p4-s20-halt-before-put-fix0034c | s20-crash-witness-before-put | 5 | 0 | 0 | 0 |
| 20261120T132936Z | harness | 1 | 0 | 0 | 0 |
| 20261120T133017Z | harness | 1 | 0 | 0 | 0 |
| p4-s20-halt-accepted-fix0034c | s20-crash-witness-accepted | 5 | 0 | 0 | 0 |
| 20261120T133622Z | harness | 1 | 0 | 0 | 0 |
| 20261120T133655Z | harness | 1 | 0 | 0 | 0 |
| p4-s20-halt-ack-saved-fix0034c | s20-crash-ack-saved | 5 | 0 | 0 | 0 |
| 20261120T134303Z | harness | 1 | 0 | 0 | 0 |
| 20261120T134340Z | harness | 1 | 0 | 0 | 0 |
| p4-s20-refused-fix0034c | s20-overcap-refused-then-crash | 6 | 0 | 0 | 0 |
| 20261120T135048Z | harness | 1 | 0 | 0 | 0 |
| 20261120T135124Z | harness | 1 | 0 | 0 | 0 |
| p4-s20-nowitness-fix0034c | s20-restart-without-witness-setting | 5 | 0 | 0 | 0 |
| 20261120T135823Z | harness | 1 | 0 | 0 | 0 |
| 20261120T135900Z | harness | 1 | 0 | 0 | 0 |
| p4-s20-backup-fix0034c | s20-backup-after-crash-stays-blocked | 7 | 0 | 0 | 0 |
| 20261120T140759Z | harness | 1 | 0 | 0 | 0 |
| 20261120T140832Z | harness | 1 | 0 | 0 | 0 |
| p4-s8-fix0034c | s8b-fee-cap-refusal | 4 | 0 | 0 | 0 |
| 20261120T141732Z | harness | 1 | 0 | 0 | 0 |
| 20261120T141808Z | harness | 1 | 0 | 0 | 0 |
| p4-s12-witness-fix0034c | s12-witness-full-rollback | 10 | 0 | 0 | 0 |
| 20261120T142830Z | harness | 1 | 0 | 0 | 0 |
| 20261120T142903Z | harness | 1 | 0 | 0 | 0 |
| p4-s19-restart-fix0034c | s19-review-f6b3f44 | 8 | 0 | 0 | 0 |
| 20261120T145413Z | harness | 1 | 0 | 0 | 0 |
| 20261120T145444Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-recovery-seller-spend-fix0034c | s16-review-9507ffa | 11 | 0 | 0 | 0 |
| 20261120T152100Z | harness | 1 | 0 | 0 | 0 |
| 20261120T152132Z | harness | 1 | 0 | 0 | 0 |
| p4-consolidate-fix0034c | harness | 0 | 1 | 0 | 0 |
| 20261120T152321Z | harness | 1 | 0 | 0 | 0 |
| 20261120T152403Z | harness | 1 | 0 | 0 | 0 |
| 20261120T152759Z | harness | 1 | 0 | 0 | 0 |
| 20261120T152833Z | harness | 1 | 0 | 0 | 0 |
| p4-s19-restart-fix0034cb | s19-review-f6b3f44 | 8 | 0 | 0 | 0 |
| 20261120T153931Z | harness | 1 | 0 | 0 | 0 |
| 20261120T154027Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-recovery-seller-spend-fix0034cb | s16-review-9507ffa | 11 | 0 | 0 | 0 |
| 20261120T155341Z | harness | 1 | 0 | 0 | 0 |
| 20261120T155430Z | harness | 1 | 0 | 0 | 0 |
| p4-s20-unreachable-fix0034cc | s20-witness-unreachable-restart | 6 | 0 | 0 | 0 |
| 20261120T160019Z | harness | 1 | 0 | 0 | 0 |
| 20261120T160054Z | harness | 1 | 0 | 0 | 0 |
| p4-consolidate-fix0034cb | harness | 1 | 0 | 0 | 0 |
| 20261120T160320Z | harness | 1 | 0 | 0 | 0 |
| 20261120T160414Z | harness | 1 | 0 | 0 | 0 |
| 20261120T162347Z | harness | 1 | 0 | 0 | 0 |
| 20261120T162422Z | harness | 1 | 0 | 0 | 0 |
| p4-s8ac-fix0034cb | s8a-sustained-fee-pressure | 0 | 0 | 1 | 0 |
| p4-fund-bob-fix0034c | harness | 1 | 0 | 0 | 0 |
| 20261120T163846Z | harness | 1 | 0 | 0 | 0 |
| 20261120T163940Z | harness | 1 | 0 | 0 | 0 |
| p4-consolidate-fix0034cc | harness | 0 | 1 | 0 | 0 |
| p4-s10c-fix0034cc | s10c-threshold-above-finalization-30 | 3 | 0 | 0 | 0 |
| 20261120T164454Z | harness | 1 | 0 | 0 | 0 |
| 20261120T164527Z | harness | 1 | 0 | 0 | 0 |
| p4-s8ac-fix0034cc | s8a-sustained-fee-pressure | 0 | 0 | 1 | 0 |
| 20261120T165614Z | harness | 1 | 0 | 0 | 0 |
| 20261120T165643Z | harness | 1 | 0 | 0 | 0 |
| p4-s8c-fix0034c | s8c-fee-rise-mid-trade | 5 | 0 | 1 | 0 |
| p4-o1-recover-s8b-0035 | o1-recover-s8b-fnYvAOkm | 2 | 0 | 0 | 0 |
| p4-o1-recover-s8b-0035b | o1-recover-s8b-fnYvAOkm | 7 | 0 | 0 | 0 |
| p4-s13-t0035 | s13-witness-auth-0035 | 11 | 3 | 0 | 0 |
| p4_s18_tamper_t0035 | s18-multisig-tamper | 11 | 1 | 0 | 0 |
| p4-s13-t0035b | s13-witness-auth-0035 | 14 | 0 | 0 | 0 |
| p4-s21-invalid-t0035 | s21-closure-0035 | 4 | 0 | 0 | 0 |
| p4-s21-mismatch-t0035 | s21-closure-0035 | 7 | 0 | 0 | 0 |
| p4-setup-final0036 | setup | 5 | 0 | 0 | 0 |
| p4-setup-final0036 | binaries | 1 | 0 | 0 | 0 |
| p4-s1-final0036 | s1-success | 9 | 0 | 3 | 0 |
| p4-s2-buyer-final0036 | s2-dispute-buyer | 8 | 0 | 0 | 0 |
| p4-s2-seller-final0036 | s2-dispute-seller | 8 | 0 | 0 | 0 |
| p4-s3-final0036 | s3-cancel | 5 | 0 | 0 | 0 |
| p4-s4-final0036 | s4-crash | 10 | 0 | 0 | 0 |
| p4-s5-final0036 | s5a-restore-old-datadir | 9 | 0 | 1 | 0 |
| p4-s5-final0036 | s5b-anchor-lost | 8 | 0 | 0 | 0 |
| p4-s6-final0036 | s6-reorg | 10 | 0 | 1 | 0 |
| p4-s7-final0036 | s7a-daemon-unresponsive-at-submit | 4 | 0 | 3 | 0 |
| p4-s7-final0036 | s7b-payout-unmined | 4 | 0 | 0 | 0 |
| p4-s7-final0036 | s7c-submit-timeout-x2 | 3 | 0 | 1 | 0 |
| p4-s7-final0036 | s7c-submit-temporary-x2 | 3 | 0 | 1 | 0 |
| p4-s8-final0036 | s8b-fee-cap-refusal | 4 | 0 | 0 | 0 |
| p4-s8-final0036 | s8a-sustained-fee-pressure | 0 | 0 | 1 | 0 |
| p4-s9-final0036 | s9-mainnet-refused | 3 | 0 | 0 | 0 |
| p4-s10ab-final0036 | s10b-offer-refused-above-cap | 6 | 0 | 0 | 0 |
| p4-s11-final0036 | s11-walletrpc-access | 572 | 0 | 2 | 0 |
| p4-s10ab-final0036 | s10a-threshold-above-10 | 3 | 0 | 0 | 0 |
| p4-s12-final0036 | s12-witness-full-rollback | 10 | 0 | 0 | 0 |
| p4-s13-final0036 | s13-witness-auth-0035 | 14 | 0 | 0 | 0 |
| p4-s15-quote-final0036 | s15-fee-review | 10 | 0 | 1 | 0 |
| p4-s15-quote-final0036 | s15-fee-review no load | 1 | 0 | 0 | 0 |
| p4-s15-load-final0036 | s15-fee-review | 20 | 0 | 6 | 0 |
| p4-s15-load-final0036 | s15-fee-review load cooperative | 1 | 0 | 0 | 0 |
| p4-s15-load-final0036 | s15-fee-review load arbitrated | 1 | 0 | 0 | 0 |
| p4-s15-load-final0036 | s15-fee-review load restart | 1 | 0 | 0 | 0 |
| p4-s15-oneside-seller-final0036 | s15-fee-review | 6 | 0 | 0 | 0 |
| p4-s15-oneside-buyer-final0036 | s15-fee-review | 6 | 0 | 0 | 0 |
| p4-s15-small-final0036 | s15-fee-review | 10 | 1 | 11 | 0 |
| p4-s15-small-final0036 | s15-fee-review small 0.26 | 1 | 0 | 0 | 0 |
| p4-s15-small-final0036 | s15-fee-review small 0.51 | 1 | 0 | 0 | 0 |
| p4-s15-small-final0036 | s15-fee-review small 1.01 | 1 | 0 | 0 | 0 |
| p4-s15-small-final0036 | s15-fee-review small 2.01 | 1 | 0 | 0 | 0 |
| p4-s15-small-final0036 | s15-fee-review small 5.01 | 1 | 0 | 0 | 0 |
| p4-s15-arbrestart-final0036 | s15-fee-review | 4 | 0 | 0 | 0 |
| p4-s15-droprecord-maker-final0036 | s15-fee-review | 2 | 0 | 0 | 0 |
| p4-s15-droprecord-taker-final0036 | s15-fee-review | 2 | 0 | 0 | 0 |
| p4-s15-approval-final0036 | s15-fee-review | 16 | 0 | 0 | 0 |
| p4-s15-approval-final0036 | infra | 0 | 0 | 7 | 0 |
| p4-s15-approval-final0036 | s15-fee-review approval c | 1 | 0 | 0 | 0 |
| p4-s15-payoutevict-final0036 | infra | 0 | 0 | 5 | 0 |
| p4-s16-recovery-seller-spend-final0036 | s16-review-9507ffa | 11 | 0 | 0 | 0 |
| 20261121T023256Z | harness | 1 | 0 | 0 | 0 |
| 20261121T023339Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-recovery-seller-feelimit-final0036 | s16-review-9507ffa | 7 | 0 | 0 | 0 |
| p4-s16-recovery-seller-reorg-final0036 | s16-review-9507ffa | 11 | 0 | 0 | 0 |
| 20261121T025903Z | harness | 1 | 0 | 0 | 0 |
| 20261121T025946Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-recovery-buyer-reorgconf-final0036 | s16-review-9507ffa | 8 | 0 | 0 | 0 |
| p4-s16-mixedload-final0036 | s16-review-9507ffa | 1 | 0 | 2 | 0 |
| 20261121T033745Z | harness | 1 | 0 | 0 | 0 |
| 20261121T033817Z | harness | 1 | 0 | 0 | 0 |
| p4-s17-halt-final0036 | infra | 0 | 0 | 1 | 0 |
| p4-s17-halt-final0036 | s17-review-8972622 | 6 | 0 | 0 | 0 |
| p4-s17-depth-slow-final0036 | s17-review-8972622 | 9 | 0 | 0 | 0 |
| p4-s17-depth-fail-final0036 | s17-review-8972622 | 10 | 0 | 0 | 0 |
| p4_s18_tamper_final0036 | s18-multisig-tamper | 12 | 0 | 0 | 0 |
| p4-s19-lost-final0036 | s19-review-f6b3f44 | 6 | 0 | 0 | 0 |
| p4-s19-restart-final0036 | s19-review-f6b3f44 | 8 | 0 | 0 | 0 |
| p4-s19-delayed-final0036 | s19-review-f6b3f44 | 8 | 0 | 0 | 0 |
| p4-s19-durable-final0036 | s19-review-f6b3f44 | 8 | 0 | 0 | 0 |
| p4-s20-unreachable-final0036 | s20-witness-unreachable-restart | 6 | 0 | 0 | 0 |
| p4-s20-halt-before-put-final0036 | s20-crash-witness-before-put | 5 | 0 | 0 | 0 |
| p4-s20-halt-accepted-final0036 | s20-crash-witness-accepted | 5 | 0 | 0 | 0 |
| p4-s20-halt-ack-saved-final0036 | s20-crash-ack-saved | 5 | 0 | 0 | 0 |
| p4-s20-refused-final0036 | s20-overcap-refused-then-crash | 6 | 0 | 0 | 0 |
| p4-s20-nowitness-final0036 | s20-restart-without-witness-setting | 5 | 0 | 0 | 0 |
| p4-s20-makerpolicy-final0036 | s20-maker-without-witness-setting | 2 | 1 | 0 | 0 |
| p4-s20-backup-final0036 | s20-backup-after-crash-stays-blocked | 7 | 0 | 0 | 0 |
| p4-s21-invalid-final0036 | s21-closure-0035 | 4 | 0 | 0 | 0 |
| p4-s21-mismatch-final0036 | s21-closure-0035 | 7 | 0 | 0 | 0 |
| p4-s21-uneconomic-final0036 | s21-closure-0035 | 7 | 0 | 0 | 0 |
| p4-s21-backoff-final0036 | s21-closure-0035 | 7 | 0 | 0 | 0 |
| p4-s21-maxspends-final0036 | s21-closure-0035 | 3 | 0 | 0 | 0 |
| p4-s15-small-final0036b | s15-fee-review | 0 | 0 | 0 | 1 |
| 20261121T091943Z | harness | 1 | 0 | 0 | 0 |
| 20261121T092019Z | harness | 1 | 0 | 0 | 0 |
| 20261121T092252Z | harness | 1 | 0 | 0 | 0 |
| 20261121T092329Z | harness | 1 | 0 | 0 | 0 |
| p4-s15-small-final0036c | s15-fee-review | 8 | 1 | 9 | 1 |
| p4-s15-small-final0036c | infra | 0 | 0 | 5 | 0 |
| p4-s15-small-final0036c | s15-fee-review small 0.51 | 1 | 0 | 0 | 0 |
| p4-s15-small-final0036c | s15-fee-review small 1.01 | 1 | 0 | 0 | 0 |
| p4-s15-small-final0036c | s15-fee-review small 2.01 | 1 | 0 | 0 | 0 |
| p4-s15-small-final0036c | s15-fee-review small 5.01 | 1 | 0 | 0 | 0 |
| 20261121T093611Z | harness | 1 | 0 | 0 | 0 |
| 20261121T093640Z | harness | 1 | 0 | 0 | 0 |
| p4-s15-payoutevict-final0036b | infra | 0 | 0 | 5 | 0 |
| 20261121T093957Z | harness | 1 | 0 | 0 | 0 |
| 20261121T094030Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-payoutguard-final0036b | s16-review-9507ffa | 4 | 0 | 0 | 0 |
| p4-s16-payoutguard-final0036b | s16-review-9507ffa payout guard | 1 | 0 | 0 | 0 |
| 20261121T095042Z | harness | 1 | 0 | 0 | 0 |
| 20261121T095123Z | harness | 1 | 0 | 0 | 0 |
| p4-s16-mixedload-final0036b | s16-review-9507ffa | 7 | 0 | 1 | 0 |
| p4-s16-mixedload-final0036b | s16-review-9507ffa mixed-rate load | 1 | 0 | 0 | 0 |
| 20261121T101141Z | harness | 1 | 0 | 0 | 0 |
| 20261121T101214Z | harness | 1 | 0 | 0 | 0 |
| p4-s21-invalid-final0036b | s21-closure-0035 | 8 | 0 | 0 | 0 |
| 20261121T103240Z | harness | 1 | 0 | 0 | 0 |
| 20261121T103329Z | harness | 1 | 0 | 0 | 0 |
| p4-s21-maxspends-final0036b | s21-closure-0035 | 7 | 1 | 0 | 0 |
| 20261121T110636Z | harness | 1 | 0 | 0 | 0 |
| 20261121T110712Z | harness | 1 | 0 | 0 | 0 |
| p4-s8ac-final0036 | s8a-sustained-fee-pressure | 0 | 0 | 1 | 1 |
| p4-s8ac-final0036 | s8c-fee-rise-mid-trade | 5 | 0 | 1 | 0 |
| 20261121T112311Z | harness | 1 | 0 | 0 | 0 |
| 20261121T112345Z | harness | 1 | 0 | 0 | 0 |
| p4-consolidate-final0036 | harness | 1 | 0 | 0 | 0 |
| 20261121T112611Z | harness | 1 | 0 | 0 | 0 |
| 20261121T112647Z | harness | 1 | 0 | 0 | 0 |
| 20261121T112726Z | harness | 1 | 0 | 0 | 0 |
| 20261121T112806Z | harness | 1 | 0 | 0 | 0 |
| p4-s14-final0036 | s14-deep-reorg-auto-rescan | 7 | 0 | 2 | 0 |
| 20261121T121423Z | harness | 1 | 0 | 0 | 0 |
| 20261121T121754Z | harness | 1 | 0 | 0 | 0 |
| p4-s21-maxspends-final0036c | s21-closure-0035 | 8 | 0 | 0 | 0 |
| 20261121T130141Z | harness | 1 | 0 | 0 | 0 |
| 20261121T130234Z | harness | 1 | 0 | 0 | 0 |
| 20261121T134416Z | harness | 1 | 0 | 0 | 0 |
| 20261121T134455Z | harness | 1 | 0 | 0 | 0 |
| 20261121T134535Z | harness | 1 | 0 | 0 | 0 |
| 20261121T134624Z | harness | 1 | 0 | 0 | 0 |
| p4-leftovers-final0036 | leftover-settle | 6 | 0 | 3 | 0 |
| 20261121T142529Z | harness | 1 | 0 | 0 | 0 |
| 20261121T142604Z | harness | 1 | 0 | 0 | 0 |
| p4-s10c-final0036d | s10c-threshold-above-finalization-30 | 3 | 0 | 0 | 0 |
| 20261121T143051Z | harness | 1 | 0 | 0 | 0 |
| 20261121T143126Z | harness | 1 | 0 | 0 | 0 |
| p4-s15-payoutevict-final0036e | s15-fee-review | 3 | 0 | 0 | 0 |
| p4-s15-payoutevict-final0036e | s15-fee-review payout evicted | 1 | 0 | 0 | 0 |

FAIL, OBSERVED and EXPECTED_REFUSAL rows (line number in the file, actual value truncated):

| Line | Run | Result | Check | Actual |
| --- | --- | --- | --- | --- |
| 11 | p4-s1-run2 | OBSERVED | offer post retried: Haveno briefly lost its monerod connection | "Error processing offer, offerId=HXQGUO-b36a0338-b121-4599-9094-1b5377620202-1130, attempt=1: No connection to Monero node (task MakerReserveOfferFunds)" |
| 12 | p4-s1-run2 | OBSERVED | offer post retried: Haveno briefly lost its monerod connection | "Error processing offer, offerId=13ZGICIC-d0b026b0-ea16-4cc2-97be-ad761f86198e-1130, attempt=1: No connection to Monero node (task MakerReserveOfferFunds)" |
| 13 | p4-s1-run2 | OBSERVED | offer post retried: Haveno briefly lost its monerod connection | "Error processing offer, offerId=jzfmlhvm-79ff2fb6-1170-4a95-9e6f-3d2ab3177c2f-1130, attempt=1: No connection to Monero node (task MakerReserveOfferFunds)" |
| 21 | p4-s1-run3 | OBSERVED | alice guard record | {"payouts": [{"allocation": "buyer=MaeDLXxS4z1E7RJUnx7CyRBVHLbLBVqjURgRxqfXrxpELtgN79ipwGrGSpxzsh9mNDTneG3bkwaXeWqLN3dThqgxUMNqfH1:11497482400000;seller=Md5yebpHxwpFsZ49wL1ttifYafKeVn8AwUJqQuwsHdEfeigMH3LMVYCFaaMZ5TPeZ3fj13Q2txEiofVrvMSguCYsE2X5WMb:1497478800000", "kind": "NORMAL", "role": "CREATED" |
| 22 | p4-s1-run3 | OBSERVED | bob guard record | {"payouts": [{"allocation": "buyer=MaeDLXxS4z1E7RJUnx7CyRBVHLbLBVqjURgRxqfXrxpELtgN79ipwGrGSpxzsh9mNDTneG3bkwaXeWqLN3dThqgxUMNqfH1:11497482400000;seller=Md5yebpHxwpFsZ49wL1ttifYafKeVn8AwUJqQuwsHdEfeigMH3LMVYCFaaMZ5TPeZ3fj13Q2txEiofVrvMSguCYsE2X5WMb:1497478800000", "kind": "NORMAL", "role": "SIGNED", |
| 23 | p4-s1-run3 | OBSERVED | arbitrator guard record | {"payouts": [], "recoveryRequired": false, "settlementSuspended": false, "requiredConfirmations": 10} |
| 29 | p4-s2_dispute-BUYER-run1 | FAIL | alice: at most one live/settled payout per escrow | [{"kind": "NORMAL", "role": "CREATED", "status": "LIVE"}, {"kind": "DISPUTE", "role": "SIGNED", "status": "LIVE"}] |
| 47 | 20261117T021931Z | OBSERVED | run1 aborted by a test-harness bug (pkill matched its own shell); bob restarted for run2 | "trade sxhdkqcr-5815ba22-08d6-4c4f-a429-9a45d604f1ff-1130 left mid-flight is checked by s4 resume" |
| 50 | 20261117T022056Z | OBSERVED | top-up funding for later scenarios (bob +300, alice +100) | null |
| 57 | p4-s5_backup-a-run2 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 61 | p4-s5_backup-a-run2 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 62 | p4-s5_backup-a-run2 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 63 | p4-s5_backup-a-run2 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 64 | p4-s5_backup-a-run2 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 65 | p4-s5_backup-b-run2 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 70 | p4-s5_backup-b-run2 | FAIL | guard requires recovery when current state cannot be established | {"seq": null, "nonceFresh": null, "nonceReason": null, "recoveryRequired": null, "recoveryReason": null, "events": []} |
| 85 | p4-s7_delayed-a-run3 | OBSERVED | offer post retried: Haveno briefly lost its monerod connection | "Error processing offer, offerId=61984535-d2210009-e469-45da-90f0-9136b867dd68-1130, attempt=1: No connection to Monero node (task MakerReserveOfferFunds)" |
| 86 | p4-s7_delayed-a-run3 | OBSERVED | offer post retried: Haveno briefly lost its monerod connection | "Error processing offer, offerId=0654091-1d88ed53-e0ba-49f9-a954-8c34808b8a27-1130, attempt=1: No connection to Monero node (task MakerReserveOfferFunds)" |
| 87 | p4-s7_delayed-a-run3 | OBSERVED | offer post retried: Haveno briefly lost its monerod connection | "Error processing offer, offerId=50997-0ff22b53-f356-4da4-96cb-ef69efee123f-1130, attempt=1: No connection to Monero node (task MakerReserveOfferFunds)" |
| 89 | p4-s7_delayed-a-run3 | OBSERVED | guard state while the daemon was unresponsive | {"bob": {"lastSubmit": null, "lastSubmitDetail": null, "payouts": [], "events": ["2026-11-17T03:02:36.989484571Z initialised", "2026-11-17T03:02:52.071063836Z required deposit confirmations 10 = max(10, ceil(2 x 8444937200000 / 35032364133171))"]}} |
| 90 | p4-s7_delayed-a-run3 | OBSERVED | seller confirm call result | {"rpc": "An error occurred at task: SellerPreparePaymentReceivedMessage\nException message: Connection service is not connected to a Monero node"} |
| 94 | p4-s7_delayed-a-run3 | OBSERVED | seller guard after settlement | {"lastSubmit": null, "lastSubmitDetail": null, "payouts": [{"kind": "NORMAL", "role": "CREATED", "status": "LIVE", "txHash": null}, {"kind": "NORMAL", "role": "CREATED", "status": "LIVE", "txHash": null}], "events": ["2026-11-17T03:02:36.989484571Z initialised", "2026-11-17T03:02:52.071063836Z requi |
| 96 | p4-s7_delayed-b-run3 | FAIL | after 600s unmined: same payout, trade not failed | {"where": 3736, "summary": {"state": "BUYER_RECEIVED_PAYMENT_RECEIVED_MSG", "phase": "PAYMENT_RECEIVED", "payout_state": "PAYOUT_UNLOCKED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": true, "amount": 6.6, "buyer_payout": 7.5861246, "seller_payout": 0.9853146}, |
| 114 | p4-s1_success-run4 | OBSERVED | alice guard record | {"payouts": [{"allocation": "buyer=MhzDhbX2G7w2LMcyqQ17QPQXoC1zPq1mKX3G8VYe3N3CXxjX34jPaASN1QC6V3JZGiFJtDPeoRF7WBNAK6YvYHfDLNvJiH4:11496667600000;seller=Mfm5ua9caRsW2QamzW7rL8EBgRRZYodPth1REwFqoVYa5dVJAhHyeZdBoTXsuDxAuiLMHu21s9yG3Tfo9ePkz8Mg6XtaJgZ:1496665200000", "kind": "NORMAL", "role": "CREATED" |
| 115 | p4-s1_success-run4 | OBSERVED | bob guard record | {"payouts": [{"allocation": "buyer=MhzDhbX2G7w2LMcyqQ17QPQXoC1zPq1mKX3G8VYe3N3CXxjX34jPaASN1QC6V3JZGiFJtDPeoRF7WBNAK6YvYHfDLNvJiH4:11496667600000;seller=Mfm5ua9caRsW2QamzW7rL8EBgRRZYodPth1REwFqoVYa5dVJAhHyeZdBoTXsuDxAuiLMHu21s9yG3Tfo9ePkz8Mg6XtaJgZ:1496665200000", "kind": "NORMAL", "role": "SIGNED", |
| 116 | p4-s1_success-run4 | OBSERVED | arbitrator guard record | {"payouts": [], "recoveryRequired": false, "settlementSuspended": false, "requiredConfirmations": 10} |
| 123 | p4-s5_backup-a-run4 | FAIL | guard detects restored backup and treats wallet as stale | {"seq": 7, "nonceFresh": false, "nonceReason": "wallet opened", "recoveryRequired": false, "recoveryReason": null, "events": ["2026-11-17T03:47:14.490079807Z initialised", "2026-11-17T03:47:27.455512159Z required deposit confirmations 10 = max(10, ceil(2 x 8054138000000 / 34906103850346))"]} |
| 124 | p4-s5_backup-a-run4 | OBSERVED | seller confirmed payment received after restore | "timed out waiting for restored seller re-learns payment sent; last=False" |
| 125 | p4-s5_backup-a-run4 | OBSERVED | trade settles after restore | "timed out waiting for payout published; last=False" |
| 127 | p4-s5_backup-a-run4 | OBSERVED | seller guard after restore | {"seq": 9, "nonceFresh": false, "nonceReason": "wallet opened", "recoveryRequired": false, "recoveryReason": null, "events": ["2026-11-17T03:47:14.490079807Z initialised", "2026-11-17T03:47:27.455512159Z required deposit confirmations 10 = max(10, ceil(2 x 8054138000000 / 34906103850346))", "2026-11 |
| 139 | p4-s6_reorg-run4 | FAIL | both parties suspend settlement after the reorg | {"alice": {"settlementSuspended": false, "suspendReason": null}, "bob": {"settlementSuspended": false, "suspendReason": null}} |
| 140 | p4-s6_reorg-run4 | FAIL | deposits no longer treated as unlocked | {"state": "DEPOSIT_TXS_FINALIZED_IN_BLOCKCHAIN", "phase": "DEPOSITS_FINALIZED", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.41, "buyer_payout": 0.0, "seller_payout": 0.0} |
| 141 | p4-s6_reorg-run4 | FAIL | buyer cannot confirm payment while suspended | "accepted" |
| 151 | p4-s5_backup-b-run5 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 152 | p4-s5_backup-b-run5 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 158 | p4-s5_backup-b-run5 | FAIL | recovery applied after escrow proven unspent | {"seq": 9, "nonceFresh": false, "nonceReason": "wallet opened", "recoveryRequired": true, "recoveryReason": "guard anchor missing while the data directory holds guard state: current state cannot be established", "events": ["2026-11-17T05:10:06.876770656Z initialised", "2026-11-17T05:10:21.942404486Z |
| 159 | p4-s5_backup-a-run5 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 160 | p4-s5_backup-a-run5 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 161 | p4-s5_backup-a-run5 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 162 | p4-s5_backup-a-run5 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 163 | p4-s5_backup-a-run5 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 177 | p4-s1_success-run5 | OBSERVED | alice guard record | {"payouts": [{"allocation": "buyer=MeenMVR5eVU1GKoB6F4EN7YZmxrwp7ucbMkniReVhQfLH23gm18CkuT59kzhsXEKs3bZ1afac4jmqYsF3mNxxQUq7S1fEC6:11496660400000;seller=MjDHepf5CNtN5uT75xzMAVKtBiiHBFn9u5ucpXLK6wyCBkfdxsjJNpJP67Dagp97QaimpQ22E8mSK8AQzvnyUVBK7Ah8TTW:1497468000000", "kind": "NORMAL", "role": "CREATED" |
| 178 | p4-s1_success-run5 | OBSERVED | bob guard record | {"payouts": [{"allocation": "buyer=MeenMVR5eVU1GKoB6F4EN7YZmxrwp7ucbMkniReVhQfLH23gm18CkuT59kzhsXEKs3bZ1afac4jmqYsF3mNxxQUq7S1fEC6:11496660400000;seller=MjDHepf5CNtN5uT75xzMAVKtBiiHBFn9u5ucpXLK6wyCBkfdxsjJNpJP67Dagp97QaimpQ22E8mSK8AQzvnyUVBK7Ah8TTW:1497468000000", "kind": "NORMAL", "role": "CREATED" |
| 179 | p4-s1_success-run5 | OBSERVED | arbitrator guard record | {"payouts": [], "recoveryRequired": false, "settlementSuspended": false, "requiredConfirmations": 10} |
| 182 | p4-settle-stuck | OBSERVED | stuck trade 58902552-bd4 before the dispute | {"state": "SELLER_RECEIVED_PAYMENT_SENT_MSG", "phase": "PAYMENT_SENT", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.2, "buyer_payout": 7.1261252, "seller_payout": 0.9253152} |
| 187 | p4-settle-stuck | OBSERVED | stuck trade GGVOWCM-b865 before the dispute | {"state": "SELLER_SENT_PAYMENT_RECEIVED_MSG", "phase": "PAYMENT_RECEIVED", "payout_state": "PAYOUT_FINALIZED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": true, "amount": 6.3, "buyer_payout": 7.2403122, "seller_payout": 0.9403158} |
| 189 | p4-settle-stuck | OBSERVED | trade completed on its own after the Haveno redeploy (dispute refused: payout already confirmed) | {"state": "SELLER_SENT_PAYMENT_RECEIVED_MSG", "phase": "PAYMENT_RECEIVED", "payout_state": "PAYOUT_FINALIZED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": true, "amount": 6.3, "buyer_payout": 7.2403122, "seller_payout": 0.9403158} |
| 204 | p4-s5_backup-b-run6 | FAIL | payout after recovery | "TimeoutError after 1500 s (script aborted; row added afterwards from chain8a.log). Haveno logs show the stale-export loop fixed by patch 0009" |
| 205 | p4-s5_backup-b-run4 | FAIL | payout after recovery | "TimeoutError after 1500 s (script aborted; row added afterwards from chain5.log). Cause: payout-less PaymentReceivedMessage marked processed at the buyer (fixed by patch 0007)" |
| 206 | p4-s5b-run5-leftover | FAIL | leftover trade ptt2KR completes after recovery at confirm | "TimeoutError after 1500 s (script aborted; row added afterwards from chain8a.log). Recovery was applied at confirm (patch 0008 works), then the stale-export loop (fixed by patch 0009)" |
| 217 | p4-settle-stuck | OBSERVED | stuck trade 22750-7b5adb before the dispute | {"state": "SELLER_RECEIVED_PAYMENT_SENT_MSG", "phase": "PAYMENT_SENT", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.22, "buyer_payout": 7.1491174, "seller_payout": 0.9291186} |
| 235 | p4-s5_backup-a-run7 | OBSERVED | seller confirmed payment received after restore | "timed out waiting for restored seller re-learns payment sent; last=False" |
| 236 | p4-s5_backup-a-run7 | OBSERVED | trade settles after restore | "timed out waiting for payout published; last=False" |
| 238 | p4-s5_backup-a-run7 | OBSERVED | seller guard after restore | {"seq": 9, "nonceFresh": false, "nonceReason": "wallet opened", "recoveryRequired": false, "recoveryReason": null, "events": ["2026-11-17T06:45:44.211152968Z initialised", "2026-11-17T06:45:59.920756252Z required deposit confirmations 10 = max(10, ceil(2 x 8093129600000 / 34464314383773))", "2026-11 |
| 246 | p4-s1_success-run7 | OBSERVED | alice guard record | {"payouts": [{"allocation": "buyer=MeSzaRmEzob2bGQVyLqaUeUCQx5JqkGcgSYrbLoMEY6x9uQq1y9mesyXdXUxpNZgk2E8H2Bj9N3mySmvJJzPG8k67iG74r1:11497468000000;seller=Mb3QEVTKvih9GWhy59jaucacM55p43CxNgfAMz81hrV9BTSJBiLdXH9haiSdk4F7tQ3FtR6zpmU7rfSXZ2ncqsbW7dyWQaK:1497469200000", "kind": "NORMAL", "role": "CREATED" |
| 247 | p4-s1_success-run7 | OBSERVED | bob guard record | {"payouts": [{"allocation": "buyer=MeSzaRmEzob2bGQVyLqaUeUCQx5JqkGcgSYrbLoMEY6x9uQq1y9mesyXdXUxpNZgk2E8H2Bj9N3mySmvJJzPG8k67iG74r1:11497468000000;seller=Mb3QEVTKvih9GWhy59jaucacM55p43CxNgfAMz81hrV9BTSJBiLdXH9haiSdk4F7tQ3FtR6zpmU7rfSXZ2ncqsbW7dyWQaK:1497469200000", "kind": "NORMAL", "role": "SIGNED", |
| 248 | p4-s1_success-run7 | OBSERVED | arbitrator guard record | {"payouts": [], "recoveryRequired": false, "settlementSuspended": false, "requiredConfirmations": 10} |
| 255 | p4-s7_delayed-c-run7 | OBSERVED | seller confirm call result | "ok" |
| 259 | p4-s7_delayed-ct-run7 | OBSERVED | seller confirm call result | "ok" |
| 263 | p4-settle-stuck | OBSERVED | stuck trade 10319-83f216 before the dispute | {"state": "SELLER_RECEIVED_PAYMENT_SENT_MSG", "phase": "PAYMENT_SENT", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.23, "buyer_payout": 7.1598086, "seller_payout": 0.9306198} |
| 281 | p4-s8_fees-a-run7 | OBSERVED | traffic running before trade | {"sent": 248, "blocks": [{"h": 14242, "weight": 244, "txs": 0, "pool_bytes": 0, "fee_est": [1200000, 4600000, 19000000, 230000000]}, {"h": 14248, "weight": 244, "txs": 0, "pool_bytes": 0, "fee_est": [1200000, 4600000, 19000000, 230000000]}]} |
| 285 | p4-s8_fees-a-run7 | FAIL | blocks stayed loaded through the trade | {"blocks": 9, "loaded_blocks": 1, "sent": 844, "errors": 0, "first": [{"h": 14242, "weight": 244, "txs": 0, "pool_bytes": 0, "fee_est": [1200000, 4600000, 19000000, 230000000]}, {"h": 14248, "weight": 244, "txs": 0, "pool_bytes": 0, "fee_est": [1200000, 4600000, 19000000, 230000000]}], "last": [{"h" |
| 289 | p4-s6_reorg-run7 | FAIL | scenario aborted: miner wallet closed under it | "vey.RpcError get_address: -13 No wallet file. Cause: a manual diagnostic I ran at the same time re-opened the miner wallet (harness interference, not Haveno). Trade 8478658 left mid-flight; partition removed afterwards" |
| 296 | p4-setup7-final0010 | OBSERVED | top-up funding for the final scenarios (bob +400, alice +100) | null |
| 305 | p4-settle-stuck | OBSERVED | stuck trade xs8h6jwy-c55 before the dispute | {"state": "SELLER_SENT_PAYMENT_RECEIVED_MSG", "phase": "PAYMENT_RECEIVED", "payout_state": "PAYOUT_UNLOCKED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": true, "amount": 6.7, "buyer_payout": 7.701115, "seller_payout": 1.001115} |
| 329 | p4-s1_success-run8 | OBSERVED | alice guard record | {"payouts": [{"allocation": "buyer=MiDCLr6ePHh757rsQcRXV33p1gk936949Uj1mRyegNdP5zXnvLwa5vyK1uwSRNZp5a3GQZMDnLEzMbhdqtGEVee19HDsdqB:11496658000000;seller=MfsQKoMHnPjiP6XvPVeTdmLPe6WadDLRnDUhtfABDGdYXZu8jBMK2mgG1s7RgShXfG7J6myC5kk7kFnMAjgPGTqqQQvcy25:1496656800000", "kind": "NORMAL", "role": "CREATED" |
| 330 | p4-s1_success-run8 | OBSERVED | bob guard record | {"payouts": [{"allocation": "buyer=MiDCLr6ePHh757rsQcRXV33p1gk936949Uj1mRyegNdP5zXnvLwa5vyK1uwSRNZp5a3GQZMDnLEzMbhdqtGEVee19HDsdqB:11496658000000;seller=MfsQKoMHnPjiP6XvPVeTdmLPe6WadDLRnDUhtfABDGdYXZu8jBMK2mgG1s7RgShXfG7J6myC5kk7kFnMAjgPGTqqQQvcy25:1496656800000", "kind": "NORMAL", "role": "SIGNED", |
| 331 | p4-s1_success-run8 | OBSERVED | arbitrator guard record | {"payouts": [], "recoveryRequired": false, "settlementSuspended": false, "requiredConfirmations": 10} |
| 339 | p4-s6_reorg-run8 | FAIL | both parties suspend settlement after the reorg | {"alice": {"settlementSuspended": false, "suspendReason": null}, "bob": {"settlementSuspended": false, "suspendReason": null}} |
| 340 | p4-s6_reorg-run8 | FAIL | deposits no longer treated as unlocked | {"state": "DEPOSIT_TXS_UNLOCKED_IN_BLOCKCHAIN", "phase": "DEPOSITS_UNLOCKED", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.42, "buyer_payout": 0.0, "seller_payout": 0.0} |
| 341 | p4-s6_reorg-run8 | FAIL | buyer cannot confirm payment while suspended | "accepted" |
| 343 | p4-s8_fees-a-run8 | OBSERVED | traffic running before trade | {"sent": 663, "blocks": [{"h": 14909, "weight": 596973, "txs": 87, "pool_bytes": 493845, "fee_est": [1200000, 4600000, 19000000, 230000000]}, {"h": 14912, "weight": 596981, "txs": 87, "pool_bytes": 733928, "fee_est": [1200000, 4600000, 19000000, 230000000]}]} |
| 347 | p4-s8_fees-a-run8 | FAIL | blocks stayed loaded through the trade | {"blocks": 16, "loaded_blocks": 12, "sent": 4445, "errors": 0, "first": [{"h": 14909, "weight": 596973, "txs": 87, "pool_bytes": 493845, "fee_est": [1200000, 4600000, 19000000, 230000000]}, {"h": 14912, "weight": 596981, "txs": 87, "pool_bytes": 733928, "fee_est": [1200000, 4600000, 19000000, 230000 |
| 350 | p4-deepreorg-aftermath | OBSERVED | operator recovery: Haveno stopped, main wallet caches moved aside (keys kept) so each wallet resyncs from its restore height | null |
| 362 | p4-s6_reorg-run9 | FAIL | both parties suspend settlement after the reorg | {"alice": {"settlementSuspended": true, "suspendReason": "reorganisation moved deposit 31872456c9c76b83c12c0a4ad456470683d24e17e2a2343c1fb3ff3f4d1b468c; waiting for 10 confirmations in the new chain"}, "bob": {"settlementSuspended": false, "suspendReason": null}} |
| 363 | p4-s6_reorg-run9 | OBSERVED | trade phase after the reorg (Haveno phases are monotonic; guard blocks settlement) | {"state": "DEPOSIT_TXS_UNLOCKED_IN_BLOCKCHAIN", "phase": "DEPOSITS_UNLOCKED", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.43, "buyer_payout": 0.0, "seller_payout": 0.0} |
| 365 | p4-s6_reorg-run9 | FAIL | settlement resumes after re-confirmation | {"deposit_heights": [15693, 15693], "events": ["2026-11-17T10:14:01.275120810Z initialised", "2026-11-17T10:14:13.791472172Z required deposit confirmations 10 = max(10, ceil(2 x 8353931200000 / 34152439045578))", "2026-11-17T10:14:54.911282560Z REORG: deposit 5589978513a4d35d3c78bfc66d16a14af2b6be02 |
| 380 | p4-s6_reorg-run10 | OBSERVED | trade phase after the reorg (Haveno phases are monotonic; guard blocks settlement) | {"state": "DEPOSIT_TXS_UNLOCKED_IN_BLOCKCHAIN", "phase": "DEPOSITS_UNLOCKED", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.44, "buyer_payout": 0.0, "seller_payout": 0.0} |
| 385 | p4-deepreorg-aftermath-r6 | OBSERVED | Haveno wallet-rpc logs: refusals of reorgs deeper than 100 blocks (cumulative count since the r6 restart) | {"alice": "52", "bob": "50", "arbitrator": "82"} |
| 386 | p4-deepreorg-aftermath-r6 | OBSERVED | operator recovery after r6: main wallet caches moved aside, nodes restarted | null |
| 395 | p4-setup9-final0012 | OBSERVED | top-up funding for the full rerun on the final build (bob +400, alice +100) | null |
| 412 | p4-s1_success-run11 | OBSERVED | alice guard record | {"payouts": [{"allocation": "buyer=MhK4KmmmR1n9vaxsbEYH7yFbwT73Z6mM895qT4mduUjtcG6N6VTXjxjNProFUorgsvZ7KCqiyiLmSNbn1bD86CnVFboWnyv:11497464400000;seller=Mj9Sqefxx8YXekz34eKhdqRaVRXqRoRmE5pTSraGVTqo9oNgEshe7njNnR1rtGzVYTLkeQFVLKwVNMo9HqpsSTDGSYkBvCE:1496652000000", "kind": "NORMAL", "role": "CREATED" |
| 413 | p4-s1_success-run11 | OBSERVED | bob guard record | {"payouts": [{"allocation": "buyer=MhK4KmmmR1n9vaxsbEYH7yFbwT73Z6mM895qT4mduUjtcG6N6VTXjxjNProFUorgsvZ7KCqiyiLmSNbn1bD86CnVFboWnyv:11497464400000;seller=Mj9Sqefxx8YXekz34eKhdqRaVRXqRoRmE5pTSraGVTqo9oNgEshe7njNnR1rtGzVYTLkeQFVLKwVNMo9HqpsSTDGSYkBvCE:1496652000000", "kind": "NORMAL", "role": "SIGNED", |
| 414 | p4-s1_success-run11 | OBSERVED | arbitrator guard record | {"payouts": [], "recoveryRequired": false, "settlementSuspended": false, "requiredConfirmations": 10} |
| 415 | p4-s1_success-run11 | FAIL | buyer and seller balances moved by the trade | {"alice": 109.946112599996, "bob": 389.9803002} |
| 419 | p4-s1_success-run11 | OBSERVED | note on the balance check above (recorded post hoc) | {"alice_delta": 109.946112599996, "bob_delta": 389.9803002, "topup": {"alice": 100, "bob": 400}, "net_of_topup": {"alice": 9.946112599996, "bob": -10.0196998}} |
| 420 | p4-s3_cancel-run11 | FAIL | scenario aborted: reserved balance never reached 0 (recorded post hoc) | {"reserved_after_cancel_vey": 111.85, "open_offers_left_by_earlier_runs": ["6.0", "6.7", "6.2"]} |
| 422 | p4-s10_confirmations-c-control0012 | FAIL | deposits not treated as unlocked before the threshold | {"(confirmations, unlocked) samples": [[0, false], [9, false], [18, false], [31, true]], "required": 37} |
| 430 | p4-setup11-final0013 | OBSERVED | top-up funding before the full rerun on the final build (bob +700, alice +150) | null |
| 437 | p4-s10_confirmations-c-run12 | FAIL | scenario aborted at offer posting: seller lacked unlocked funds (recorded post hoc) | "Not enough funds to create offer" |
| 454 | p4-s1_success-run12 | OBSERVED | alice guard record | {"payouts": [{"allocation": "buyer=MaivmJcaAL46KKQJTHCmMhBPNC3wK4s2oTwxJaLKuTGbieZLdHhSZKpDq8RakDL5euU975DC2U2PVXTeHPD1qMzoLYcsHW7:11497464400000;seller=Mfy2FVGybM1X4f9aG6ttZQ7PyCxM9nCQC6RsBcFwsVuihyd1WZTeoKxaAXfotwEV3MBd7hnpt6JFrZguN5G1PDT9CGAw69q:1496656800000", "kind": "NORMAL", "role": "CREATED" |
| 455 | p4-s1_success-run12 | OBSERVED | bob guard record | {"payouts": [{"allocation": "buyer=MaivmJcaAL46KKQJTHCmMhBPNC3wK4s2oTwxJaLKuTGbieZLdHhSZKpDq8RakDL5euU975DC2U2PVXTeHPD1qMzoLYcsHW7:11497464400000;seller=Mfy2FVGybM1X4f9aG6ttZQ7PyCxM9nCQC6RsBcFwsVuihyd1WZTeoKxaAXfotwEV3MBd7hnpt6JFrZguN5G1PDT9CGAw69q:1496656800000", "kind": "NORMAL", "role": "SIGNED", |
| 456 | p4-s1_success-run12 | OBSERVED | arbitrator guard record | {"payouts": [], "recoveryRequired": false, "settlementSuspended": false, "requiredConfirmations": 10} |
| 503 | p4-s5_backup-a-run12 | OBSERVED | seller confirmed payment received after restore | "timed out waiting for restored seller re-learns payment sent; last=False" |
| 504 | p4-s5_backup-a-run12 | OBSERVED | trade settles after restore | "timed out waiting for payout published; last=False" |
| 506 | p4-s5_backup-a-run12 | OBSERVED | seller guard after restore | {"seq": 9, "nonceFresh": false, "nonceReason": "wallet opened", "recoveryRequired": false, "recoveryReason": null, "events": ["2026-11-17T11:25:05.633864262Z initialised", "2026-11-17T11:25:18.060028428Z required deposit confirmations 10 = max(10, ceil(2 x 8093117600000 / 34045060956781))", "2026-11 |
| 513 | p4-s6_reorg-run12 | OBSERVED | trade phase after the reorg (Haveno phases are monotonic; guard blocks settlement) | {"state": "DEPOSIT_TXS_FINALIZED_IN_BLOCKCHAIN", "phase": "DEPOSITS_FINALIZED", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.45, "buyer_payout": 0.0, "seller_payout": 0.0} |
| 519 | p4-s7_delayed-a-run12 | OBSERVED | guard state while the daemon was unresponsive | {"bob": {"lastSubmit": null, "lastSubmitDetail": null, "payouts": [], "events": ["2026-11-17T12:10:03.687962366Z initialised", "2026-11-17T12:10:16.332224486Z required deposit confirmations 10 = max(10, ceil(2 x 8444115200000 / 33949674179705))"]}} |
| 520 | p4-s7_delayed-a-run12 | OBSERVED | seller confirm call result | {"rpc": "ok"} |
| 524 | p4-s7_delayed-a-run12 | OBSERVED | seller guard after settlement | {"lastSubmit": null, "lastSubmitDetail": null, "payouts": [{"kind": "NORMAL", "role": "CREATED", "status": "LIVE", "txHash": null}, {"kind": "NORMAL", "role": "CREATED", "status": "LIVE", "txHash": null}], "events": ["2026-11-17T12:10:03.687962366Z initialised", "2026-11-17T12:10:16.332224486Z requi |
| 529 | p4-s7_delayed-c-run12 | OBSERVED | seller confirm call result | "ok" |
| 533 | p4-s7_delayed-ct-run12 | OBSERVED | seller confirm call result | "ok" |
| 541 | p4-s8_fees-a-run12 | OBSERVED | traffic running before trade | {"sent": 564, "blocks": [{"h": 19226, "weight": 597353, "txs": 87, "pool_bytes": 1340622, "fee_est": [1200000, 4600000, 19000000, 230000000]}, {"h": 19229, "weight": 597402, "txs": 87, "pool_bytes": 1313199, "fee_est": [1200000, 4600000, 19000000, 230000000]}]} |
| 545 | p4-s8_fees-a-run12 | FAIL | blocks stayed loaded through the trade | {"blocks": 13, "loaded_blocks": 7, "sent": 3224, "errors": 0, "first": [{"h": 19226, "weight": 597353, "txs": 87, "pool_bytes": 1340622, "fee_est": [1200000, 4600000, 19000000, 230000000]}, {"h": 19229, "weight": 597402, "txs": 87, "pool_bytes": 1313199, "fee_est": [1200000, 4600000, 19000000, 23000 |
| 557 | p4-s1_success-run12b | OBSERVED | alice guard record | {"payouts": [{"allocation": "buyer=MfdxaY3TAt6UNTZpgQW8JfhHbxXR8S4YTYoSAV87sfv9R1yYmX4SrmVA2bGS8wj1MwjLFC5Njafiw9uUNUpP53okRKrHbxC:11496653200000;seller=MfPFgkY3btgTAniF9C3hCxF2DJiMz17YzDuNbTN6VX3fE8LZqk3VpbeXKEreRyrCTVKfKxQQ2Wmm9Lee3Zh62mtPFSEsL4i:1497460800000", "kind": "NORMAL", "role": "CREATED" |
| 558 | p4-s1_success-run12b | OBSERVED | bob guard record | {"payouts": [{"allocation": "buyer=MfdxaY3TAt6UNTZpgQW8JfhHbxXR8S4YTYoSAV87sfv9R1yYmX4SrmVA2bGS8wj1MwjLFC5Njafiw9uUNUpP53okRKrHbxC:11496653200000;seller=MfPFgkY3btgTAniF9C3hCxF2DJiMz17YzDuNbTN6VX3fE8LZqk3VpbeXKEreRyrCTVKfKxQQ2Wmm9Lee3Zh62mtPFSEsL4i:1497460800000", "kind": "NORMAL", "role": "SIGNED", |
| 559 | p4-s1_success-run12b | OBSERVED | arbitrator guard record | {"payouts": [], "recoveryRequired": false, "settlementSuspended": false, "requiredConfirmations": 10} |
| 560 | p4-s1_success-run12b | FAIL | buyer and seller balances moved by the trade | {"alice": 561.941405, "bob": 61.9739702} |
| 562 | p4-s1_success-run12b | OBSERVED | note on the balance check above (recorded post hoc) | {"alice_delta": 561.941405, "bob_delta": 61.9739702, "s10c_payouts_unlocking": {"buyer": 551.9961072, "seller": 71.9928648}, "net": {"alice": 9.9453, "bob": -10.0189}} |
| 563 | p4-settle-stuck-final0013 | OBSERVED | stuck trade 1406291-4b1f before the dispute | {"state": "SELLER_RECEIVED_PAYMENT_SENT_MSG", "phase": "PAYMENT_SENT", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.23, "buyer_payout": 7.1606096, "seller_payout": 0.9297984} |
| 751 | p4-s11-run1 | OBSERVED | listening sockets in the Haveno container not bound to loopback (Haveno P2P/API only) | ["0.0.0.0:6666", "0.0.0.0:5555", "0.0.0.0:4444", "0.0.0.0:2002", "0.0.0.0:9999", "0.0.0.0:9998", "0.0.0.0:10000", "127.0.0.11:35513"] |
| 752 | p4-s11-run1 | OBSERVED | residual risk: root, or code running as the Haveno user, can read the login from process memory | null |
| 753 | p4-s8_fees-c-run1 | OBSERVED | traffic running after the trade was agreed | {"sent": 558, "blocks": [{"h": 19455, "weight": 246, "txs": 0, "pool_bytes": 0, "fee_est": [1200000, 4600000, 19000000, 230000000]}, {"h": 19458, "weight": 487723, "txs": 71, "pool_bytes": 0, "fee_est": [1200000, 4600000, 19000000, 230000000]}]} |
| 769 | p4-s12-witness-run1 | FAIL | run aborted: witness container could not write its data directory (volume owned by root, server ran as uid 10001), so every witness write failed with no response | "witness log: 77 PermissionError in makedirs; guard saw the witness as unreachable and as empty" |
| 777 | p4-s12-witness-run2 | FAIL | run did not start: syntax error introduced when the trade amount was edited | "SyntaxError: '(' was never closed (line 18)" |
| 784 | p4-s1_success-witness-run1 | OBSERVED | alice guard record | {"payouts": [{"allocation": "buyer=Mai2vtzUPvKQ62SLUR5UuqBXSr18tdMgoU3LsHPchqPAUnTD2ubsoC543zHmGwd3owaQKReKokkfUJL91tbQadb3ARazW9U:11496646000000;seller=MhTBiB6Qbw8hZ8qDUYXo9wRBhF38q9UwMURhFcPfZyRL4jB7Skad5LMDBWv34w15a7aSJDz3qB5ULUJC1apL2sp6JMJ6Zmv:1496652000000", "kind": "NORMAL", "role": "CREATED" |
| 785 | p4-s1_success-witness-run1 | OBSERVED | bob guard record | {"payouts": [{"allocation": "buyer=Mai2vtzUPvKQ62SLUR5UuqBXSr18tdMgoU3LsHPchqPAUnTD2ubsoC543zHmGwd3owaQKReKokkfUJL91tbQadb3ARazW9U:11496646000000;seller=MhTBiB6Qbw8hZ8qDUYXo9wRBhF38q9UwMURhFcPfZyRL4jB7Skad5LMDBWv34w15a7aSJDz3qB5ULUJC1apL2sp6JMJ6Zmv:1496652000000", "kind": "NORMAL", "role": "SIGNED", |
| 786 | p4-s1_success-witness-run1 | OBSERVED | arbitrator guard record | {"payouts": [], "recoveryRequired": false, "settlementSuspended": false, "requiredConfirmations": 10} |
| 797 | p4-settle-stuck-witness | OBSERVED | stuck trade w9znjrr7-b22 before the dispute | {"state": "SELLER_RECEIVED_PAYMENT_SENT_MSG", "phase": "PAYMENT_SENT", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.53, "buyer_payout": 0.0, "seller_payout": 0.0} |
| 810 | p4-s12-witness-run3 | FAIL | payout after recovery | "timed out waiting for payout after recovery; last=False" |
| 811 | p4-settle-stuck-witness-s12run3 | OBSERVED | stuck trade S3kTukoq-24b before the dispute | {"state": "SELLER_RECEIVED_PAYMENT_SENT_MSG", "phase": "PAYMENT_SENT", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.57, "buyer_payout": 7.5507936, "seller_payout": 0.9807984} |
| 818 | p4-setup15-final0019 | FAIL | every running monero-wallet-rpc is the patched build | [{"pid": "264", "exe": "/home/vey/haveno/alice/monero-wallet-rpc", "sha256": "6a5c5eeeb2cb09db81d1d36f660068dc82dd19c9ef98b7af2728bdf22727563a", "inode_matches_running": false}, {"pid": "307", "exe": "/home/vey/haveno/bob/monero-wallet-rpc", "sha256": "6a5c5eeeb2cb09db81d1d36f660068dc82dd19c9ef98b7a |
| 878 | p4-s11-final0019 | OBSERVED | listening sockets in the Haveno container not bound to loopback (Haveno P2P/API only) | ["0.0.0.0:6666", "127.0.0.11:33545", "0.0.0.0:4444", "0.0.0.0:5555", "0.0.0.0:10000", "0.0.0.0:9998", "0.0.0.0:9999", "0.0.0.0:2002"] |
| 879 | p4-s11-final0019 | OBSERVED | residual risk: the Haveno daemon holds each login in its own JVM memory, and its uid can read the wallet files; host root is unrestricted | null |
| 908 | p4-s5_backup-a-final0019 | OBSERVED | seller guard after restore | {"seq": 16, "nonceFresh": false, "nonceReason": "used to create a payout", "recoveryRequired": false, "recoveryReason": null, "events": ["2026-11-17T17:00:15.554652582Z initialised", "2026-11-17T17:00:26.523610585Z required deposit confirmations 10 = max(10, ceil(2 x 8093931200000 / 33797561159436)) |
| 909 | p4-s8_fees-a-final0019 | OBSERVED | traffic running before trade | {"sent": 587, "blocks": [{"h": 21253, "weight": 597461, "txs": 87, "pool_bytes": 130412, "fee_est": [1200000, 4600000, 19000000, 230000000], "sent": 280, "errors": 0, "last_error": null}, {"h": 21255, "weight": 597487, "txs": 87, "pool_bytes": 796252, "fee_est": [1200000, 4600000, 19000000, 23000000 |
| 913 | p4-s8_fees-a-final0019 | FAIL | blocks stayed loaded through the trade | {"blocks": 15, "loaded_blocks": 10, "sent": 4025, "errors": 0, "per_block": [[21253, 87, 280, 0, null], [21255, 87, 271, 0, null], [21258, 87, 266, 0, null], [21262, 87, 264, 0, null], [21264, 87, 265, 0, null], [21268, 87, 264, 0, null], [21271, 87, 264, 0, null], [21274, 87, 261, 0, null], [21278, |
| 916 | p4-s14-final0019 | FAIL | 300-block reorganisation run (review_fixes deepreorg) | ["RUN_ID must match [A-Za-z0-9_]{1,32}"] |
| 917 | p4-s14-final0019 | FAIL | run aborted after the reorg step failed to start | "review_fixes.py refused the derived RUN_ID (hyphens); no reorg happened" |
| 918 | p4-s8_fees-a-final0019b | OBSERVED | traffic running before trade | {"sent": 392, "blocks": []} |
| 919 | p4-s14-final0019b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 920 | p4-s8_fees-a-final0019b | FAIL | run aborted: deposits never unlocked because the generator never mined | "traffic sent 392 txs in 330 s, but the pool-size trigger (>= 450 listed pool txs) never fired; get_transaction_pool listed far fewer than were sent" |
| 921 | p4-s14-final0019b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 922 | p4-s14-final0019b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 923 | p4-s14-final0019b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 924 | p4-s14-final0019b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 927 | p4-s14-final0019c | FAIL | every Haveno node rescanned and reopened its wallets without an operator | {"alice": "0", "bob": "0", "arbitrator": "0"} |
| 928 | p4-s14-final0019c | FAIL | wallets had refused the reorg (so the rescan was needed) | {"alice": "0", "bob": "0", "arbitrator": "0"} |
| 932 | p4-s14-final0019c | OBSERVED | alice guard after the reorg | {"suspended": false, "recovery": false, "events": []} |
| 933 | p4-s14-final0019c | OBSERVED | bob guard after the reorg | {"suspended": false, "recovery": false, "events": []} |
| 934 | p4-s8_fees-a-final0019c | OBSERVED | traffic running before trade | {"sent": 0, "blocks": []} |
| 935 | p4-s8_fees-a-final0019c | FAIL | run aborted: the generator sent nothing, so no blocks were mined and deposits never unlocked | {"sent": 0} |
| 938 | p4-s14-final0019d | FAIL | every Haveno node rescanned and reopened its wallets without an operator | {"alice": "0", "bob": "0", "arbitrator": "0"} |
| 939 | p4-s14-final0019d | FAIL | wallets had refused the reorg (so the rescan was needed) | {"alice": "0", "bob": "0", "arbitrator": "0"} |
| 943 | p4-s14-final0019d | OBSERVED | alice guard after the reorg | {"suspended": false, "recovery": false, "events": []} |
| 944 | p4-s14-final0019d | OBSERVED | bob guard after the reorg | {"suspended": false, "recovery": false, "events": []} |
| 945 | p4-s8_fees-a-final0019c | OBSERVED | cause of the abort | "every generator transfer failed: 'Daemon response did not include the requested real output' (the miner wallet still held outputs from the chain detached by the preceding s14 300-block reorg)" |
| 948 | p4-s8_fees-a-final0021 | OBSERVED | traffic running before trade | {"sent": 594, "blocks": [{"h": 24011, "weight": 597673, "txs": 87, "pool_bytes": 700422, "fee_est": [1200000, 4500000, 18000000, 230000000], "sent": 450, "errors": 0, "last_error": null}]} |
| 950 | p4-s8_fees-a-final0021 | FAIL | trade completes under sustained load | "deposits not unlocked after 3600 s (TimeoutError 23:18:39Z)" |
| 954 | p4-s14-final0021 | FAIL | wallets had refused the reorg (so the rescan was needed) | {"alice": "0", "bob": "0", "arbitrator": "0"} |
| 956 | p4-s14-final0021 | FAIL | trade completes after the deep reorg | "<_InactiveRpcError of RPC that terminated with:\n\tstatus = StatusCode.DEADLINE_EXCEEDED\n\tdetails = \"Deadline Exceeded\"\n\tdebug_error_string = \"DEADLINE_EXCEEDED:Deadline Exceeded\"\n>" |
| 957 | p4-s14-final0021 | OBSERVED | alice guard after the reorg | {"suspended": false, "recovery": false, "events": []} |
| 958 | p4-s14-final0021 | OBSERVED | bob guard after the reorg | {"suspended": false, "recovery": false, "events": []} |
| 968 | p4-s8_fees-a-final0022 | OBSERVED | traffic running before trade | {"sent": 0, "blocks": []} |
| 969 | p4-s8_fees-a-final0022 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 970 | p4-s8_fees-a-final0022 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 971 | p4-s8_fees-a-final0022 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 972 | p4-s8_fees-a-final0022 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 973 | p4-s8_fees-a-final0022 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 974 | p4-s8_fees-a-final0022 | FAIL | take offer under load | "maker NACK: offer temporarily unavailable for the selected amount" |
| 975 | p4-s8_fees-a-final0022b | OBSERVED | traffic running before trade | {"sent": 603, "blocks": [{"h": 24644, "weight": 597695, "txs": 87, "pool_bytes": 700506, "fee_est": [1200000, 4500000, 18000000, 230000000], "sent": 450, "errors": 0, "last_error": null}]} |
| 979 | p4-s8_fees-a-final0022b | FAIL | payout unlocked under load | "payout published (no dispute) but not 10 confirmations within 3600 s (TimeoutError 03:44:24Z)" |
| 980 | p4-s8_fees-a-final0022b | OBSERVED | deposit fee cost at the top tier | {"deposit_fee_each_party_atomic": 486910000000, "vey": 0.48691, "seller_security_deposit_returned": 0.5385} |
| 981 | p4-s8_fees-a-final0022b | OBSERVED | correction: why the payout did not unlock in the run | {"last_block": "24663 at 02:51:52Z", "miner_wallet_rpc": "exited 139 (segfault) at 03:01:01Z"} |
| 997 | p4-s15-quote-fee0024 | OBSERVED | no load: fee breakdown | {"trade_amount_vey": 6.91, "buyer_security_deposit_agreed_vey": 1.0365, "buyer_security_deposit_in_escrow_vey": 1.0365, "seller_security_deposit_agreed_vey": 1.0365, "seller_security_deposit_in_escrow_vey": 1.0365, "maker_fee_vey": 0.010365, "taker_fee_vey": 0.03455, "deposit_tier": 1, "tier_rate_at |
| 1002 | p4-s15-small-fee0024 | FAIL | small 0.25: trade taken | "An error occurred at task: MaybeSendSignContractRequest\nException message: Cairnport: deposit fee 12586500000 (weight 2797) exceeds the limit 5000000000 (approval 5000000000, max 50000000000, 2.0% of trade amount 250000000000). The trade was stopped before any deposit was committed; re-quote and a |
| 1003 | p4-s15-small-fee0024 | FAIL | small 0.5: trade taken | "An error occurred at task: MaybeSendSignContractRequest\nException message: Cairnport: deposit fee 12586500000 (weight 2797) exceeds the limit 10000000000 (approval 10000000000, max 50000000000, 2.0% of trade amount 500000000000). The trade was stopped before any deposit was committed; re-quote and |
| 1004 | p4-s15-small-fee0024 | OBSERVED | small 1.0: fee breakdown | {"trade_amount_vey": 1.0, "buyer_security_deposit_agreed_vey": 0.15, "buyer_security_deposit_in_escrow_vey": 0.15, "seller_security_deposit_agreed_vey": 0.15, "seller_security_deposit_in_escrow_vey": 0.15, "maker_fee_vey": 0.0015, "taker_fee_vey": 0.005, "deposit_tier": 2, "tier_rate_atomic_per_byte |
| 1006 | p4-s15-oneside-fee0024 | FAIL | oneside: only the maker deposit is on chain | "both deposits in the pool after the fault; the run then timed out waiting for a mined maker deposit (no blocks were mined: test bug)" |
| 1009 | p4-s15-small-fee0024 | OBSERVED | small 1.0: measured costs | {"amount_vey": 1.0, "maker_fee": 0.0015, "taker_fee": 0.005, "buyer_deposit_fee": 0.0125865, "seller_deposit_fee": 0.009531, "payout_fee": 0.0027168, "miner_fees_vey": 0.0248343, "miner_fees_pct": 2.483, "all_fees_pct": 3.133, "security_deposits_vey": [0.15, 0.15]} |
| 1010 | p4-s15-small-fee0024 | OBSERVED | small 2.0: fee breakdown | {"trade_amount_vey": 2.0, "buyer_security_deposit_agreed_vey": 0.3, "buyer_security_deposit_in_escrow_vey": 0.3, "seller_security_deposit_agreed_vey": 0.3, "seller_security_deposit_in_escrow_vey": 0.3, "maker_fee_vey": 0.003, "taker_fee_vey": 0.01, "deposit_tier": 1, "tier_rate_atomic_per_byte": 120 |
| 1014 | p4-s15-small-fee0024 | OBSERVED | small 2.0: measured costs | {"amount_vey": 2.0, "maker_fee": 0.003, "taker_fee": 0.01, "buyer_deposit_fee": 0.0033528, "seller_deposit_fee": 0.002538, "payout_fee": 0.0027192, "miner_fees_vey": 0.00861, "miner_fees_pct": 0.43, "all_fees_pct": 1.081, "security_deposits_vey": [0.3, 0.3]} |
| 1015 | p4-s15-small-fee0024 | OBSERVED | small: cost table | [{"amount_vey": 1.0, "maker_fee": 0.0015, "taker_fee": 0.005, "buyer_deposit_fee": 0.0125865, "seller_deposit_fee": 0.009531, "payout_fee": 0.0027168, "miner_fees_vey": 0.0248343, "miner_fees_pct": 2.483, "all_fees_pct": 3.133, "security_deposits_vey": [0.15, 0.15]}, {"amount_vey": 2.0, "maker_fee": |
| 1016 | p4-s15-load-fee0024 | OBSERVED | load: quote under load | {"tier": 4, "rate_per_byte": 230000000, "clearing_rate": 230000000, "pool_weight": 212912, "block_weight": 246, "estimated_weight": 2200, "estimated_fee": 506000000000, "configured_limit": 50000000000, "max_deposit_fee": 50000000000, "max_deposit_fee_pct": 2.0, "fee_on_top": true, "approval_required |
| 1017 | p4-s15-small-fee0024 | FAIL | small: deposits used the default fee tier on a quiet chain | {"buyer_deposit_fee_rate": "4.5M/byte (tier 2) on 0.25/0.5/1.0", "quote_tier_no_load": 1} |
| 1022 | p4-s15-load-fee0024 | OBSERVED | load: blocks loaded during the run | {"blocks": 0, "loaded": 0, "sent": 230, "errors": 0, "generator_restarts": 0} |
| 1029 | p4-s15-load-fee0024 | FAIL | load: trades funded under load after the user raised limits | "maker (seller) deposit refused: fee 1.73926 VEY (weight 7562) above its approval 0.759 VEY" |
| 1038 | p4-s15-oneside-fee0026 | FAIL | oneside: seller (committed) opens a dispute | "The deposit transactions are not confirmed and available. You cannot open an arbitration dispute with a pending deposit transaction. Please wait until both deposit transasctions are confirmed and available.\n\nFor further help, please contact Haveno support in our Matrix chatroom." |
| 1040 | p4-s15-small-fee0026 | FAIL | small 0.1: trade taken | "An error occurred at task: MaybeSendSignContractRequest\nException message: Cairnport: deposit fee 3352800000 (weight 2794) exceeds the limit 2000000000 (approval 2000000000, max 50000000000, 2.0% of trade amount 100000000000). The trade was stopped before any deposit was committed; re-quote and ap |
| 1041 | p4-s15-small-fee0026 | OBSERVED | small 0.26: fee breakdown | {"trade_amount_vey": 0.26, "buyer_security_deposit_agreed_vey": 0.1, "buyer_security_deposit_in_escrow_vey": 0.1, "seller_security_deposit_agreed_vey": 0.1, "seller_security_deposit_in_escrow_vey": 0.1, "maker_fee_vey": 0.00039, "taker_fee_vey": 0.0013, "deposit_tier": 1, "tier_rate_atomic_per_byte" |
| 1045 | p4-s15-oneside-fee0026 | FAIL | oneside: arbitrator refunds the committed deposit | "ResolveDispute refused: payout amounts 1.0455 + 8.0155 exceed the escrow balance 8.0155 (no funds moved)" |
| 1046 | p4-s15-small-fee0026 | OBSERVED | small 0.26: measured costs | {"amount_vey": 0.26, "maker_fee": 0.00039, "taker_fee": 0.0013, "buyer_deposit_fee": 0.0033528, "seller_deposit_fee": 0.002532, "payout_fee": 0.0027132, "miner_fees_vey": 0.008598, "miner_fees_pct": 3.307, "all_fees_pct": 3.957, "security_deposits_vey": [0.1, 0.1]} |
| 1047 | p4-s15-small-fee0026 | OBSERVED | small 0.51: fee breakdown | {"trade_amount_vey": 0.51, "buyer_security_deposit_agreed_vey": 0.1, "buyer_security_deposit_in_escrow_vey": 0.1, "seller_security_deposit_agreed_vey": 0.1, "seller_security_deposit_in_escrow_vey": 0.1, "maker_fee_vey": 0.000765, "taker_fee_vey": 0.00255, "deposit_tier": 1, "tier_rate_atomic_per_byt |
| 1051 | p4-s15-small-fee0026 | OBSERVED | small 0.51: measured costs | {"amount_vey": 0.51, "maker_fee": 0.000765, "taker_fee": 0.00255, "buyer_deposit_fee": 0.0033516, "seller_deposit_fee": 0.0025356, "payout_fee": 0.0027084, "miner_fees_vey": 0.0085956, "miner_fees_pct": 1.685, "all_fees_pct": 2.335, "security_deposits_vey": [0.1, 0.1]} |
| 1052 | p4-s15-small-fee0026 | OBSERVED | small 1.01: fee breakdown | {"trade_amount_vey": 1.01, "buyer_security_deposit_agreed_vey": 0.1515, "buyer_security_deposit_in_escrow_vey": 0.1515, "seller_security_deposit_agreed_vey": 0.1515, "seller_security_deposit_in_escrow_vey": 0.1515, "maker_fee_vey": 0.001515, "taker_fee_vey": 0.00505, "deposit_tier": 1, "tier_rate_at |
| 1056 | p4-s15-small-fee0026 | OBSERVED | small 1.01: measured costs | {"amount_vey": 1.01, "maker_fee": 0.001515, "taker_fee": 0.00505, "buyer_deposit_fee": 0.003354, "seller_deposit_fee": 0.0033516, "payout_fee": 0.0027144, "miner_fees_vey": 0.00942, "miner_fees_pct": 0.933, "all_fees_pct": 1.583, "security_deposits_vey": [0.1515, 0.1515]} |
| 1057 | p4-s15-small-fee0026 | OBSERVED | small 2.01: fee breakdown | {"trade_amount_vey": 2.01, "buyer_security_deposit_agreed_vey": 0.3015, "buyer_security_deposit_in_escrow_vey": 0.3015, "seller_security_deposit_agreed_vey": 0.3015, "seller_security_deposit_in_escrow_vey": 0.3015, "maker_fee_vey": 0.003015, "taker_fee_vey": 0.01005, "deposit_tier": 1, "tier_rate_at |
| 1061 | p4-s15-small-fee0026 | OBSERVED | small 2.01: measured costs | {"amount_vey": 2.01, "maker_fee": 0.003015, "taker_fee": 0.01005, "buyer_deposit_fee": 0.002538, "seller_deposit_fee": 0.0033564, "payout_fee": 0.002712, "miner_fees_vey": 0.0086064, "miner_fees_pct": 0.428, "all_fees_pct": 1.078, "security_deposits_vey": [0.3015, 0.3015]} |
| 1062 | p4-s15-small-fee0026 | OBSERVED | small 5.01: fee breakdown | {"trade_amount_vey": 5.01, "buyer_security_deposit_agreed_vey": 0.7515, "buyer_security_deposit_in_escrow_vey": 0.7515, "seller_security_deposit_agreed_vey": 0.7515, "seller_security_deposit_in_escrow_vey": 0.7515, "maker_fee_vey": 0.007515, "taker_fee_vey": 0.02505, "deposit_tier": 1, "tier_rate_at |
| 1066 | p4-s15-small-fee0026 | OBSERVED | small 5.01: measured costs | {"amount_vey": 5.01, "maker_fee": 0.007515, "taker_fee": 0.02505, "buyer_deposit_fee": 0.0033528, "seller_deposit_fee": 0.0033552, "payout_fee": 0.0027108, "miner_fees_vey": 0.0094188, "miner_fees_pct": 0.188, "all_fees_pct": 0.838, "security_deposits_vey": [0.7515, 0.7515]} |
| 1067 | p4-s15-small-fee0026 | OBSERVED | small: cost table | [{"amount_vey": 0.26, "maker_fee": 0.00039, "taker_fee": 0.0013, "buyer_deposit_fee": 0.0033528, "seller_deposit_fee": 0.002532, "payout_fee": 0.0027132, "miner_fees_vey": 0.008598, "miner_fees_pct": 3.307, "all_fees_pct": 3.957, "security_deposits_vey": [0.1, 0.1]}, {"amount_vey": 0.51, "maker_fee" |
| 1068 | p4-s15-load-fee0026 | OBSERVED | load: quote under load | {"tier": 4, "rate_per_byte": 230000000, "clearing_rate": 230000000, "pool_weight": 446469, "block_weight": 300000, "estimated_weight": 2119, "estimated_fee": 487370000000, "from_wallet_dry_run": true, "security_deposit": 1081500000000, "deposit_amount": 1081500000000, "configured_limit": 50000000000 |
| 1077 | p4-s15-load-fee0026 | OBSERVED | load cooperative: fee breakdown | {"trade_amount_vey": 7.23, "buyer_security_deposit_agreed_vey": 1.0845, "buyer_security_deposit_in_escrow_vey": 1.0845, "seller_security_deposit_agreed_vey": 1.0845, "seller_security_deposit_in_escrow_vey": 1.0845, "maker_fee_vey": 0.010845, "taker_fee_vey": 0.03615, "deposit_tier": 4, "tier_rate_at |
| 1080 | p4-s15-load-fee0026 | OBSERVED | load arbitrated: fee breakdown | {"trade_amount_vey": 7.27, "buyer_security_deposit_agreed_vey": 1.0905, "buyer_security_deposit_in_escrow_vey": 1.0905, "seller_security_deposit_agreed_vey": 1.0905, "seller_security_deposit_in_escrow_vey": 1.0905, "maker_fee_vey": 0.010905, "taker_fee_vey": 0.03635, "deposit_tier": 4, "tier_rate_at |
| 1083 | p4-s15-load-fee0026 | OBSERVED | load restart: fee breakdown | {"trade_amount_vey": 7.29, "buyer_security_deposit_agreed_vey": 1.0935, "buyer_security_deposit_in_escrow_vey": 1.0935, "seller_security_deposit_agreed_vey": 1.0935, "seller_security_deposit_in_escrow_vey": 1.0935, "maker_fee_vey": 0.010935, "taker_fee_vey": 0.03645, "deposit_tier": 4, "tier_rate_at |
| 1092 | p4-s15-load-fee0026 | OBSERVED | load: payouts confirmed while the top-tier load continued (15 min observed) | {"confirmed": {"cooperative": false, "arbitrated": false, "restart": false}, "payout_fee_vey": {"cooperative": 0.010152, "arbitrated": 0.0101745, "restart": 0.0101655}, "generator_restarts": 0} |
| 1093 | p4-s15-load-fee0026 | OBSERVED | load: blocks loaded during the run | {"blocks": 13, "loaded": 13, "sent": 1727, "errors": 0, "generator_restarts": 0} |
| 1108 | p4-s15-oneside-fee0027b | FAIL | oneside: buyer's uncommitted deposit inputs are released (balance and reservations as before, less nothing) | {"before": {"balance": 2283269341083322, "available": 2283269341083322, "reserved": 27082522066666}, "after": {"balance": 2282182535883322, "available": 2242496358283322, "reserved": 28131022066666}, "buyer_trade_state": "ARBITRATOR_PUBLISHED_DEPOSIT_TXS"} |
| 1133 | p4-s15-arbrestart-fee0029 | FAIL | arbitrator restart between deposits: both parties' funds unchanged after the stopped trade | {"alice": [{"balance": 2306226182149988, "available": 2306226182149988, "reserved": 4087336200000}, {"balance": 2306226182149988, "available": 2306226182149988, "reserved": 4087336200000}], "bob": [{"balance": 118943105150000, "available": 118943105150000, "reserved": 254049311300000}, {"balance": 1 |
| 1134 | p4-s15-approval-fee0029 | FAIL | approval a: approved take refused by the fee limit (approval 1 atomic unit) | "offer with id 'LSUVs9U-bb0355fc-ad05-4d68-87e6-567258016267-1130' not found" |
| 1135 | p4-s15-approval-fee0029 | FAIL | approval a: the refused take's approval was revoked | "LSUVs9U-bb0355fc-ad05-4d68-87e6-567258016267-1130=1,taker,1795015362237" |
| 1136 | p4-s15-approval-fee0029 | FAIL | approval a: unapproved retry refused (needs a new approval) | "offer with id 'LSUVs9U-bb0355fc-ad05-4d68-87e6-567258016267-1130' not found" |
| 1139 | p4-s15-arbrestart-fee0029 | FAIL | arbitrator restart between deposits: relay check after the restart exercised | "the 240 s hold outlasted Haveno's 180 s protocol timeout: the taker failed the trade at 15:19:07Z and the arbitrator (back up, trade kept) refused the late request as timed out at 15:20:07Z, before the relay step. Nothing was relayed. Rerun with a 150 s hold (fee0029b)" |
| 1141 | p4-s15-approval-fee0029 | FAIL | approval b: unapproved retry refused; the earlier approval was not reused | "offer with id 'bxtsqhs-b9fc1ee5-a85d-4316-8973-9cdb2ed00120-1130' not found" |
| 1145 | p4-s15-approval-fee0029 | FAIL | approval c: after the restart, the unapproved retry is refused | "offer with id 'OXJRCOT-322b2c47-2511-44f3-9436-9716f4559116-1130' not found" |
| 1146 | p4-s15-approval-fee0029 | FAIL | approval c: a fresh approval then takes the offer | "offer with id 'OXJRCOT-322b2c47-2511-44f3-9436-9716f4559116-1130' not found" |
| 1153 | p4-s15-approval-fee0029b | FAIL | approval a: approved take refused by the fee limit (approval 1 atomic unit) | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 1154 | p4-s15-approval-fee0029b | FAIL | approval a: the refused take's approval was revoked | "OXJRCOT-322b2c47-2511-44f3-9436-9716f4559116-1130=50000000000,taker,1795016103015\nrhan0iti-f0b53e5c-01ed-4402-a389-b852320ac6f8-1130=1,taker,1795016747469" |
| 1155 | p4-s15-approval-fee0029b | FAIL | approval a: unapproved retry refused (needs a new approval) | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 1156 | p4-s15-arbrestart-fee0029b | OBSERVED | arbitrator restart between deposits: what the restart does | {"arbitrator_log_on_restart": ["Nov-18 15:39:57.018 [pool-4-thread-6] WARN  h.c.trade.Trade: Scheduling to remove trade if unfunded for ArbitratorTrade VFPZEM-8db63ff4-9e0d-446f-b760-3894845e1643-1130 from height 25849", "Nov-18 15:39:57.019 [pool-4-thread-6] INFO  h.c.t.TradeManager: TradeManager.r |
| 1160 | p4-s15-approval-fee0029b | FAIL | approval b: unapproved retry refused; the earlier approval was not reused | "the maximum allowed number of takeoffer calls (3/minute) has been exceeded" |
| 1161 | p4-s15-approval-fee0029b | FAIL | approval b: the unapproved request revoked the stored approval | "OXJRCOT-322b2c47-2511-44f3-9436-9716f4559116-1130=50000000000,taker,1795016103015\nUBWCUUEE-5f21a2fc-5ad6-4cb8-bc17-20196945d6bc-1130=50000000000,taker,1795016775395" |
| 1165 | p4-s15-approval-fee0029b | FAIL | approval c: a fresh approval then takes the offer | "offer taken" |
| 1180 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1181 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1182 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1183 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1184 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1185 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1186 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1195 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1196 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1197 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1198 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1199 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1200 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1201 | p4-s15-approval-fee0028b | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 1202 | p4-s15-approval-fee0028b | FAIL | approval c: a fresh approval then takes the offer | "Timeout reached. Protocol did not complete in 180 sec. TradeID=952995-52cff77e-b1eb-46d7-897d-332b7fc27982-1130, state=CONTRACT_SIGNATURE_REQUESTED" |
| 1258 | p4-s15-recovery-seller-normal-fee0029r | FAIL | recovery seller-only normal: recovery RELEASED by itself (no close, no Haveno restart) | {"state": "SWEEP_CONFIRMED after 10+ confirmations", "log": "Nov-18 18:28:40.554 [pool-4-thread-129] WARN  h.c.t.c.CairnportDepositRecovery: Cairnport recovery for ursnxv: step failed, will retry on the next block or poll: deposit input d081b118750f97ae2b06985a36854a99f4f0c3e9605c"} |
| 1290 | p4-s15-payoutevict-long-fee0029s | FAIL | payout evicted for 6 blocks: payout still missing after 6 blocks (re-broadcast held) | {"payout": "a9cea54fb162d333c63384803f635f117912ae58f00c92bfc955736cf71441e9"} |
| 1294 | p4-s15-payoutevict-long-fee0029s | OBSERVED | payout evicted for 6 blocks: correction to the FAIL row above (test assumption) | {"missing_since_height": 30138, "held_log": "18:52:03 re-broadcast held until 6 blocks", "rebroadcast_log": "18:52:24 by bob", "confirmed_height": 30151, "guard_log": ""} |
| 1297 | p4-s15-recovery-seller-race-fee0029s | FAIL | recovery seller-only race: arbitrator sees the dispute | {"trade": "iagtwr", "arbitrator_log": "IllegalStateException: Multisig import still needed for ArbitratorTrade iagtwr after already importing", "seller_log": "DisputeOpenedMessage was nacked. We close the dispute now."} |
| 1303 | p4-s15-recovery-buyer-outage-fee0029s | FAIL | recovery buyer-only outage: test completes | {"error": "URLError Connection refused in chain_height() while node A restarted"} |
| 1343 | p4-s16-recovery-seller-spend-fee0030 | FAIL | recovery seller-only spend: disposable wallet received, confirmed and unlocked every recovered output | {"rows": [{"tx": "ac7122659c15dfb271c9a178aeabf55e66fb17e7c092812ed39ec6e3a1ffc817", "sent": 7271124600000, "received": 7271124600000, "confirmations": 13, "unlocked": true}], "unlocked_balance": 57263795000000, "expected": 7271124600000} |
| 1344 | p4-s16-recovery-seller-spend-fee0030 | FAIL | recovery seller-only spend: loser's balance = before - recovery fee - what it sent away; reservations unchanged | {"before": {"balance": 2322390030149988, "available": 2266560699483322, "reserved": 4994836200000}, "after": {"balance": 2272391862549988, "available": 2216562531883322, "reserved": 4994836200000}, "recovery_fee": 1832400000, "sent_to_disposable": 7272960600000} |
| 1355 | p4-s16-recovery-buyer-spend-fee0030 | FAIL | recovery buyer-only spend: loser's balance = before - recovery fee - what it sent away; reservations unchanged | {"before": {"balance": 220489091050000, "available": 220489091050000, "reserved": 584042345000000}, "after": {"balance": 220487256250000, "available": 220487256250000, "reserved": 584042345000000}, "recovery_fee": 1834800000, "sent_to_disposable": 30857362000000} |
| 1371 | p4-s16-recovery-seller-reorg-fee0030 | FAIL | recovery seller-only reorg: the loser's escrow wallet is kept (one-sided escrow) | null |
| 1380 | p4-s16-recovery-buyer-reorgconf-fee0030 | FAIL | recovery buyer-only reorgconf: recovery goes back to waiting after the reorg | {"state": "SWEEP_CONFIRMED (not RELEASED)", "log": "09:53:12 step failed: daemon reports deposit input 5aa2734a... as TX_POOL"} |
| 1383 | p4-s16-payoutguard-fee0030 | FAIL | payout guard: Haveno's revert path was reached and the guard kept the state (no revert, no new payout) | {"guard_log": "", "states": [{"h": 31535, "alice": "PAYOUT_PUBLISHED", "bob": "PAYOUT_PUBLISHED", "in_pool": false}, {"event": "seller killed and restarted while the payout was missing"}, {"h": 31539, "alice": "PAYOUT_PUBLISHED", "bob": "PAYOUT_PUBLISHED", "in_pool": false}]} |
| 1386 | p4-s16-payoutguard-fee0030 | OBSERVED | payout guard: correction to the FAIL row above (test timing) | {"missing_since_height": 31533, "rebroadcast": "10:09:24 by the seller after its restart"} |
| 1387 | p4-s16-mixedload-fee0030 | FAIL | mixed-rate load: load generator primed | {"error": "TimeoutError: transactions never left the pool"} |
| 1403 | p4-s16-recovery-seller-spend-fee0030b | FAIL | recovery seller-only spend: loser's balance = before - recovery fee - what it sent away; reservations unchanged | {"before": {"balance": 2278928240349988, "available": 2215514626483322, "reserved": 4994836200000}, "after": {"balance": 2278926558449988, "available": 2215512944583322, "reserved": 4994836200000}, "recovery_fee": 1681900000, "sent_to_disposable": 7710930100000} |
| 1415 | p4-s16-recovery-buyer-spend-fee0030b | FAIL | recovery buyer-only spend: loser's balance = before - recovery fee - what it sent away; reservations unchanged | {"before": {"balance": 183203377450000, "available": 183203377450000, "reserved": 584042345000000}, "after": {"balance": 183201698850000, "available": 183201698850000, "reserved": 584042345000000}, "recovery_fee": 1678600000, "sent_to_disposable": 27882959400000} |
| 1434 | p4-s16-recovery-buyer-reorgconf-fee0030b | FAIL | recovery buyer-only reorgconf: recovery noticed the orphaned spend and went back to waiting; never RELEASED meanwhile | {"states_seen": "SWEEP_CONFIRMED only, then RELEASED 11:34:23 and FINAL 11:34:38 (spend buried 236 blocks)", "orphaned_spend": "a6a0c5b74497b671b4bf6249ebd0537a1ca945d9660fed2247c2141852f9229d", "reorg_on_node_a": "11:29:33 (alternative blocks from 35946)", "spend_mined_again_at": 35976} |
| 1435 | p4-s16-payoutguard-fee0030b | FAIL | payout guard: run did not start | {"error": "MemoryError in the test's fee quote call"} |
| 1437 | p4-s16-mixedload-fee0030b | FAIL | mixed-rate load: run stopped before the trade | {"error": "MemoryError in the test's fee quote call (same harness bug as the payout guard run)"} |
| 1438 | p4-s16-recovery-buyer-reorgconf-fee0030c | FAIL | recovery buyer-only reorgconf: trade did not start | {"error": "arbitrator refused the taker's reserve tx: isDoubleSpend true (ArbitratorProcessReserveTx)"} |
| 1441 | p4-s16-payoutguard-fee0030c | FAIL | payout guard: trade did not start | {"error": "arbitrator refused the taker's reserve tx: isDoubleSpend true"} |
| 1442 | p4-s16-payoutguard-fee0030d | FAIL | payout guard: trade did not start | {"error": "deposit fee 615120000000 (weight 2796) exceeds the limit 50000000000 (2.0% of 6.65 VEY); trade stopped before any deposit was committed"} |
| 1443 | p4-s16-mixedload-fee0030c-stopped | FAIL | mixed-rate load: run stopped by the operator | {"stopped": "during priming, to reorder the queue"} |
| 1450 | p4-s16-mixedload-fee0030c | OBSERVED | mixed-rate load: quotes (tier chosen by the clearing rate) | {"seller": {"tier": 4, "rate_per_byte": 220000000, "clearing_rate": 18000000, "pool_weight": 2664652, "block_weight": 300000, "estimated_weight": 2800, "estimated_fee": 616000000000, "from_wallet_dry_run": true, "security_deposit": 991500000000, "deposit_amount": 7601500000000, "configured_limit": 5 |
| 1451 | p4-s16-mixedload-fee0030c | OBSERVED | mixed-rate load: trade under default limits | {"refused": "An error occurred at task: MaybeSendSignContractRequest\nException message: Cairnport: deposit fee 465520000000 (weight 2116) exceeds the limit 50000000000 (approval 581900000000, max 50000000000, 2.0% of trade amount 6610000000000). The trade was stopped before any deposit was committe |
| 1452 | p4-s16-mixedload-fee0030c | FAIL | mixed-rate load: test design (correction to the rows above) | {"pool_bytes": 2664652, "block_weight": 300000, "clearing_rate": 18000000, "tier": 4, "deposit_fee_quoted": {"seller": 616000000000, "buyer": 465520000000}, "cap": 50000000000} |
| 1461 | p4-s16-mixedload-fee0030d | FAIL | mixed-rate load: pool holds transactions at several fee rates | {"pool_bytes": 549417, "txs": 80, "rate_counts": {"tier1": 53, "tier2": 27}} |
| 1462 | p4-s16-mixedload-fee0030d | OBSERVED | mixed-rate load: quotes (tier chosen by the clearing rate) | {"seller": {"tier": 2, "rate_per_byte": 4400000, "clearing_rate": 1100000, "pool_weight": 549417, "block_weight": 300000, "estimated_weight": 2793, "estimated_fee": 12289200000, "from_wallet_dry_run": true, "security_deposit": 1003500000000, "deposit_amount": 7693500000000, "configured_limit": 50000 |
| 1465 | p4-s16-mixedload-fee0030d | OBSERVED | mixed-rate load: congestion raised for the payout (tiers 2-3, backlog growing) | {"rate_counts": {"tier3": 42, "tier2": 21}, "pool": 432694} |
| 1469 | p4-s16-mixedload-fee0030d | FAIL | mixed-rate load: the status gives the payout's real fee rate | {"status": "Awaiting confirmation: payout 927c96bc\u2026 pays 0 atomic units per weight unit (fee 9944000000). 93 pool transaction(s) with 638725 weight pay a higher rate ..."} |
| 1477 | p4-s16-mixedload-fee0031 | OBSERVED | mixed-rate load: quotes (tier chosen by the clearing rate) | {"seller": {"tier": 2, "rate_per_byte": 4400000, "clearing_rate": 1100000, "pool_weight": 556322, "block_weight": 300000, "estimated_weight": 2794, "estimated_fee": 12293600000, "from_wallet_dry_run": true, "security_deposit": 1006500000000, "deposit_amount": 7716500000000, "configured_limit": 50000 |
| 1499 | p4-s17-toolauth-fee0032 | FAIL | recovery tool: wallet-rpc refuses requests without its login (401), the login is not on the command line, its config file is deleted | {"raw": "wallet-rpc did not start\n"} |
| 1503 | p4-s17-toolauth-fee0032 | OBSERVED | recovery tool: login (cause of the FAIL row above) | {"error": "wallet-rpc did not start"} |
| 1546 | p4_s18_tamper_a | FAIL | cd-extra: tampered construction data: not signed | {"describe_before": {"recipients": [["MKZ75UhZLL9W", 1000000000000]], "fee": 1680800000, "unlock_time": 0, "change": 8998319200000, "payment_id": "", "extra": "0192e018ef6cc60c4f5b186edbbc289c28184df3f7c8e3421f2883884c8829a60802090100000000"}, "describe_tampered": {"recipients": [["MKZ75UhZLL9W", 10 |
| 1556 | p4_s18_tamper_b | FAIL | cd-extra: tampered construction data: not signed | {"describe_before": {"recipients": [["MKZ75UhZLL9W", 1000000000000]], "fee": 1680800000, "unlock_time": 0, "change": 8998319200000, "payment_id": "", "extra": "01be6cd075c8653b56a633e6acd42e00a1df54d848d57e9e3371a3073341dc6db702090100000000"}, "describe_tampered": {"recipients": [["MKZ75UhZLL9W", 10 |
| 1567 | p4_s18_tamper_c | FAIL | cd-extra: tampered construction data: not signed | {"describe_before": {"recipients": [["MKZ75UhZLL9W", 1000000000000]], "fee": 1678600000, "unlock_time": 0, "change": 8998321400000, "payment_id": "", "extra": "016f7b0713665e6538057254aa9f7edec4e177c4633499ca6e49c5d1f60262440e0209010000000000000000"}, "describe_tampered": {"recipients": [["MKZ75UhZL |
| 1578 | p4_s18_tamper_d | FAIL | cd-extra: tampered construction data: not signed | {"describe_before": {"recipients": [["MKZ75UhZLL9W", 1000000000000]], "fee": 1679700000, "unlock_time": 0, "change": 8998320300000, "payment_id": "", "extra": "01d23f6f6bfd5cce417f5de3543a1399238d3c3a7a34d36745d42978c7502c37070209010000000000000000"}, "describe_tampered": {"recipients": [["MKZ75UhZL |
| 1597 | p4-s19-restart-fee0033b | FAIL | accepted, response lost, restart, daemon forgot the spend: Haveno killed; the spend flushed from both pools (no daemon has it) | {"where": {"node_a": 39346, "node_b": 39346}} |
| 1602 | p4-s19-delayed-fee0033b | FAIL | accepted, response lost, spend visible only on another node: while invisible, Haveno retries the identical spend (failing), builds no replacement; node A sees the input unspent | {"state": "SWEEP_SENT", "candidates": {"1c7a4fbe59a701aa748dcd33df8f24e0f137f63ae5de2e616956dcc867ef55b6": ["bf32aba6989c6d9564742f370bdde41f61c58fc4dd1622260c47d730527b320c"]}, "node_a_key_image_status": 0, "where": {"node_a": "unknown", "node_b": 39425}, "node_b_height": 39442, "fork_height": 3942 |
| 1627 | p4-s17-depth-fail-fee0033b | FAIL | release depth after reorg (fail): not released at depth 6 < 40; back to SWEEP_SENT | {"state": "SWEEP_SENT", "depth": 6, "note": "spend depth is 6 at release time (reorg); not released; waiting for 40 confirmations again", "log": "Nov-19 21:47:08.555 [pool-4-thread-437] WARN  h.c.t.c.CairnportDepositRecovery: Cairnport recovery for A9XKTXMP: spend depth 6 below 40 at release time; n |
| 1639 | p4-s16-recovery-seller-reorg-fee0033b | FAIL | recovery seller-only reorg: TRAPPED recovery: loser and arbitrator signed a payout of the late deposit from the escrow to the loser | {"tool_output": {"export_loser": "copied xmr_trade_sstkhcrp_a7d1172c into the work directory (original untouched)\nescrow: 2-of-3 multisig\n{\"exported\": \"/tmp/rt-sstkhcrp/loser.info\", \"balance\": 1096500000000, \"unlocked_balance\": 1096500000000}\n", "export_arbitrator": "copied xmr_trade_sstk |
| 1681 | p4-s2-seller-final0033 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 1707 | p4-s1-final0033 | OBSERVED | alice guard record | {"payouts": [{"allocation": "buyer=MhMb3CHQ3oT4AKmXkVAnFbdZP9ZqtiZiacxSbAeqYKkjQngPFUqLrQwWHD1uimu4T3ByAexTVBCiAAPauuH8jnwrEbKgAGL:11500000000000;seller=Mf7Usb65EqDMBWKnh4BjE1BbqmtVZh9c42jN6DSivmtLQzowTDh28QfBeevShnqumkULPqdtFAJ76EZdzir1n9c2Tzqtp2d:1500000000000", "kind": "NORMAL", "role": "CREATED" |
| 1708 | p4-s1-final0033 | OBSERVED | bob guard record | {"payouts": [{"allocation": "buyer=MhMb3CHQ3oT4AKmXkVAnFbdZP9ZqtiZiacxSbAeqYKkjQngPFUqLrQwWHD1uimu4T3ByAexTVBCiAAPauuH8jnwrEbKgAGL:11500000000000;seller=Mf7Usb65EqDMBWKnh4BjE1BbqmtVZh9c42jN6DSivmtLQzowTDh28QfBeevShnqumkULPqdtFAJ76EZdzir1n9c2Tzqtp2d:1500000000000", "kind": "NORMAL", "role": "SIGNED", |
| 1709 | p4-s1-final0033 | OBSERVED | arbitrator guard record | {"payouts": [], "recoveryRequired": false, "settlementSuspended": false, "requiredConfirmations": 10} |
| 1752 | p4-s5-final0033 | OBSERVED | seller guard after restore | {"seq": 16, "nonceFresh": false, "nonceReason": "used to create a payout", "recoveryRequired": false, "recoveryReason": null, "events": ["2026-11-19T23:53:39.342756982Z initialised", "2026-11-19T23:53:53.286189317Z required deposit confirmations 10 = max(10, ceil(2 x 8099000000000 / 32314967500778)) |
| 1767 | p4-s6-final0033 | OBSERVED | trade phase after the reorg (Haveno phases are monotonic; guard blocks settlement) | {"state": "DEPOSIT_TXS_FINALIZED_IN_BLOCKCHAIN", "phase": "DEPOSITS_FINALIZED", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.45, "buyer_payout": 0.0, "seller_payout": 0.0} |
| 1773 | p4-s7-final0033 | OBSERVED | guard state while the daemon was unresponsive | {"bob": {"lastSubmit": null, "lastSubmitDetail": null, "payouts": [], "events": ["2026-11-20T00:10:11.555952869Z initialised", "2026-11-20T00:10:27.213822282Z required deposit confirmations 10 = max(10, ceil(2 x 8450000000000 / 32285765254643))"]}} |
| 1774 | p4-s7-final0033 | OBSERVED | seller confirm call result | {"rpc": "ok"} |
| 1778 | p4-s7-final0033 | OBSERVED | seller guard after settlement | {"lastSubmit": null, "lastSubmitDetail": null, "payouts": [{"kind": "NORMAL", "role": "CREATED", "status": "LIVE", "txHash": null}, {"kind": "NORMAL", "role": "CREATED", "status": "LIVE", "txHash": null}], "events": ["2026-11-20T00:10:11.555952869Z initialised", "2026-11-20T00:10:27.213822282Z requi |
| 1783 | p4-s7-final0033 | OBSERVED | seller confirm call result | "ok" |
| 1787 | p4-s7-final0033 | OBSERVED | seller confirm call result | "ok" |
| 1793 | p4-s8-final0033 | OBSERVED | seller confirm after normal cap restored | "Cairnport: cannot confirm payment received for SellerAsMakerTrade 84105423: recovery required, guard state does not match the external witness (local seq 11, last acknowledged 4, witness seq 5): restored from an old backup, or a copy on another host has moved on" |
| 1800 | p4-s8-final0033b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 1801 | p4-s8-final0033b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 1802 | p4-s8-final0033b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 1803 | p4-s8-final0033b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 1804 | p4-s8-final0033b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 1966 | p4-s11-final0033 | OBSERVED | listening sockets in the Haveno container not bound to loopback (Haveno P2P/API only) | ["0.0.0.0:2002", "0.0.0.0:10000", "0.0.0.0:9999", "0.0.0.0:9998", "0.0.0.0:6666", "0.0.0.0:4444", "127.0.0.11:38171", "0.0.0.0:5555"] |
| 1967 | p4-s11-final0033 | OBSERVED | residual risk: the Haveno daemon holds each login in its own JVM memory, and its uid can read the wallet files; host root is unrestricted | null |
| 2208 | p4-s11-final0033b | OBSERVED | listening sockets in the Haveno container not bound to loopback (Haveno P2P/API only) | ["0.0.0.0:2002", "0.0.0.0:10000", "0.0.0.0:9999", "0.0.0.0:9998", "0.0.0.0:6666", "0.0.0.0:4444", "127.0.0.11:38171", "0.0.0.0:5555"] |
| 2209 | p4-s11-final0033b | OBSERVED | residual risk: the Haveno daemon holds each login in its own JVM memory, and its uid can read the wallet files; host root is unrestricted | null |
| 2232 | p4-s15-quote-final0033 | FAIL | approval below the fee: take refused before any deposit is committed | {"error": "take failed: offer taken", "trade_exists": false} |
| 2235 | p4-s15-load-final0033 | OBSERVED | load: quote under load | {"tier": 4, "rate_per_byte": 220000000, "clearing_rate": 220000000, "pool_weight": 398421, "block_weight": 300000, "estimated_weight": 2116, "estimated_fee": 465520000000, "from_wallet_dry_run": true, "security_deposit": 1081500000000, "deposit_amount": 1081500000000, "configured_limit": 50000000000 |
| 2244 | p4-s15-load-final0033 | OBSERVED | load cooperative: fee breakdown | {"trade_amount_vey": 7.23, "buyer_security_deposit_agreed_vey": 1.0845, "buyer_security_deposit_in_escrow_vey": 1.0845, "seller_security_deposit_agreed_vey": 1.0845, "seller_security_deposit_in_escrow_vey": 1.0845, "maker_fee_vey": 0.010845, "taker_fee_vey": 0.03615, "deposit_tier": 4, "tier_rate_at |
| 2247 | p4-s15-load-final0033 | OBSERVED | load arbitrated: fee breakdown | {"trade_amount_vey": 7.27, "buyer_security_deposit_agreed_vey": 1.0905, "buyer_security_deposit_in_escrow_vey": 1.0905, "seller_security_deposit_agreed_vey": 1.0905, "seller_security_deposit_in_escrow_vey": 1.0905, "maker_fee_vey": 0.010905, "taker_fee_vey": 0.03635, "deposit_tier": 4, "tier_rate_at |
| 2250 | p4-s15-load-final0033 | OBSERVED | load restart: fee breakdown | {"trade_amount_vey": 7.29, "buyer_security_deposit_agreed_vey": 1.0935, "buyer_security_deposit_in_escrow_vey": 1.0935, "seller_security_deposit_agreed_vey": 1.0935, "seller_security_deposit_in_escrow_vey": 1.0935, "maker_fee_vey": 0.010935, "taker_fee_vey": 0.03645, "deposit_tier": 4, "tier_rate_at |
| 2259 | p4-s15-load-final0033 | OBSERVED | load: payouts confirmed while the top-tier load continued (15 min observed) | {"confirmed": {"cooperative": false, "arbitrated": false, "restart": false}, "payout_fee_vey": {"cooperative": 0.0097352, "arbitrated": 0.0097137, "restart": 0.0097094}, "generator_restarts": 0} |
| 2260 | p4-s15-load-final0033 | OBSERVED | load: blocks loaded during the run | {"blocks": 17, "loaded": 17, "sent": 2077, "errors": 0, "generator_restarts": 0} |
| 2268 | p4-s15-oneside-seller-final0033 | FAIL | oneside seller-only: buyer (alice)'s uncommitted deposit inputs released automatically (balance and reservations as before the trade; no close, no restart) | {"before": {"balance": 2526088924699988, "available": 2470259594033322, "reserved": 6001336200000}, "after": {"balance": 2526087242799988, "available": 2470257912133322, "reserved": 6001336200000}, "seconds_after_refund_unlocked": 905, "trade_state": "ARBITRATOR_PUBLISHED_DEPOSIT_TXS", "payout_state |
| 2269 | p4-s15-oneside-seller-final0033 | FAIL | oneside seller-only: release logged by Haveno (0028) | {"log_lines": "0"} |
| 2270 | p4-s15-oneside-seller-final0033 | FAIL | oneside seller-only: released funds are spendable (available balance covers the released deposit) | {"available_before": 2470259594033322, "available_after": 2470257912133322} |
| 2275 | p4-s15-oneside-buyer-final0033 | FAIL | oneside buyer-only: seller (bob)'s uncommitted deposit inputs released automatically (balance and reservations as before the trade; no close, no restart) | {"before": {"balance": 572206509900000, "available": 572206509900000, "reserved": 46185234900000}, "after": {"balance": 572204832400000, "available": 572204832400000, "reserved": 46185234900000}, "seconds_after_refund_unlocked": 902, "trade_state": "ARBITRATOR_PUBLISHED_DEPOSIT_TXS", "payout_state": |
| 2276 | p4-s15-oneside-buyer-final0033 | FAIL | oneside buyer-only: release logged by Haveno (0028) | {"log_lines": "0"} |
| 2277 | p4-s15-oneside-buyer-final0033 | FAIL | oneside buyer-only: released funds are spendable (available balance covers the released deposit) | {"available_before": 572206509900000, "available_after": 572204832400000} |
| 2278 | p4-s15-small-final0033 | FAIL | small 0.1: trade taken | "An error occurred at task: MaybeSendSignContractRequest\nException message: Cairnport: deposit fee 2329800000 (weight 2118) exceeds the limit 2000000000 (approval 2000000000, max 50000000000, 2.0% of trade amount 100000000000). The trade was stopped before any deposit was committed; re-quote and ap |
| 2279 | p4-s15-small-final0033 | OBSERVED | small 0.26: fee breakdown | {"trade_amount_vey": 0.26, "buyer_security_deposit_agreed_vey": 0.1, "buyer_security_deposit_in_escrow_vey": 0.1, "seller_security_deposit_agreed_vey": 0.1, "seller_security_deposit_in_escrow_vey": 0.1, "maker_fee_vey": 0.00039, "taker_fee_vey": 0.0013, "deposit_tier": 1, "tier_rate_atomic_per_byte" |
| 2283 | p4-s15-small-final0033 | OBSERVED | small 0.26: measured costs | {"amount_vey": 0.26, "maker_fee": 0.00039, "taker_fee": 0.0013, "buyer_deposit_fee": 0.0023298, "seller_deposit_fee": 0.0023287, "payout_fee": 0.0024915, "miner_fees_vey": 0.00715, "miner_fees_pct": 2.75, "all_fees_pct": 3.4, "security_deposits_vey": [0.1, 0.1]} |
| 2284 | p4-s15-small-final0033 | OBSERVED | small 0.51: fee breakdown | {"trade_amount_vey": 0.51, "buyer_security_deposit_agreed_vey": 0.1, "buyer_security_deposit_in_escrow_vey": 0.1, "seller_security_deposit_agreed_vey": 0.1, "seller_security_deposit_in_escrow_vey": 0.1, "maker_fee_vey": 0.000765, "taker_fee_vey": 0.00255, "deposit_tier": 1, "tier_rate_atomic_per_byt |
| 2288 | p4-s15-small-final0033 | OBSERVED | small 0.51: measured costs | {"amount_vey": 0.51, "maker_fee": 0.000765, "taker_fee": 0.00255, "buyer_deposit_fee": 0.0023298, "seller_deposit_fee": 0.0023265, "payout_fee": 0.0024882, "miner_fees_vey": 0.0071445, "miner_fees_pct": 1.401, "all_fees_pct": 2.051, "security_deposits_vey": [0.1, 0.1]} |
| 2289 | p4-s15-small-final0033 | OBSERVED | small 1.01: fee breakdown | {"trade_amount_vey": 1.01, "buyer_security_deposit_agreed_vey": 0.1515, "buyer_security_deposit_in_escrow_vey": 0.1515, "seller_security_deposit_agreed_vey": 0.1515, "seller_security_deposit_in_escrow_vey": 0.1515, "maker_fee_vey": 0.001515, "taker_fee_vey": 0.00505, "deposit_tier": 1, "tier_rate_at |
| 2293 | p4-s15-small-final0033 | OBSERVED | small 1.01: measured costs | {"amount_vey": 1.01, "maker_fee": 0.001515, "taker_fee": 0.00505, "buyer_deposit_fee": 0.0023287, "seller_deposit_fee": 0.0023265, "payout_fee": 0.0024915, "miner_fees_vey": 0.0071467, "miner_fees_pct": 0.708, "all_fees_pct": 1.358, "security_deposits_vey": [0.1515, 0.1515]} |
| 2294 | p4-s15-small-final0033 | OBSERVED | small 2.01: fee breakdown | {"trade_amount_vey": 2.01, "buyer_security_deposit_agreed_vey": 0.3015, "buyer_security_deposit_in_escrow_vey": 0.3015, "seller_security_deposit_agreed_vey": 0.3015, "seller_security_deposit_in_escrow_vey": 0.3015, "maker_fee_vey": 0.003015, "taker_fee_vey": 0.01005, "deposit_tier": 1, "tier_rate_at |
| 2298 | p4-s15-small-final0033 | OBSERVED | small 2.01: measured costs | {"amount_vey": 2.01, "maker_fee": 0.003015, "taker_fee": 0.01005, "buyer_deposit_fee": 0.0030756, "seller_deposit_fee": 0.0023298, "payout_fee": 0.0024904, "miner_fees_vey": 0.0078958, "miner_fees_pct": 0.393, "all_fees_pct": 1.043, "security_deposits_vey": [0.3015, 0.3015]} |
| 2299 | p4-s15-small-final0033 | OBSERVED | small 5.01: fee breakdown | {"trade_amount_vey": 5.01, "buyer_security_deposit_agreed_vey": 0.7515, "buyer_security_deposit_in_escrow_vey": 0.7515, "seller_security_deposit_agreed_vey": 0.7515, "seller_security_deposit_in_escrow_vey": 0.7515, "maker_fee_vey": 0.007515, "taker_fee_vey": 0.02505, "deposit_tier": 1, "tier_rate_at |
| 2303 | p4-s15-small-final0033 | OBSERVED | small 5.01: measured costs | {"amount_vey": 5.01, "maker_fee": 0.007515, "taker_fee": 0.02505, "buyer_deposit_fee": 0.0023287, "seller_deposit_fee": 0.0023265, "payout_fee": 0.0024937, "miner_fees_vey": 0.0071489, "miner_fees_pct": 0.143, "all_fees_pct": 0.793, "security_deposits_vey": [0.7515, 0.7515]} |
| 2304 | p4-s15-small-final0033 | OBSERVED | small: cost table | [{"amount_vey": 0.26, "maker_fee": 0.00039, "taker_fee": 0.0013, "buyer_deposit_fee": 0.0023298, "seller_deposit_fee": 0.0023287, "payout_fee": 0.0024915, "miner_fees_vey": 0.00715, "miner_fees_pct": 2.75, "all_fees_pct": 3.4, "security_deposits_vey": [0.1, 0.1]}, {"amount_vey": 0.51, "maker_fee": 0 |
| 2336 | p4-s16-recovery-seller-spend-final0033 | FAIL | recovery seller-only spend: disposable wallet received, confirmed and unlocked every recovered output | {"rows": [{"tx": "208dab4bc2eb315ecbd33b9091b362b3c8b794f02e6c88735f48e411dca6f485", "sent": 40123158100000, "received": 40123158100000, "confirmations": 24, "unlocked": true}, {"tx": "50bb41278b2be2f6243cfb5e647a1d002b1531d23af26c0f92239641f58da347", "sent": 502084100000, "received": null, "confirm |
| 2388 | p4-s16-mixedload-final0033c | OBSERVED | mixed-rate load: quotes (tier chosen by the clearing rate) | {"seller": {"tier": 2, "rate_per_byte": 4300000, "clearing_rate": 1100000, "pool_weight": 645621, "block_weight": 300000, "estimated_weight": 2797, "estimated_fee": 12027100000, "from_wallet_dry_run": true, "security_deposit": 1231500000000, "deposit_amount": 9441500000000, "configured_limit": 50000 |
| 2453 | p4-s19-restart-final0033 | FAIL | accepted, response lost, restart, daemon forgot the spend: after the lost response the spend stays recorded (SWEEP_SENT, signed hex saved), the error is noted, no replacement | {"state": "SWEEP_SENT", "spend": "4a716a931bda9e4f6229813de148146940050b13dce7fe1a2200da596e02cb5b", "signed_saved": true, "note": "spend 4a716a931bda9e4f6229813de148146940050b13dce7fe1a2200da596e02cb5b not confirmed (in the pool); waiting for 10 confirmations", "where": {"node_a": "pool", "node_b": |
| 2488 | p4-s15-quote-final0033b | OBSERVED | no load: fee breakdown | {"trade_amount_vey": 7.99, "buyer_security_deposit_agreed_vey": 1.1985, "buyer_security_deposit_in_escrow_vey": 1.1985, "seller_security_deposit_agreed_vey": 1.1985, "seller_security_deposit_in_escrow_vey": 1.1985, "maker_fee_vey": 0.011985, "taker_fee_vey": 0.03995, "deposit_tier": 1, "tier_rate_at |
| 2518 | p4-s16-recovery-seller-spend-final0033b | FAIL | recovery seller-only spend: disposable wallet received, confirmed and unlocked every recovered output | {"rows": [{"tx": "65b1b8f894efede0b707dcaaa5394c3b9b97066851f1c05ea8348b166f313bd1", "sent": 21688824466666, "received": 21688824466666, "confirmations": 15, "unlocked": true}, {"tx": "d9ca8d9c5d6e91c3a800dd4069b2a3d3fd16a00de4b0071c9d9bf6dac836a107", "sent": 6573750400000, "received": null, "confir |
| 2541 | p4-s8-final0033c | OBSERVED | seller confirm after normal cap restored | "Cairnport: cannot confirm payment received for SellerAsMakerTrade WMBAGPI: recovery required, guard state does not match the external witness (local seq 11, last acknowledged 4, witness seq 5): restored from an old backup, or a copy on another host has moved on" |
| 2551 | p4-s14-final0033 | OBSERVED | alice guard after the reorg | {"suspended": false, "recovery": false, "events": []} |
| 2552 | p4-s14-final0033 | OBSERVED | bob guard after the reorg | {"suspended": false, "recovery": false, "events": []} |
| 2595 | p4-s8-final0033d | OBSERVED | seller confirm after normal cap restored | "Cairnport: cannot confirm payment received for SellerAsMakerTrade fnYvAOkm: recovery required, guard state does not match the external witness (local seq 11, last acknowledged 4, witness seq 5): restored from an old backup, or a copy on another host has moved on" |
| 2609 | p4-s20-unreachable-repro0033 | FAIL | seller guard after restart: no recovery required | {"seq": 11, "witnessAcked": 4, "recoveryReason": "guard state does not match the external witness (local seq 9, last acknowledged 4, witness seq 5): restored from an old backup, or a copy on another host has moved on", "events": ["2026-11-20T12:33:08.717843474Z external witness unreachable on write: |
| 2633 | p4-s20-unreachable-fix0034c | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 2634 | p4-s20-unreachable-fix0034c | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 2635 | p4-s20-unreachable-fix0034c | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 2636 | p4-s20-unreachable-fix0034c | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 2637 | p4-s20-unreachable-fix0034c | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 2726 | p4-consolidate-fix0034c | FAIL | main wallet consolidated into large outputs (bob) | {"node": "bob", "available_outputs_before": 114, "available_outputs_after": 117, "sweep_txs": 1, "balance": 393.70529255, "fees": 0.0024112} |
| 2767 | p4-s8ac-fix0034cb | OBSERVED | traffic running before trade | {"sent": 518, "blocks": [{"h": 60423, "weight": 597855, "txs": 87, "pool_bytes": 700664, "fee_est": [1100000, 4200000, 17000000, 210000000], "sent": 450, "errors": 0, "last_error": null}]} |
| 2771 | p4-consolidate-fix0034cc | FAIL | main wallet consolidated into large outputs (bob) | {"node": "bob", "available_outputs_before": 6, "available_outputs_after": 6, "sweep_txs": 1, "balance": 684.65940105, "fees": 0.0046508} |
| 2777 | p4-s8ac-fix0034cc | OBSERVED | traffic running before trade | {"sent": 512, "blocks": [{"h": 60537, "weight": 597847, "txs": 87, "pool_bytes": 700662, "fee_est": [1100000, 4200000, 17000000, 210000000], "sent": 450, "errors": 0, "last_error": null}]} |
| 2781 | p4-s8c-fix0034c | OBSERVED | traffic running after the trade was agreed | {"sent": 510, "blocks": [{"h": 60590, "weight": 508569, "txs": 74, "pool_bytes": 20602, "fee_est": [1100000, 4200000, 17000000, 210000000], "sent": 251, "errors": 0, "last_error": null}, {"h": 60595, "weight": 246, "txs": 0, "pool_bytes": 6869, "fee_est": [1100000, 4200000, 17000000, 210000000], "se |
| 2799 | p4-s13-t0035 | FAIL | alice reads her own (missing) record; the 404 answer is authenticated | {"status": "404", "mac_ok": false} |
| 2800 | p4-s13-t0035 | FAIL | alice writes her own record; answer authenticated | {"status": "200", "mac_ok": false} |
| 2806 | p4-s13-t0035 | FAIL | a write that drops a payout record is refused (append-only) | ["409", ""] |
| 2833 | p4_s18_tamper_t0035 | FAIL | cd-sources: tampered construction data: not signed | {"describe_before": {"recipients": [["MKZ75UhZLL9W", 1000000000000]], "fee": 1677500000, "unlock_time": 0, "change": 8998322500000, "payment_id": "", "extra": "01bada48ebdd9a1f8683a18c9b102295185d0ac199e9c7389f9d1ef797fb0890b60209010000000000000000"}, "describe_tampered": {"error": "describe_transfe |
| 2859 | p4-s1-final0036 | OBSERVED | alice guard record | {"payouts": [{"allocation": "buyer=McUhjizEHadZgTHcvaWms7eug8Q1JCgwDWdaRHkUCH9LXTKnAMven6Z3eoF6CLS1WuWoktWr9J2R2YaeScVjvNo2JZaa9HR:11500000000000;seller=MhSYKnNAY4nUZQDESZE1hyUNLtvyoAaCn54zkkGSWc6iUK1MqUR9rZZLZjiqwUvzKMfA5mVzTnrqKT5qL3BRsPoTKC3j9gh:1500000000000", "kind": "NORMAL", "role": "CREATED" |
| 2860 | p4-s1-final0036 | OBSERVED | bob guard record | {"payouts": [{"allocation": "buyer=McUhjizEHadZgTHcvaWms7eug8Q1JCgwDWdaRHkUCH9LXTKnAMven6Z3eoF6CLS1WuWoktWr9J2R2YaeScVjvNo2JZaa9HR:11500000000000;seller=MhSYKnNAY4nUZQDESZE1hyUNLtvyoAaCn54zkkGSWc6iUK1MqUR9rZZLZjiqwUvzKMfA5mVzTnrqKT5qL3BRsPoTKC3j9gh:1500000000000", "kind": "NORMAL", "role": "SIGNED", |
| 2861 | p4-s1-final0036 | OBSERVED | arbitrator guard record | {"payouts": [], "recoveryRequired": false, "settlementSuspended": false, "requiredConfirmations": 10} |
| 2904 | p4-s5-final0036 | OBSERVED | seller guard after restore | {"seq": 16, "nonceFresh": false, "nonceReason": "used to create a payout", "recoveryRequired": false, "recoveryReason": null, "events": ["2026-11-20T23:07:50.449934714Z initialised", "2026-11-20T23:08:04.504532380Z required deposit confirmations 10 = max(10, ceil(2 x 8099000000000 / 31316309986122)) |
| 2919 | p4-s6-final0036 | OBSERVED | trade phase after the reorg (Haveno phases are monotonic; guard blocks settlement) | {"state": "DEPOSIT_TXS_UNLOCKED_IN_BLOCKCHAIN", "phase": "DEPOSITS_UNLOCKED", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": true, "is_payout_published": false, "amount": 6.45, "buyer_payout": 0.0, "seller_payout": 0.0} |
| 2925 | p4-s7-final0036 | OBSERVED | guard state while the daemon was unresponsive | {"bob": {"lastSubmit": null, "lastSubmitDetail": null, "payouts": [], "events": ["2026-11-20T23:25:01.696614249Z initialised", "2026-11-20T23:25:14.748978280Z required deposit confirmations 10 = max(10, ceil(2 x 8450000000000 / 31291889460861))"]}} |
| 2926 | p4-s7-final0036 | OBSERVED | seller confirm call result | {"rpc": "ok"} |
| 2930 | p4-s7-final0036 | OBSERVED | seller guard after settlement | {"lastSubmit": null, "lastSubmitDetail": null, "payouts": [{"kind": "NORMAL", "role": "CREATED", "status": "LIVE", "txHash": null}, {"kind": "NORMAL", "role": "CREATED", "status": "LIVE", "txHash": null}], "events": ["2026-11-20T23:25:01.696614249Z initialised", "2026-11-20T23:25:14.748978280Z requi |
| 2935 | p4-s7-final0036 | OBSERVED | seller confirm call result | "ok" |
| 2939 | p4-s7-final0036 | OBSERVED | seller confirm call result | "ok" |
| 2947 | p4-s8-final0036 | OBSERVED | traffic running before trade | {"sent": 559, "blocks": [{"h": 62295, "weight": 597879, "txs": 87, "pool_bytes": 103042, "fee_est": [1100000, 4200000, 17000000, 210000000], "sent": 450, "errors": 0, "last_error": null}]} |
| 3532 | p4-s11-final0036 | OBSERVED | listening sockets in the Haveno container not bound to loopback (Haveno P2P/API only) | ["0.0.0.0:5555", "0.0.0.0:4444", "0.0.0.0:6666", "0.0.0.0:9998", "0.0.0.0:9999", "0.0.0.0:10000", "0.0.0.0:2002", "127.0.0.11:45171"] |
| 3533 | p4-s11-final0036 | OBSERVED | residual risk: the Haveno daemon holds each login in its own JVM memory, and its uid can read the wallet files; host root is unrestricted | null |
| 3566 | p4-s15-quote-final0036 | OBSERVED | no load: fee breakdown | {"trade_amount_vey": 6.91, "buyer_security_deposit_agreed_vey": 1.0365, "buyer_security_deposit_in_escrow_vey": 1.0365, "seller_security_deposit_agreed_vey": 1.0365, "seller_security_deposit_in_escrow_vey": 1.0365, "maker_fee_vey": 0.010365, "taker_fee_vey": 0.03455, "deposit_tier": 1, "tier_rate_at |
| 3570 | p4-s15-load-final0036 | OBSERVED | load: quote under load | {"tier": 4, "rate_per_byte": 210000000, "clearing_rate": 210000000, "pool_weight": 467110, "block_weight": 300000, "estimated_weight": 2118, "estimated_fee": 444780000000, "from_wallet_dry_run": true, "security_deposit": 1081500000000, "deposit_amount": 1081500000000, "configured_limit": 50000000000 |
| 3579 | p4-s15-load-final0036 | OBSERVED | load cooperative: fee breakdown | {"trade_amount_vey": 7.23, "buyer_security_deposit_agreed_vey": 1.0845, "buyer_security_deposit_in_escrow_vey": 1.0845, "seller_security_deposit_agreed_vey": 1.0845, "seller_security_deposit_in_escrow_vey": 1.0845, "maker_fee_vey": 0.010845, "taker_fee_vey": 0.03615, "deposit_tier": 4, "tier_rate_at |
| 3582 | p4-s15-load-final0036 | OBSERVED | load arbitrated: fee breakdown | {"trade_amount_vey": 7.27, "buyer_security_deposit_agreed_vey": 1.0905, "buyer_security_deposit_in_escrow_vey": 1.0905, "seller_security_deposit_agreed_vey": 1.0905, "seller_security_deposit_in_escrow_vey": 1.0905, "maker_fee_vey": 0.010905, "taker_fee_vey": 0.03635, "deposit_tier": 4, "tier_rate_at |
| 3585 | p4-s15-load-final0036 | OBSERVED | load restart: fee breakdown | {"trade_amount_vey": 7.29, "buyer_security_deposit_agreed_vey": 1.0935, "buyer_security_deposit_in_escrow_vey": 1.0935, "seller_security_deposit_agreed_vey": 1.0935, "seller_security_deposit_in_escrow_vey": 1.0935, "maker_fee_vey": 0.010935, "taker_fee_vey": 0.03645, "deposit_tier": 4, "tier_rate_at |
| 3594 | p4-s15-load-final0036 | OBSERVED | load: payouts confirmed while the top-tier load continued (15 min observed) | {"confirmed": {"cooperative": false, "arbitrated": false, "restart": false}, "payout_fee_vey": {"cooperative": 0.0095046, "arbitrated": 0.009492, "restart": 0.0094878}, "generator_restarts": 0} |
| 3595 | p4-s15-load-final0036 | OBSERVED | load: blocks loaded during the run | {"blocks": 15, "loaded": 15, "sent": 2050, "errors": 0, "generator_restarts": 0} |
| 3611 | p4-s15-small-final0036 | FAIL | small 0.1: trade taken | "An error occurred at task: MaybeSendSignContractRequest\nException message: Cairnport: deposit fee 2328700000 (weight 2117) exceeds the limit 2000000000 (approval 2000000000, max 50000000000, 2.0% of trade amount 100000000000). The trade was stopped before any deposit was committed; re-quote and ap |
| 3612 | p4-s15-small-final0036 | OBSERVED | small 0.26: fee breakdown | {"trade_amount_vey": 0.26, "buyer_security_deposit_agreed_vey": 0.1, "buyer_security_deposit_in_escrow_vey": 0.1, "seller_security_deposit_agreed_vey": 0.1, "seller_security_deposit_in_escrow_vey": 0.1, "maker_fee_vey": 0.00039, "taker_fee_vey": 0.0013, "deposit_tier": 1, "tier_rate_atomic_per_byte" |
| 3616 | p4-s15-small-final0036 | OBSERVED | small 0.26: measured costs | {"amount_vey": 0.26, "maker_fee": 0.00039, "taker_fee": 0.0013, "buyer_deposit_fee": 0.0023287, "seller_deposit_fee": 0.0023287, "payout_fee": 0.0024893, "miner_fees_vey": 0.0071467, "miner_fees_pct": 2.749, "all_fees_pct": 3.399, "security_deposits_vey": [0.1, 0.1]} |
| 3617 | p4-s15-small-final0036 | OBSERVED | small 0.51: fee breakdown | {"trade_amount_vey": 0.51, "buyer_security_deposit_agreed_vey": 0.1, "buyer_security_deposit_in_escrow_vey": 0.1, "seller_security_deposit_agreed_vey": 0.1, "seller_security_deposit_in_escrow_vey": 0.1, "maker_fee_vey": 0.000765, "taker_fee_vey": 0.00255, "deposit_tier": 1, "tier_rate_atomic_per_byt |
| 3621 | p4-s15-small-final0036 | OBSERVED | small 0.51: measured costs | {"amount_vey": 0.51, "maker_fee": 0.000765, "taker_fee": 0.00255, "buyer_deposit_fee": 0.0023265, "seller_deposit_fee": 0.0023254, "payout_fee": 0.0024838, "miner_fees_vey": 0.0071357, "miner_fees_pct": 1.399, "all_fees_pct": 2.049, "security_deposits_vey": [0.1, 0.1]} |
| 3622 | p4-s15-small-final0036 | OBSERVED | small 1.01: fee breakdown | {"trade_amount_vey": 1.01, "buyer_security_deposit_agreed_vey": 0.1515, "buyer_security_deposit_in_escrow_vey": 0.1515, "seller_security_deposit_agreed_vey": 0.1515, "seller_security_deposit_in_escrow_vey": 0.1515, "maker_fee_vey": 0.001515, "taker_fee_vey": 0.00505, "deposit_tier": 1, "tier_rate_at |
| 3626 | p4-s15-small-final0036 | OBSERVED | small 1.01: measured costs | {"amount_vey": 1.01, "maker_fee": 0.001515, "taker_fee": 0.00505, "buyer_deposit_fee": 0.0023287, "seller_deposit_fee": 0.0023276, "payout_fee": 0.0024915, "miner_fees_vey": 0.0071478, "miner_fees_pct": 0.708, "all_fees_pct": 1.358, "security_deposits_vey": [0.1515, 0.1515]} |
| 3627 | p4-s15-small-final0036 | OBSERVED | small 2.01: fee breakdown | {"trade_amount_vey": 2.01, "buyer_security_deposit_agreed_vey": 0.3015, "buyer_security_deposit_in_escrow_vey": 0.3015, "seller_security_deposit_agreed_vey": 0.3015, "seller_security_deposit_in_escrow_vey": 0.3015, "maker_fee_vey": 0.003015, "taker_fee_vey": 0.01005, "deposit_tier": 1, "tier_rate_at |
| 3631 | p4-s15-small-final0036 | OBSERVED | small 2.01: measured costs | {"amount_vey": 2.01, "maker_fee": 0.003015, "taker_fee": 0.01005, "buyer_deposit_fee": 0.0023287, "seller_deposit_fee": 0.0030734, "payout_fee": 0.0024882, "miner_fees_vey": 0.0078903, "miner_fees_pct": 0.393, "all_fees_pct": 1.043, "security_deposits_vey": [0.3015, 0.3015]} |
| 3632 | p4-s15-small-final0036 | OBSERVED | small 5.01: fee breakdown | {"trade_amount_vey": 5.01, "buyer_security_deposit_agreed_vey": 0.7515, "buyer_security_deposit_in_escrow_vey": 0.7515, "seller_security_deposit_agreed_vey": 0.7515, "seller_security_deposit_in_escrow_vey": 0.7515, "maker_fee_vey": 0.007515, "taker_fee_vey": 0.02505, "deposit_tier": 1, "tier_rate_at |
| 3636 | p4-s15-small-final0036 | OBSERVED | small 5.01: measured costs | {"amount_vey": 5.01, "maker_fee": 0.007515, "taker_fee": 0.02505, "buyer_deposit_fee": 0.0023265, "seller_deposit_fee": 0.0030679, "payout_fee": 0.002486, "miner_fees_vey": 0.0078804, "miner_fees_pct": 0.157, "all_fees_pct": 0.807, "security_deposits_vey": [0.7515, 0.7515]} |
| 3637 | p4-s15-small-final0036 | OBSERVED | small: cost table | [{"amount_vey": 0.26, "maker_fee": 0.00039, "taker_fee": 0.0013, "buyer_deposit_fee": 0.0023287, "seller_deposit_fee": 0.0023287, "payout_fee": 0.0024893, "miner_fees_vey": 0.0071467, "miner_fees_pct": 2.749, "all_fees_pct": 3.399, "security_deposits_vey": [0.1, 0.1]}, {"amount_vey": 0.51, "maker_fe |
| 3656 | p4-s15-approval-final0036 | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 3657 | p4-s15-approval-final0036 | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 3658 | p4-s15-approval-final0036 | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 3659 | p4-s15-approval-final0036 | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 3660 | p4-s15-approval-final0036 | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 3661 | p4-s15-approval-final0036 | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 3662 | p4-s15-approval-final0036 | OBSERVED | approval test: take retried after a transient answer | "offer taken" |
| 3670 | p4-s15-payoutevict-final0036 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3671 | p4-s15-payoutevict-final0036 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3672 | p4-s15-payoutevict-final0036 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3673 | p4-s15-payoutevict-final0036 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3674 | p4-s15-payoutevict-final0036 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3717 | p4-s16-mixedload-final0036 | OBSERVED | mixed-rate load: quotes (tier chosen by the clearing rate) | {"seller": {"tier": 2, "rate_per_byte": 4200000, "clearing_rate": 1100000, "pool_weight": 590666, "block_weight": 300000, "estimated_weight": 2114, "estimated_fee": 8878800000, "from_wallet_dry_run": true, "security_deposit": 1540500000000, "deposit_amount": 11810500000000, "configured_limit": 50000 |
| 3718 | p4-s16-mixedload-final0036 | OBSERVED | mixed-rate load: trade under default limits | {"refused": "Your peer had a problem processing your message. Please ensure you and your peer are running the latest version and try again.\n\nError details:\nAn error occurred at task: ArbitratorProcessReserveTx\nException message: Error processing reserve tx from taker localhost:5555, offerId=jCAC |
| 3721 | p4-s17-halt-final0036 | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3822 | p4-s20-makerpolicy-final0036 | FAIL | maker without the witness setting: offer not republished, take refused, no trade on the maker | {"witness_opt": "", "log": "", "take_error": "offer with id '1bYlo2-ca23fa03-8707-41a5-872e-d20227dfe4a4-1130' not found", "taken_trade": null, "maker_has_trade": false} |
| 3859 | p4-s15-small-final0036b | EXPECTED_REFUSAL | small 0.1: deposit fee over the 2% limit: refused before any deposit (minimum trade size) | "An error occurred at task: MaybeSendSignContractRequest\nException message: Cairnport: deposit fee 2325400000 (weight 2114) exceeds the limit 2000000000 (approval 2000000000, max 50000000000, 2.0% of trade amount 100000000000). The trade was stopped before any deposit was committed; re-quote and ap |
| 3864 | p4-s15-small-final0036c | EXPECTED_REFUSAL | small 0.1: deposit fee over the 2% limit: refused before any deposit (minimum trade size) | "An error occurred at task: MaybeSendSignContractRequest\nException message: Cairnport: deposit fee 2329800000 (weight 2118) exceeds the limit 2000000000 (approval 2000000000, max 50000000000, 2.0% of trade amount 100000000000). The trade was stopped before any deposit was committed; re-quote and ap |
| 3865 | p4-s15-small-final0036c | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3866 | p4-s15-small-final0036c | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3867 | p4-s15-small-final0036c | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3868 | p4-s15-small-final0036c | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3869 | p4-s15-small-final0036c | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3870 | p4-s15-small-final0036c | FAIL | small 0.26: trade taken | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3871 | p4-s15-small-final0036c | OBSERVED | small 0.51: fee breakdown | {"trade_amount_vey": 0.51, "buyer_security_deposit_agreed_vey": 0.1, "buyer_security_deposit_in_escrow_vey": 0.1, "seller_security_deposit_agreed_vey": 0.1, "seller_security_deposit_in_escrow_vey": 0.1, "maker_fee_vey": 0.000765, "taker_fee_vey": 0.00255, "deposit_tier": 1, "tier_rate_atomic_per_byt |
| 3875 | p4-s15-small-final0036c | OBSERVED | small 0.51: measured costs | {"amount_vey": 0.51, "maker_fee": 0.000765, "taker_fee": 0.00255, "buyer_deposit_fee": 0.0023298, "seller_deposit_fee": 0.0023254, "payout_fee": 0.0024827, "miner_fees_vey": 0.0071379, "miner_fees_pct": 1.4, "all_fees_pct": 2.05, "security_deposits_vey": [0.1, 0.1]} |
| 3876 | p4-s15-small-final0036c | OBSERVED | small 1.01: fee breakdown | {"trade_amount_vey": 1.01, "buyer_security_deposit_agreed_vey": 0.1515, "buyer_security_deposit_in_escrow_vey": 0.1515, "seller_security_deposit_agreed_vey": 0.1515, "seller_security_deposit_in_escrow_vey": 0.1515, "maker_fee_vey": 0.001515, "taker_fee_vey": 0.00505, "deposit_tier": 1, "tier_rate_at |
| 3880 | p4-s15-small-final0036c | OBSERVED | small 1.01: measured costs | {"amount_vey": 1.01, "maker_fee": 0.001515, "taker_fee": 0.00505, "buyer_deposit_fee": 0.0023254, "seller_deposit_fee": 0.0023265, "payout_fee": 0.0024838, "miner_fees_vey": 0.0071357, "miner_fees_pct": 0.707, "all_fees_pct": 1.357, "security_deposits_vey": [0.1515, 0.1515]} |
| 3881 | p4-s15-small-final0036c | OBSERVED | small 2.01: fee breakdown | {"trade_amount_vey": 2.01, "buyer_security_deposit_agreed_vey": 0.3015, "buyer_security_deposit_in_escrow_vey": 0.3015, "seller_security_deposit_agreed_vey": 0.3015, "seller_security_deposit_in_escrow_vey": 0.3015, "maker_fee_vey": 0.003015, "taker_fee_vey": 0.01005, "deposit_tier": 1, "tier_rate_at |
| 3885 | p4-s15-small-final0036c | OBSERVED | small 2.01: measured costs | {"amount_vey": 2.01, "maker_fee": 0.003015, "taker_fee": 0.01005, "buyer_deposit_fee": 0.0023265, "seller_deposit_fee": 0.0023254, "payout_fee": 0.002486, "miner_fees_vey": 0.0071379, "miner_fees_pct": 0.355, "all_fees_pct": 1.005, "security_deposits_vey": [0.3015, 0.3015]} |
| 3886 | p4-s15-small-final0036c | OBSERVED | small 5.01: fee breakdown | {"trade_amount_vey": 5.01, "buyer_security_deposit_agreed_vey": 0.7515, "buyer_security_deposit_in_escrow_vey": 0.7515, "seller_security_deposit_agreed_vey": 0.7515, "seller_security_deposit_in_escrow_vey": 0.7515, "maker_fee_vey": 0.007515, "taker_fee_vey": 0.02505, "deposit_tier": 1, "tier_rate_at |
| 3890 | p4-s15-small-final0036c | OBSERVED | small 5.01: measured costs | {"amount_vey": 5.01, "maker_fee": 0.007515, "taker_fee": 0.02505, "buyer_deposit_fee": 0.0023287, "seller_deposit_fee": 0.0023309, "payout_fee": 0.002486, "miner_fees_vey": 0.0071456, "miner_fees_pct": 0.143, "all_fees_pct": 0.793, "security_deposits_vey": [0.7515, 0.7515]} |
| 3891 | p4-s15-small-final0036c | OBSERVED | small: cost table | [{"amount_vey": 0.51, "maker_fee": 0.000765, "taker_fee": 0.00255, "buyer_deposit_fee": 0.0023298, "seller_deposit_fee": 0.0023254, "payout_fee": 0.0024827, "miner_fees_vey": 0.0071379, "miner_fees_pct": 1.4, "all_fees_pct": 2.05, "security_deposits_vey": [0.1, 0.1]}, {"amount_vey": 1.01, "maker_fee |
| 3894 | p4-s15-payoutevict-final0036b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3895 | p4-s15-payoutevict-final0036b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3896 | p4-s15-payoutevict-final0036b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3897 | p4-s15-payoutevict-final0036b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3898 | p4-s15-payoutevict-final0036b | OBSERVED | take offer retried: maker reported offer temporarily unavailable | "This offer is temporarily unavailable for the selected amount. Please choose a different amount or try again later." |
| 3909 | p4-s16-mixedload-final0036b | OBSERVED | mixed-rate load: quotes (tier chosen by the clearing rate) | {"seller": {"tier": 2, "rate_per_byte": 4100000, "clearing_rate": 1100000, "pool_weight": 535718, "block_weight": 300000, "estimated_weight": 2795, "estimated_fee": 11459500000, "from_wallet_dry_run": true, "security_deposit": 1630500000000, "deposit_amount": 12500500000000, "configured_limit": 5000 |
| 3934 | p4-s21-maxspends-final0036b | FAIL | every spend rejected as invalid: stop at 3 spends for operator review: a resume file older than the stop is set aside, not applied (review R6) | {"stale_files": "0", "state": "OPERATOR_REVIEW"} |
| 3939 | p4-s8ac-final0036 | OBSERVED | traffic running before trade | {"sent": 497, "blocks": [{"h": 73146, "weight": 597882, "txs": 87, "pool_bytes": 700726, "fee_est": [1100000, 4100000, 17000000, 210000000], "sent": 450, "errors": 0, "last_error": null}]} |
| 3940 | p4-s8ac-final0036 | EXPECTED_REFUSAL | deposit fee over the limit under load: trade stopped before any deposit (fee limit unchanged) | {"error": "An error occurred at task: MaybeSendSignContractRequest\nException message: Cairnport: deposit fee 444150000000 (weight 2115) exceeds the limit 50000000000 (approval 50000000000, max 50000000000, 2.0% of trade amount 10790000000000). The trade was stopped before any deposit was committed; |
| 3942 | p4-s8ac-final0036 | OBSERVED | traffic running after the trade was agreed | {"sent": 481, "blocks": [{"h": 73234, "weight": 453667, "txs": 66, "pool_bytes": 0, "fee_est": [1100000, 4100000, 17000000, 210000000], "sent": 240, "errors": 0, "last_error": null}, {"h": 73242, "weight": 246, "txs": 0, "pool_bytes": 0, "fee_est": [1100000, 4100000, 17000000, 210000000], "sent": 21 |
| 3961 | p4-s14-final0036 | OBSERVED | alice guard after the reorg | {"suspended": false, "recovery": false, "events": []} |
| 3962 | p4-s14-final0036 | OBSERVED | bob guard after the reorg | {"suspended": false, "recovery": false, "events": []} |
| 3979 | p4-leftovers-final0036 | OBSERVED | leftover 44782-14 before settling | {"state": "DEPOSIT_TXS_SEEN_IN_NETWORK", "phase": "DEPOSITS_PUBLISHED", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": false, "is_payout_published": false, "amount": 12.97, "buyer_payout": 0.0, "seller_payout": 0.0, "maker_deposit_present": true, "taker_ |
| 3982 | p4-leftovers-final0036 | OBSERVED | leftover 71372-9f before settling | {"state": "ARBITRATOR_PUBLISHED_DEPOSIT_TXS", "phase": "DEPOSITS_PUBLISHED", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": false, "is_payout_published": false, "amount": 0.26, "buyer_payout": 0.0, "seller_payout": 0.0, "maker_deposit_present": false, "t |
| 3985 | p4-leftovers-final0036 | OBSERVED | leftover ugwui-55 before settling | {"state": "ARBITRATOR_PUBLISHED_DEPOSIT_TXS", "phase": "DEPOSITS_PUBLISHED", "payout_state": "PAYOUT_UNPUBLISHED", "dispute_state": "NO_DISPUTE", "is_deposits_unlocked": false, "is_payout_published": false, "amount": 10.97, "buyer_payout": 0.0, "seller_payout": 0.0, "maker_deposit_present": false, " |

### evidence/review-fixes/results.jsonl

| Run | Case | PASS | FAIL | OBSERVED | EXPECTED_REFUSAL |
| --- | --- | --- | --- | --- | --- |
| r1 | fix4-guard-save-crash | 3 | 0 | 0 | 0 |
| r1 | fix2-switch-away-and-back | 5 | 0 | 0 | 0 |
| r1 | fix6-proposal-needs-fresh | 3 | 0 | 0 | 0 |
| r1 | propose | 0 | 1 | 0 | 0 |
| r1 | fix3-guard-missing | 8 | 0 | 0 | 0 |
| r1 | fix3-guard-corrupt | 5 | 0 | 0 | 0 |
| r1 | fix3-concurrent-copy | 5 | 0 | 1 | 0 |
| r1 | fix3-rollback-wallet-and-guard | 3 | 0 | 1 | 0 |
| r2 | fix2-switch-away-and-back | 4 | 1 | 0 | 0 |
| r2 | fix2-switch-away-and-back-pr1-control | 2 | 0 | 0 | 0 |
| r2 | fix6-proposal-needs-fresh | 5 | 0 | 0 | 0 |
| r3 | fix2-switch-away-and-back | 5 | 0 | 0 | 0 |
| r3 | fix2-switch-away-and-back-pr1-control | 2 | 0 | 0 | 0 |
| r4 | fix1-deep-reorg-300-detached | 2 | 0 | 0 | 0 |
| r4 | deepreorg | 0 | 1 | 0 | 0 |
| r5 | fix1-deep-reorg-300-detached | 4 | 1 | 0 | 0 |
| r5 | deepreorg | 0 | 1 | 0 | 0 |
| r6 | fix1-deep-reorg-300-detached | 6 | 0 | 0 | 0 |
| s14p4s14final0019c | fix1-deep-reorg-300-detached | 6 | 0 | 0 | 0 |
| s14p4s14final0019d | fix1-deep-reorg-300-detached | 6 | 0 | 0 | 0 |
| s14p4s14final0021 | fix1-deep-reorg-300-detached | 6 | 0 | 0 | 0 |
| final0033 | fix2-switch-away-and-back | 5 | 0 | 0 | 0 |
| final0033 | fix2-switch-away-and-back-pr1-control | 2 | 0 | 0 | 0 |
| final0033 | fix6-proposal-needs-fresh | 5 | 0 | 0 | 0 |
| final0033 | fix3-guard-missing | 8 | 0 | 0 | 0 |
| final0033 | fix3-guard-corrupt | 5 | 0 | 0 | 0 |
| final0033 | fix3-rollback-wallet-and-guard | 3 | 0 | 1 | 0 |
| final0033 | fix3-concurrent-copy | 5 | 0 | 1 | 0 |
| final0033 | fix4-guard-save-crash | 3 | 0 | 0 | 0 |
| final0033 | fix1-deep-reorg-300-detached | 6 | 0 | 0 | 0 |
| s14p4s14final0033 | fix1-deep-reorg-300-detached | 6 | 0 | 0 | 0 |
| final0036 | fix2-switch-away-and-back | 5 | 0 | 0 | 0 |
| final0036 | fix2-switch-away-and-back-pr1-control | 2 | 0 | 0 | 0 |
| final0036 | fix6-proposal-needs-fresh | 5 | 0 | 0 | 0 |
| final0036 | fix3-guard-missing | 8 | 0 | 0 | 0 |
| final0036 | fix3-guard-corrupt | 5 | 0 | 0 | 0 |
| final0036 | fix3-rollback-wallet-and-guard | 3 | 0 | 1 | 0 |
| final0036 | fix3-concurrent-copy | 5 | 0 | 1 | 0 |
| final0036 | fix4-guard-save-crash | 3 | 0 | 0 | 0 |
| final0036 | fix1-deep-reorg-300-detached | 6 | 0 | 0 | 0 |

FAIL, OBSERVED and EXPECTED_REFUSAL rows (line number in the file, actual value truncated):

| Line | Run | Result | Check | Actual |
| --- | --- | --- | --- | --- |
| 12 | r1 | FAIL | propose: harness error | "PayoutRefused: stale data: proposer has no fresh multisig sync since it was last opened, proposed or signed (R5)" |
| 31 | r1 | OBSERVED | fix3-concurrent-copy: copies on another host with their own guard file | "not detectable by a local guard" |
| 34 | r1 | OBSERVED | fix3-rollback-wallet-and-guard: payout A signed, not broadcast; wallet+guard rolled back; sign conflicting B | "SIGNED (conflicting payout B now exists alongside A)" |
| 41 | r2 | FAIL | fix2-switch-away-and-back: control, PR 1 sign() on the same sequence | "PayoutRefused: no multisig sync since this wallet was last opened, proposed or signed (R5)" |
| 57 | r4 | FAIL | deepreorg: harness error | "RpcError: refresh: -1 reorg exceeds maximum allowed depth, use 'set max-reorg-depth N' to allow it, reorg depth: 302" |
| 60 | r5 | FAIL | fix1-deep-reorg-300-detached: wallets refuse a reorg deeper than 100 blocks until rescanned | {"buyer/ms_fix1-deep-reorg-300-detached_r5": "refused", "seller/ms_fix1-deep-reorg-300-detached_r5": "followed", "arbitrator/ms_fix1-deep-reorg-300-detached_r5": "refused", "seller/main": "refused"} |
| 63 | r5 | FAIL | deepreorg: harness error | "RpcError: export_multisig_info: -31 This wallet is multisig, but not yet finalized" |
| 115 | final0033 | OBSERVED | fix3-rollback-wallet-and-guard: payout A signed, not broadcast; wallet+guard rolled back; sign conflicting B | "SIGNED (conflicting payout B now exists alongside A)" |
| 122 | final0033 | OBSERVED | fix3-concurrent-copy: copies on another host with their own guard file | "not detectable by a local guard" |
| 165 | final0036 | OBSERVED | fix3-rollback-wallet-and-guard: payout A signed, not broadcast; wallet+guard rolled back; sign conflicting B | "SIGNED (conflicting payout B now exists alongside A)" |
| 172 | final0036 | OBSERVED | fix3-concurrent-copy: copies on another host with their own guard file | "not detectable by a local guard" |

