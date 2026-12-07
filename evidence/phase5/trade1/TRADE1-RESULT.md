# Phase 5 trade 1 (FCMP++ compatibility gate): PASS — 2026-12-07

Isolated QA testnet (loopback only, local genesis), chain on rule set 18 (FCMP++ only), height 8431 at start.
Trade 23595-aca222d3-aa5d-46ea-b538-e743735cd65b-1130, amount 10.41 VEY, seller bob, buyer alice.

| Tx | Hash | rct_type | fcmp_pp proof | CLSAG | ring sizes | outputs |
|---|---|---|---|---|---|---|
| Maker deposit | b2330b6e4e71dd2d… | 7 | yes | no | 0 | carrot_v1 |
| Taker deposit | 22f4ddb70ae0d1d9… | 7 | yes | no | 0 | carrot_v1 |
| Payout (block 8501) | 8cdefb133133ff08e757822ec8ed95e0b03d207d9885cf6e0a87a175f63abe4c | 7 | yes | no | 0,0 | carrot_v1 |

- Payout signed with the 3-message FCMP++ flow (seller proposes, buyer co-signs, seller completes and submits).
- Payout amounts = agreed terms minus each side's fee share: buyer 11.94867825, seller 1.53867825 (fee 0.0228 each).
- Balances moved: alice +10.2966, bob −10.4870. No old-format tx seen, so FORMAT_STOP did not fire.

Fixes needed to get here (all testnet-only, none touch consensus or mainnet):
- veylorah-fcmp 0004–0006: wallet tx-key checks for Carrot txs (keys bound to D_e, forged keys rejected; 7 unit tests + 30-case RPC test), opt-in provable self-payments.
- veylorah-fcmp 0007: wallet-rpc reports the tx hash of a completed FCMP++ multisig set, so Haveno can confirm the payout before publishing.
- monero-java 0.8.65-vey6 (provableSelfPayments, null key-image fix); Haveno patch 0038.
Bins tarball sha256 043f5858db921bc0562d70f2ce8c3e15e1f9ea544add42be74b189dc61b8a24a.

Full log: trade1.log. Third independent review of 0006/0007, monero-java 0005/0006 and Haveno 0038 is pending.
