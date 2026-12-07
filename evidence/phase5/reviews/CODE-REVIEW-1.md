# Code review 1: Haveno phase 5 FCMP++ three-message payout (agency-agents "Code Reviewer", read-only)

Scope: uncommitted diff on `cairnport-phase5` (`haveno-phase5-fcmp-payout.diff`), read against the design
(PHASE5-FCMP-PAYOUT-DESIGN.md) and AppSec review 1. Focus: whether a normal or dispute payout still completes,
whether a wrong or duplicate payout can be published, lock order, restart state, message dedupe, renewal loops,
and CLSAG paths still running on FCMP++ sets. No builds were run. Line numbers are for the working tree.

## Summary

The core of the three-message flow is sound. The co-signer persists its partial before sending it
(`ProcessModel.fcmpPartial*`). A partial is tied to its proposal by hash. Only the proposer completes. COSIGNED is
superseded correctly by a newer ruling. Senders are checked by role. I found no path that publishes a payout to the
wrong allocation, and no new lock-order inversion: every new path takes trade lock, then `walletLock`, then the wallet
function lock, which matches the existing code.

The weak spot is **liveness around proposal renewal**. The renewed proposal is never sent once the first one was
acked (blocker). Other proposal replacements strand the co-signer. A complete payout whose submit fails is never
submitted again. The 720-block nonce expiry is not handled. A failed renewal is never retried. On a restart, which
the design treats as routine, each of these leaves a normal or dispute payout stuck until a dispute or an operator
steps in.

| # | Sev | Finding |
|---|---|---|
| B1 | Blocker | A renewed seller proposal is never sent after the first PaymentReceivedMessage was ACKed |
| M1 | Major | Any other replacement of the seller's proposal (`onPayoutError`) strands the other co-signer; the arbitrator's "disputed" refusal triggers it |
| M2 | Major | A completed payout whose submit fails is kept but never re-submitted (normal and dispute) |
| M3 | Major | Nonce expiry (720 blocks) is not handled: no proactive renewal, and the reactive renewal is skipped while `fcmpProposalLive` is true |
| M4 | Major | A failed renewal clears the proposal and the messages, and nothing retries |
| m1 | Minor | Renewal is not idempotent; two renewals race on restart |
| m2 | Minor | Restart renewal ignores a held complete payout and an existing dispute co-signature |
| m3 | Minor | Expected FCMP++ refusals are sent as NACKs and raise "peer had a problem" trade errors at the co-signer |
| m4 | Minor | Arbitrator re-proposal budget is process-lifetime, not per proposal |
| m5 | Minor | Stale-data paths null the seller's proposal but leave `fcmpProposalLive` true |
| m6 | Minor | Unverified wallet semantics: export/import multisig after a proposal |
| m7 | Minor | `completeFcmpDisputePayout` PERMANENTLY_REJECTED keeps the dead complete hex; small gaps vs doProcessDisputePayoutTx |
| m8 | Minor | Dead guard in `maybeBackupWallet`; `closeWallet` does not clear `fcmpProposalLive` |
| m9 | Minor | New `COSIGNED` role goes to the external witness; confirm the witness round-trips it |
| m10 | Minor | Design §4 classifiers (`isAlreadySpending`, ...) are unused; co-signature send is duplicated and runs under the global wallet lock |

---

## Blocker

### B1. A renewed proposal is never sent once the first PaymentReceivedMessage was ACKed
`SellerProtocol.java:91-120` (renewFcmpPayoutProposal), `SellerSendPaymentReceivedMessage.java:258` (stopSending)

`renewFcmpPayoutProposal` nulls `buyer/arbitrator.paymentReceivedMessage` and the seller's proposal, then runs
`SellerPreparePaymentReceivedMessage` + `SellerSendPaymentReceivedMessageTo{Buyer,Arbitrator}`. The send task begins
with `stopSending()`, which returns true when `isMessageReceived()`, i.e. when
`receiver.paymentReceivedMessageState == ACKNOWLEDGED`. That state is persisted (`TradePeer` proto) and is not reset
by the renewal. `run()` resets the state to UNDEFINED only *after* the stop check, and only for NACKED.

Scenario (the design's main restart case): the seller confirms and sends P1. The buyer and the arbitrator co-sign,
send partials and ACK P1, so both states are ACKNOWLEDGED. The seller restarts before a partial arrives.
`onInitializeAfterMailboxMessages` (or `handle(PayoutPartialSignatureMessage)` → nonce lost → `onFcmpProposalLost`)
renews: P2 is created and `fcmpProposalLive` is true, but both send tasks `complete()` without sending.
`needsToResendPaymentReceivedMessages()` is also false (`processModel.isPaymentReceivedMessagesAcked()`). Nobody
ever sees P2, so the payout stalls until someone opens a dispute.

Fix: inside the trade lock in the renewal, set both receivers' `paymentReceivedMessageState` to UNDEFINED (and
whatever `isPaymentReceivedMessagesAcked()` reads) before running the tasks. Better, do it in one
`replaceFcmpProposal()` helper used by every place that changes `self.unsignedPayoutTxHex` (see M1). Add an
integration test: ACK P1, restart the seller, check that P2 reaches the buyer.

## Major

### M1. Replacing the proposal outside the renewal strands the other co-signer; the arbitrator's refusal triggers it
`Trade.java:1687`, `TradeProtocol.java:~890-905` (PaymentReceivedMessage error → export + NACK),
`TradeProtocol.java:1158` → `Trade.onPayoutError` (`Trade.java:4920`)

`completeFcmpPayout` accepts a partial only for the *current* `self.unsignedPayoutTxHex`. `onPayoutError` nulls the
seller's proposal and only the NACK sender's cached message. `onPaymentReceived` then builds P2. The other receiver
keeps its cached P1 message and its ACKNOWLEDGED state, so it is never sent P2 (same mechanism as B1), and its P1
partial is now refused ("different payout proposal").

This change adds a concrete trigger. On a disputed trade the arbitrator throws `IllegalStateException("Arbitrator does
not co-sign a normal FCMP++ payout while a dispute is open")`. That is "illegal", so the arbitrator exports multisig
info and NACKs with `updatedMultisigHex`. The seller then runs `onPayoutError` → new proposal → sends to the
arbitrator again → refused again. This loops until `numPaymentReceivedNacks > MAX_ATTEMPTS`. Meanwhile the buyer's
co-signature of P1, the only one that could complete, is refused. The normal payout fails whenever a dispute is open,
even though the buyer cooperates.

Fix: (a) have the arbitrator's disputed refusal complete the task and ACK without co-signing, rather than throw an
illegal exception. (b) Route every proposal replacement through the helper from B1, so both cached messages and ack
states are cleared. (c) Optionally keep accepting partials for any proposal made in this wallet session (a
hash → live set), not only the latest.

### M2. A completed payout whose submit fails is never re-submitted
`Trade.java:1881` (completeFcmpPayout → `doProcessPayoutTx(complete, false, true)`), `Trade.java:1949-1968`,
`Trade.java:3943-3951` (pollWallet)

Normal payout: `completeFcmpPayout` calls `doProcessPayoutTx` directly, so there is no `processPayoutTx` retry loop,
no `handleWalletError` and no connection switch. One daemon timeout gives TEMPORARILY_REJECTED or UNCERTAIN: the
complete hex stays in `payoutTxHex`, a RuntimeException goes to `handle()`, which NACKs. After that:
- `pollWallet` calls `maybeRebroadcastCairnportPayout()` only once the payout is published.
- The arbitrator's partial (or a resent buyer partial) reaches `signMultisigWithGuard` again. The wallet refuses
  because the nonce is already used, and since `fcmpProposalLive` is still true nothing renews. Each such partial
  also NACKs (m3).
- The payout moves again only after a seller restart. The restart renewal (m2) then sends the *signed* hex, and the
  buyer submits it.

Dispute payout: `completeFcmpDisputePayout` retries `MAX_ATTEMPTS` and throws, with the same result. After a
restart the arbitrator proposes D2 instead, and D1 is never re-broadcast.

No wrong payout results (D1/D2 and P1/P2 spend the same escrow and pay the same allocation), but the trade stalls.

Fix: at the top of both `completeFcmp*` methods, if `getPayoutTxHex()` is a complete FCMP++ set for this proposal,
re-submit it instead of signing. Wrap the normal submit in the same retry and switch loop as `processPayoutTx`. Have
`pollWallet` re-broadcast a held complete set while `!isPayoutPublished()`.

### M3. Nonce expiry (720 blocks) is not handled
`TradeProtocol.java:197`, `Trade.java:1104` (isIdling), `Trade.java:2012`

Design §4 says P re-proposes before about 600 blocks. Nothing records the proposal height or time. After expiry the
wallet says "nonce ... not available" while `fcmpProposalLive` is still true, so the reactive renewal is skipped (it
requires `!isFcmpProposalLive()`). The partial gets a NACK and the proposal is never renewed. Dispute co-signers are
often offline for more than a day, so for disputes this is the expected path, not an edge case. The arbitrator's
wallet also never idles while `fcmpProposalLive && !published`, so it stays open and polls at full rate indefinitely.

Fix: persist `fcmpProposalHeight` (or time) with the proposal. Treat a proposal as not live past ~600 blocks.
Renew proactively from the poll: the seller via `renewFcmpPayoutProposal`, the arbitrator via
`reproposeFcmpDisputePayout`. Let `isIdling()` ignore an expired proposal.

### M4. A failed renewal leaves no proposal and is never retried
`SellerProtocol.java:96-110`, `SellerPreparePaymentReceivedMessage.java:42`

The renewal clears `self.unsignedPayoutTxHex`, `fcmpProposalLive` and both cached messages *before*
`SellerPreparePaymentReceivedMessage` runs. If that task fails, the error handler only logs and unlatches. Causes:
`verifyDaemonConnection()` at startup, a wallet error in `createPayoutTx`, or a Cairnport refusal. After that:
- The restart check needs `isFcmpSet(self.unsignedPayoutTxHex)`, which is now null.
- `maybeResendPaymentReceivedMessage` is gated by the acked flag.
- `handle(PayoutPartialSignatureMessage)` fails with "No FCMP++ payout proposal is outstanding", which is not a
  nonce-lost error.

The seller never proposes again. Fix: build the new proposal first and swap it in only on success; retry with
backoff. Widen the restart condition to also cover "confirmed, not published, no `payoutTxHex`, no proposal".

## Minor

**m1. Renewal is not idempotent** (`SellerProtocol.java:67-75, 91`). On restart, a mailbox partial (nonce lost →
`onFcmpProposalLost`) and `onInitializeAfterMailboxMessages` can both queue `renewFcmpPayoutProposal`. The second
one does not check whether a fresh live proposal already exists: P2 is replaced by P3 immediately, and P2 partials
are refused and NACKed. Fix: under the lock, return if `trade.isFcmpProposalLive() && isFcmpSet(self.unsigned)`.

**m2. Restart renewal ignores trade state** (`SellerProtocol.java:71`). It also fires when `getPayoutTxHex()` already
holds a complete payout (M2). It then builds a needless proposal and records CREATED; the message carries the signed
hex anyway. It also fires after the seller co-signed a dispute payout. `doCreatePayoutTx` is then refused (the
DISPUTE COSIGNED record is live), but only after the renewal has already cleared the messages, and this repeats on
every start. Skip the renewal when `payoutTxHex != null` or a ruling has been co-signed.

**m3. Expected FCMP++ refusals are sent as NACKs** (`TradeProtocol.java:202`, `:1147`). Every failure in
`handle(PayoutPartialSignatureMessage)` sends a NACK: nonce lost (the designed restart path), a stale proposal after
renewal, an already-used nonce for a second partial (M2), a submit timeout. A generic NACK makes the co-signer call
`handleError("Your peer had a problem…")`, which sets a persisted trade error and unlatches. Buyers and the
arbitrator will see error banners on routine restarts. Fix: ACK (or use a dedicated error class the co-signer
ignores) when the proposer renews or has moved on; NACK only for misbehaviour.

**m4. Arbitrator re-proposal budget** (`ArbitrationManager.java:666`). `fcmpDisputeReproposals` is in memory and
counts per trade for the whole process lifetime, even when `closeDisputeTicket` failed. Four legitimate nonce losses
(proxy change, wallet error restart, expiry once M3 is fixed) exhaust it, and the trade is stuck until a restart.
Count per proposal hash, or reset the count once a proposal completes.

**m5. Stale-data paths null the proposal but leave `fcmpProposalLive` true** (`ArbitrationManager.java:522`,
`DisputeManager.java:555`, `Trade.java:4942`). Later partials fail with "no proposal outstanding", with no renewal and
no restart trigger. This is unlikely for FCMP++ (no CLSAG stale data), but use the helper from B1 so the flag and the
hex change together.

**m6. Unverified wallet semantics after a proposal.** `doCreatePayoutTx` / `createDisputePayoutTx` call
`exportMultisigHex()` on every renewal (nonce not fresh). The seller's dispute open exports. The poll and
`ProcessPaymentReceivedMessage` import peers' multisig hex. The design only states that open/close wipes P's nonce.
Confirm with the Veylorah spec or a smoke test that `import_multisig_info` / `export_multisig_info` on P keeps a
pending proposal's nonce. If either wipes it, `fcmpProposalLive` would be wrong in normal operation.

**m7. `completeFcmpDisputePayout` gaps** (`Trade.java:1894-1980`). On PERMANENTLY_REJECTED the complete hex stays in
`payoutTxHex`; the normal path clears it. It sets PAYOUT_PUBLISHED and the dispute tx ids, but does not advance the
arbitrator's dispute or trade state the way the trader path does. Ruling lookup takes the newest matching
`closeDate`, not the dispute's current result. That is fine today, but should be asserted.

**m8. Dead guard and stale flag** (`Trade.java:1052`). `maybeBackupWallet` is reached only right after `getWallet()`
has set `fcmpProposalLive = false`, so the new guard never applies and the comment overstates the protection; the
real protection is `isIdling()`. `closeWallet()` does not clear the flag, so between a close and the next open,
`isIdling()` and the `closeDisputeTicket` reuse check read a stale `true`. Clear the flag in `closeWallet` and
`forceCloseWallet`.

**m9. `COSIGNED` reaches the external witness.** `holdsWitnessPayouts` and the recovery merge compare `role`.
Confirm that the witness service stores and returns the new enum value; an older witness would put the trade into
recovery.

**m10. Small items.** `isAlreadySpending`, `isEnoughCommitments` and `isAlreadySignedBySelf` are defined but unused;
design §4 says "Q gets already pending → stop and watch". `ProcessPaymentReceivedMessage.sendFcmpPartialSignature`
duplicates `Trade.sendFcmpCoSignature`, so reuse it. `sendFcmpCoSignature` is called from `doProcessDisputePayoutTx`
(`Trade.java:2144`) while holding `walletLock` and the global wallet function lock. Move the send after the locks.
`handle(PayoutPartialSignatureMessage)` drops a direct message silently when the trade is not yet initialized; the
co-signer resends only on its own restart.

## Checked and fine

- Lock order: trade lock → `walletLock` → wallet function lock in `completeFcmp*`. `reproposeFcmpDisputePayout` runs
  on the trade thread with only the trade lock held; `onDisputeClosedMessageNack` already calls `closeDisputeTicket`
  the same way. No UserThread waits were added.
- Renewal tasks use `given(anyPhase(PAYMENT_RECEIVED))` with no result handler. The latch could hang if the phase did
  not match, but every state ≥ SELLER_CONFIRMED_PAYMENT_RECEIPT is in PAYMENT_RECEIVED, so it cannot.
- A renewed DisputeClosedMessage (same closeDate) is accepted by the trader as a resend and re-signed. A resent
  PaymentReceivedMessage gets a new uid (proposal-hash suffix) and passes `lastAckedPaymentReceivedMessage`.
- CLSAG fee-estimate payouts are skipped for FCMP++ sets on both co-sign paths. The freshness rule is skipped only
  for FCMP++ sets. The buyer no longer proposes when `CairnportFcmp.ENABLED`.
- Proto fields 23/24 (ProcessModel) and envelope 40 do not collide.
