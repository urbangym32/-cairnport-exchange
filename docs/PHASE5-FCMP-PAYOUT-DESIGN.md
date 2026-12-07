# Phase 5: Haveno payout on Veylorah FCMP++ multisig (design)

Status: draft for review, 2026-12-06. Isolated testnet only. Mainnet on hold.

## 1. Why Haveno must change

Veylorah's FCMP++ multisig (Veylorahlab/veylorah, `docs/veylorah/MULTISIG-CAIRNPORT-SPEC.md`) keeps the RPC names
Haveno uses but changes the payout from two messages to three:

1. P `transfer` -> proposal + P's nonce commitment (`multisig_txset` starts `Veylorah FCMP++ multisig tx set\x01`, `tx_hash` empty, nothing signed)
2. Q `describe_transfer` + `sign_multisig` -> Q's commitment and share (`tx_hash_list` absent: not complete)
3. P `sign_multisig` -> complete set (`tx_hash_list` present), then `submit_multisig` (any signer)

P's nonce lives only in P's wallet-rpc process: it is single use and is wiped when the wallet is closed or reopened, or
after 720 blocks. So **only the proposer can complete, and only while its wallet stays open.** Today Haveno has the
co-signer complete and publish, which cannot work any more.

Checked on our isolated testnet (`/mnt/project-files/phase5/wallet-smoke/RESULT.md`): post-v18 2-of-3 escrow, deposit
and three-message payout, all rct_type 7 with an FCMP++ proof.

## 2. Roles

| Payout | P (proposes, completes, publishes) | Q (co-signs) |
| --- | --- | --- |
| Normal (seller confirmed payment) | seller | buyer **or** arbitrator, whichever answers first |
| Dispute | arbitrator | either trader |

Why the seller and not the buyer: the buyer's proposal would be made at "payment sent" and has to survive until the
seller confirms, which for bank payments is often more than a day (720-block nonce expiry) and across restarts (nonce
wiped). The seller proposes at the moment it confirms, while it is online. The arbitrator is always online and already
co-signs normal payouts in Haveno today when the buyer is away, so the seller can finish without waiting for the buyer.
Two independent co-signatures of the same proposal are harmless: P completes with the first and its nonce is then spent,
so the second is refused.

The arbitrator as P for disputes is the same as today's "arbitrator creates the dispute payout".

## 3. Message flow

Normal payout:
1. Buyer: `PaymentSentMessage` carries **no** payout tx (FCMP++ mode). Unchanged otherwise.
2. Seller confirms: syncs multisig info, `transfer` -> proposal. Sends `PaymentReceivedMessage` with
   `unsigned_payout_tx_hex` = proposal to buyer and arbitrator (the existing fallback path, now always used).
3. Buyer or arbitrator: Haveno's existing checks (two destinations, contract addresses, amounts, fee cap, one allocation
   per escrow, witness policy) plus the wallet's own `describe_transfer` check, then `sign_multisig` -> partial set.
   Sends new `PayoutPartialSignatureMessage` {trade id, partial set, sha256 of the proposal} to the seller.
4. Seller: checks the proposal hash is its current proposal, re-describes, `sign_multisig` -> complete, `submit_multisig`,
   payout published. Buyer and arbitrator see the payout in their wallets as today.

Dispute payout: the same with arbitrator as P (`DisputeClosedMessage.unsigned_payout_tx_hex` = proposal), the winning
trader (or the other) as Q, and `PayoutPartialSignatureMessage` sent to the arbitrator, which completes and publishes.

## 4. Failure handling

| Case | Handling |
| --- | --- |
| P restarted or its wallet was closed before step 4 (`nonce ... not available`, `already used according to the nonce journal`) | P drops the proposal and makes a new one (new step 2 message with a new uid). Q accepts a newer proposal for the same allocation. |
| Proposal older than ~600 blocks (nonce expires at 720) | P re-proposes before expiry. |
| Q gets `already pending in the transaction pool` / `already spent on chain` | Payout already on its way: Q stops and watches for it. |
| `misbehaving signer` / `does not match the local view` / `do not balance` | Abort, mark the counter-party, open or escalate a dispute. Never retry with the same set. |
| Seller never completes (offline after confirming) | Buyer opens a dispute as today; arbitrator is P. |
| Two co-signatures arrive | Second is refused by the wallet (nonce single use); logged and ignored. |

## 5. Other changes

- `make_multisig` needs the caller's own `prepare_multisig` info as well (escrow setup, `ProcessInitMultisigRequest`).
- `prepare_multisig` needs `enable_multisig_experimental: true` (wallet setting).
- Every signer must export and import multisig info once after the escrow is made before any payout (FCMP++ share
  keys). Haveno already exchanges `updated_multisig_hex` on deposit confirmation; check the arbitrator's hex is included.
- monero-java: empty `tx_hash` and zero `weight` on incomplete sets become null; `sign_multisig` without
  `tx_hash_list` is a valid partial result.
- Fee check: incomplete sets report weight 0, so Haveno falls back to its fee-estimate payout. That makes an extra
  proposal at Q which leaves an unused nonce (harmless, wiped after 720 blocks). Keep.
- Cairnport safety (Phase 4 0035/0036): record PROPOSED / COSIGNED / COMPLETED; the witness check runs before each of
  the three wallet calls; the "fresh nonce" export logic for CLSAG stays only as the step 0 sync.
- Wallet binaries: Veylorah FCMP++ tree + Haveno's three wallet patches (ported:
  `cairnport-haveno-fcmp` 05a845c, 737498c, 5e06f1a).
- Pre-fork CLSAG escrows: the pilot starts after v18, so there are none. Mainnet would need every escrow settled before
  the upgrade (Veylorah spec section 1).

## 6. Trust model

Unchanged: any two of buyer, seller and arbitrator can move the escrow. The co-signer verifies where the money goes
with its own view key before signing; the proposer re-checks before completing. Outside the scope here and still
required before mainnet: an independent review of Veylorah's FCMP++ multisig (its own status page says none was done).
