# Phase 5 wallet nonce check (review findings m6, H1)

Date: 2026-12-07 (UTC). Isolated QA-height FCMP++ testnet on loopback (Veylorahlab/veylorah 806e8a8 + Cairnport ports, branch cairnport-haveno-fcmp 5e06f1a). Script: nonce_check.py. Post-v18 2-of-3 escrow (buyer, seller, arbitrator), seller proposes.

| Case | Result |
| --- | --- |
| A: proposer runs export_multisig_info between proposing and completing | Completed, payout 4e5fa4f6…12f8f |
| B: proposer imports the others' multisig info between proposing and completing | Completed, payout 2eed3b32…ff399 |
| C: proposer is handed a tampered co-signature first ("Failed to parse multisig tx data"), then the genuine one | Tampered refused; genuine completed, payout 887c4e34…2345a |
| D: buyer and arbitrator both co-sign one proposal; proposer completes with the buyer's, then is handed the arbitrator's | First completed (7dd9d116…5419d); second refused: "FCMP++ multisig tx spends an already spent output" |

So Haveno's multisig export/import after a proposal does not cost the proposal (m6 closed), and a co-signature the wallet cannot parse does not use the proposer's nonce. Not tested: a co-signature that parses but carries an invalid share; Haveno treats that conservatively as nonce used and renews.
