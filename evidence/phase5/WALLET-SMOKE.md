# Phase 5 wallet-level FCMP++ escrow smoke test (not trade 1)

Date: 2026-12-03 (UTC). Isolated, offline, loopback-only testnet in the cloud container. No public or mainnet node contacted.

Build: Veylorahlab/veylorah main 806e8a8 ("Mainnet Candidate", v0.19.0.0-beta.3.1-806e8a8cd), QA heights
-DVEYLORAH_TESTNET_MINER_PRIVACY_HEIGHT=60 -DVEYLORAH_TESTNET_V17_HEIGHT=120 -DVEYLORAH_TESTNET_V18_HEIGHT=140 (script: build-vey.sh).

Chain: block 119 major 16, block 120 major 17, block 140 major 18; hard_fork_info version 18 at the test.
Note: this local build's testnet genesis is ba3e4868...c46b, not the public FCMP++ testnet's 23b3d324...6ebc, so it is a separate chain.

2-of-3 escrow (buyer, seller, arbitrator) created after v18 with wallet-rpc, Haveno-style:
- make_multisig with only the other two infos is refused ("local account's signer key was not found"); it needs the caller's own info too (spec rule 6). Haveno must change.
- prepare_multisig needs enable_multisig_experimental=true.

Deposit 4d19ac68e19128ec2e6dec27bebc295067e1ca67aa2a36d889bfd808c8a13ae2 (5 VEY), block 534: tx v2, rct_type 7 (FCMP++), carrot_v1 outputs, fcmp_pp proof.

Payout, three messages: seller transfer (set starts "Veylorah FCMP++ multisig tx set", tx_hash empty) -> buyer describe_transfer + sign_multisig (no tx hash yet) -> seller sign_multisig (tx hash appears) -> submit_multisig.
Payout 2e37d5d9cdf7c55f26a919c5c0cd5cb8e00c5f6f0a15732161e620807c72beda, block 652: rct_type 7, fcmp_pp proof, 0 ring members (key_offsets empty), carrot_v1 outputs.
Received exactly as described: 2.9807136 and 1.9807136 VEY (3 and 2 VEY minus half the 0.0385728 VEY fee each). Escrow 0 at all three signers.

What this does NOT show: anything about Haveno. Haveno has no three-message payout yet.
