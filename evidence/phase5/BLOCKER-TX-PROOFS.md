# Phase 5 trade 1: stopped before the escrow, wallet blocker (2026-12-07 UTC)

Isolated QA-height FCMP++ testnet on loopback (rule set 18 active, height ~3370), Haveno v1.13.0 + Cairnport 0001-0036 +
the Phase 5 FCMP++ payout, wallet binaries from Veylorahlab/veylorah 806e8a8 + Cairnport ports (tar 818e2e2c…).

Trade 1 did not reach the escrow. The seller's offer was refused when the arbitrator verified the seller's reserve
transaction, in two steps:

1. monero-java could not read FCMP++ (Carrot) outputs (`target: {carrot_v1: {key, view_tag, encrypted_janus_anchor}}`).
   Fixed in monero-java 0.8.65-vey4 (patches/monero-java/0004).
2. The arbitrator's wallet then refused the transaction-key check: `check_tx_key: The size of additional derivations is wrong`.

Reproduced with the wallet alone (no Haveno), on the same chain:

| Transfer | get_tx_key | check_tx_key / get_tx_proof |
| --- | --- | --- |
| 1 destination (2 outputs) | 32-byte key | check_tx_key succeeds but reports received = 0 (should be 1 VEY) |
| 2 destinations (3 outputs) | key + 2 additional keys | "The size of additional derivations is wrong" for both addresses |
| 2 destinations | | get_tx_proof: "Tx secret key wasn't found in the wallet file" |

The receiving wallet does see both amounts, so scanning works; only the sender-side proofs fail. Veylorahlab main up to
56207ef (2026-12-06 22:37 UTC) has no change to this, and its docs do not mention it.

Why it blocks: Haveno's arbitrator verifies every offer's reserve transaction and both deposit transactions with these
sender transaction keys (`XmrWalletService.verifyTradeTx`: proof to the fee address and to the escrow). Without them no offer
can be signed, so no escrow can be funded. Nothing was worked around: no check was skipped or weakened.

Not affected, already checked: FCMP++ multisig escrow, the three-message payout, export/import after a proposal
(phase5/wallet-nonce-check/RESULT.md).
