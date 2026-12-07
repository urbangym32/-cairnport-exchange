# Code AppSec review 1: Phase 5 FCMP++ three-message payout (Haveno `cairnport-phase5`, uncommitted diff)

Reviewer: independent Application Security Engineer (agency-agents persona), read-only. Date: 2026-12-06.
Scope: `git -C /home/claude/up/haveno diff` (= `phase5/code/haveno-phase5-fcmp-payout.diff`), plus the code around it,
checked against `PHASE5-FCMP-PAYOUT-DESIGN.md`, `DESIGN-APPSEC-REVIEW-1.md` and the Veylorah wallet spec
(`veylorahlab/docs/veylorah/MULTISIG-CAIRNPORT-SPEC.md`). No builds or tests were run. Line numbers are for the working tree.

Threat model: any one of buyer, seller or arbitrator may be malicious. The network may replay, reorder or forge
messages. Any two parties can move the escrow by design.

## Verdict

I found **no critical issue**: no path where one party can get a co-signer to sign a set that pays the wrong addresses
or amounts. The co-signer (Q) checks are complete on both paths: `describeAndVerifyNormalPayout` and
`doProcessDisputePayoutTx` → `verifyPayoutTx`, together with "not already complete", the fee cap and the guard. Sender
authentication holds. Changing the `dispute` flag only routes the message and gains the sender nothing.

The main weakness is **liveness under attack**. Once the proposer (P) has used its nonce, nothing renews the proposal,
so one malicious co-signer can freeze a dispute payout. The arbitrator's completion step also checks less than the
seller's. Fix the 1 High and the Medium findings before any trade with real value.

---

## HIGH

### H1. P's nonce is spent but the proposal still counts as live, so one malicious co-signer can freeze the payout
`TradeProtocol.java:197`, `Trade.java:1865/1873/1881` (seller), `Trade.java:1932/1938/1944-1965` (arbitrator).

Renewal runs only when `isProposerNonceLost(t) && !trade.isFcmpProposalLive()`. `fcmpProposalLive` is one transient
boolean per trade. Only a wallet open clears it, and nothing clears it after P has called `sign_multisig` on a partial.
Wallet spec rule 2 says P's nonce is single use and that a retry "for any reason" must start again from message 1. In
three cases the flag says "live" while the nonce is gone:
1. **Bad share sent first.** The dispute loser gets the `DisputeClosedMessage` at the same time as the winner. It
   immediately sends the arbitrator a `PayoutPartialSignatureMessage` with the right `proposalHash` and a corrupted
   share. The arbitrator's `sign_multisig` refuses it ("misbehaving signer"), which only logs (`:199`). If the refused
   call used up the nonce (spec: "for any reason"), the winner's valid co-signature then fails with "nonce … not
   available". Because `fcmpProposalLive == true`, nothing renews it and the result is NACK only. The payout stays
   frozen until the arbitrator restarts. After the restart the loser repeats the attack against the new proposal, and
   `reproposeFcmpDisputePayout` stops after 5 renewals (`ArbitrationManager.java:667`). The same attack works against
   the seller (a malicious buyer racing the arbitrator, or the other way round).
2. **Submit permanently rejected.** In `completeFcmpPayout` → `doProcessPayoutTx(..., false, true)`, a permanent
   rejection clears `payoutTxHex` (`Trade.java` ~1767), but the nonce is used and the flag stays true, so every later
   co-signature fails without a renewal. The same applies to `completeFcmpDisputePayout` (`:1960`).
3. **720-block expiry** (spec rule 4). The flag never expires.

**Fix.** Track liveness per proposal: store `{proposalHash, createdHeight, consumed}` and do not use one boolean.
- Mark the proposal consumed as soon as P has called `sign_multisig` on any partial for it, whatever the outcome.
  After a consumed proposal, any "not available" or "already used" error renews it.
- Renew proactively at about 600 blocks after `createdHeight`. Design §4 promises this, and it is not implemented.
- After a `misbehaving signer` error, mark that peer and send the renewed proposal only to the other co-signer (the
  arbitrator for a normal payout, the other trader for a dispute). This also stops the bad-share attack from becoming
  a forced-renewal loop.
- Before closing this finding, confirm on the testnet whether a refused share uses up P's nonce, and add that case to
  the smoke test.

## MEDIUM

### M1. The arbitrator's completion step checks less than the seller's
`Trade.java:1915-1935`. `completeFcmpDisputePayout` checks the partial only with `isDisputePayoutTxFor`, which adds up
the outputs to the buyer and seller addresses and ignores everything else, plus unlock time and the fee cap. It never
calls `verifyPayoutTx`. That leaves four checks out: the number of destinations, change going to the multisig primary
address, the output sum, and "releases the balance, leaving at most dust".

**Attack (if the wallet does not tie P's completion to its stored proposal):** a trader Q returns a partial that keeps
the ruling's buyer and seller amounts but sends the remainder (change or dust) to Q's own address, or adds a third
output. The seller path (`describeAndVerifyNormalPayout`) has all of these checks. Defence in depth must not rest on
wallet behaviour that nobody has reviewed: the spec's own status says no independent review was done.

**Fix.** Move the destination, address, change and amount checks from `doProcessDisputePayoutTx`
(`Trade.java:2063-2095`) into one `describeAndVerifyDisputePayout(hex, ruling)`. Call it from both the Q path and
`completeFcmpDisputePayout`.

### M2. The FCMP++ fee check rests on a guessed weight and has no upper bound below the cap
`Trade.java:1821-1830`. The lower bound is `estimate(3000)/2`. The comment says weight 3000 was "observed on the
testnet", but the phase 5 smoke result has no weight recorded, so I could not verify the figure. The only upper bound
is `MAX_PAYOUT_FEE` = 0.05 VEY (`CairnportTradeSafety.java:87`).
- **Overpaying.** A malicious P can set any fee up to the cap. The seller burns up to 0.025 VEY of the buyer's payout
  (and the same amount of its own). The arbitrator, with a loser payout of 0, makes the winner pay up to 0.05 VEY at
  no cost to itself. Before this change, CLSAG had `HavenoUtils.verifyMinerFee` against an exact weight.
- **Underpaying.** If the real weight is above about 6000, P can pay below relay level. The payout then stalls or is
  rejected, which leads into H1 case 2.
- **Liveness.** The smoke payout paid 0.0386 VEY, 77% of the cap. A fee rise of about 30% would make Haveno refuse
  every honest payout.

**Fix.**
- Record the real weight of a 1-input, 2-destination (+1 dummy output) FCMP++ payout from the complete smoke
  transaction, and bound the fee at Q to `[0.5x, 2x]` of `estimate(weight)`.
- At P, run `verifyMinerFee(estimate(completeTx.weight), fee)` on the complete set before `submit_multisig`, since a
  complete set reports its weight.
- Set the cap with real headroom, or derive it from the estimate.

### M3. Any completion error discards the co-signature, and nobody sends it again
`TradeProtocol.java:194-202`. On any exception the handler sends a NACK and calls
`removeMailboxMessageAfterProcessing`. That includes temporary errors the spec says to retry with the same message
(`cannot confirm with the daemon`, `nonce journal: …`), a wallet that is not open, or a daemon that is not connected.
The co-signer ignores NACKs for this message type, because nothing in `onAckMessage` handles it. It only sends again if
the whole `PaymentReceivedMessage` or `DisputeClosedMessage` is processed again. Any participant who can make the
proposer's daemon briefly unreachable can stall the payout, and so can ordinary bad luck.

**Fix.** For temporary errors, keep the mailbox message and retry with a bounded backoff. Remove it only on success or
on a permanent refusal. On the co-signer, resend the kept co-signature when it gets a NACK whose error is temporary, or
on a timer while the payout is not yet published.

### M4. Design-review Blocker 1 is only partly fixed: the arbitrator's nonce has no driver of its own
`Trade.java:1104` (idle pin), `Trade.java:1052` (Windows backup pin), `DisputeManager.java:1054`,
`ArbitrationManager.java:664-683`. The pins cover idling and the Windows backup.
- **Restarts that bypass the pins.** `handleWalletError` → `forceCloseWallet` for an unresponsive wallet (`:4444`) and
  `onConnectionChanged` → `restartWallet` on a proxy change (`:3823`) still restart the wallet.
- **Reactive renewal only.** After a restart, the arbitrator renews only when a trader happens to send a co-signature
  again, or when `closeDisputeTicket` runs again. It does nothing on startup or at nonce expiry.
- **Counter.** The renewal counter is in memory only and is never reset after a success. A sixth legitimate loss in one
  process leaves the dispute stuck until the next restart.
- **Pin side effect.** The idle pin holds the wallet open with no time limit if no co-signer ever answers.

**Fix.** When the arbitrator starts, and when the flag goes from live to not live, renew every closed, unpaid FCMP++
dispute. Reset the counter when a payout is published. Add expiry-driven renewal (see H1). Lift the idle pin when the
proposal expires.

## LOW

### L1. Resending the kept co-signature skips the guard and the arbitrator's dispute check
`Trade.java:1667-1671` (normal) and `2105-2109` (dispute). The early `return` runs before
`checkCairnportCanSign`, the recovery and suspension state, the witness, and the check that the arbitrator does not
co-sign a normal payout during a dispute (`:1687`). An operator who suspends settlement still has co-signatures sent
out. An arbitrator that co-signed before a dispute opened still sends that normal co-signature after the dispute opens.
Today the impact is small because the partial was already handed out once, but a suspension should stop every release.
**Fix:** before resending, call `requireNotStoppedNow` and apply the arbitrator dispute check.

### L2. The sender is identified by node address, not by its verified key
`TradeProtocol.java:176`. `getTradePeer(peer)` is safe today only because `Trade.updateNodeAddress` (`:3129`) refuses
an address that is already in use. **Fix:** pass `trade.getVerifiedTradePeer(...)` (the peer matched by signature
key) down to `handle(PayoutPartialSignatureMessage)` and test the role against it.

### L3. Seller renewal: doubled at start, unbounded, and blind to a complete payout
`SellerProtocol.java:67-120`. A co-signature waiting in the mailbox triggers `onFcmpProposalLost`, and then
`onInitializeAfterMailboxMessages` triggers a second renewal: two proposals and two sends of
`PaymentReceivedMessage`. There is no per-trade cap. The renewal also runs when `trade.getPayoutTxHex()` already holds
a complete set that may be in the pool. **Fix:** at most one renewal per proposal hash, skip it if `payoutTxHex != null`
or a dispute is open, and cap it the same way as the arbitrator.

### L4. The seller still co-signs a payout tx supplied in the buyer's `PaymentSentMessage`
`SellerPreparePaymentReceivedMessage.java:57`. The check `!CairnportFcmp.ENABLED` is applied only on the buyer side
(`BuyerPreparePaymentSentMessage.java:92`). A modified buyer can put an FCMP++ proposal in its `PaymentSentMessage`.
When the seller confirms, it co-signs as Q, keeps a partial that is never sent, and sends a
`PaymentReceivedMessage` with no payout tx. The result is a NACK and reset cycle. No funds are lost, because the
seller has confirmed by then, but the buyer controls the seller's role. **Fix:** if `isFcmpSet(buyer hex)` or the
FCMP++ flag is enabled, ignore the buyer's hex and call `createUnsignedPayoutTx()`.

### L5. Only one co-signature is kept, for normal and dispute payouts alike
`ProcessModel.java` (`fcmpPartial*`). A replayed older `PaymentReceivedMessage` or `DisputeClosedMessage` overwrites
the kept co-signature. The guard still blocks a conflicting allocation, so the cost is extra re-signing. **Fix:** keep
the co-signatures in a map keyed by proposal hash, capped at about 4.

### L6. Haveno records a complete set it received without the wallet checking it
`Trade.java:1748` (the `sign=false` branch). For a complete set from a peer, `describeAndVerifyNormalPayout` relies on
`describe_transfer`, and that call does not check complete sets (design-review finding 6). Haveno records the payout tx
described by the peer. This is not a funds risk, since only the transaction that was co-signed can be valid, but the
trade state can be wrong. **Fix:** after submitting, record the payout from the wallet's own view of the transaction,
looked up by hash.

### L7. Message ordering
`PayoutPartialSignatureMessage` is not in `TradeManager.MailboxMessageComparator` (`TradeManager.java:203`), so
`indexOf` returns -1 and the message sorts before `AckMessage` and `PaymentReceivedMessage`. **Fix:** add it after
`DisputeClosedMessage`.

## INFO

- **COSIGNED is superseded, but the seller can still complete.** `CairnportTradeSafety.java:867/891/911` now lets a
  ruling supersede a COSIGNED NORMAL record. That fixes design-review #4, but the seller can still complete that
  normal payout, which conflicts with design-review #10 ("COSIGNED counts as live until the escrow is spent"). Both
  outcomes are allowed by the 2-of-3 model and neither pays a third party. Keep watching the chain for both, and write
  down in the design that this is accepted.
- **Multisig export after proposing.** `doCreatePayoutTx` and `createDisputePayoutTx` (`Trade.java:1458/1563`), and
  `DisputeManager.java:555`, still call `exportMultisigHex()` for FCMP++. Ask the Veylorah team to confirm that a
  multisig export or import does not wipe a proposal nonce that is still pending.
- **Unnegotiated switch.** `CairnportFcmp.ENABLED` is a JVM property that the peers never agree on. Safety rests on
  `isFcmpSet` detection, which is correct, but a peer with mixed settings fails in confusing ways.
- **Stale error text.** The `build.gradle` message still says "Phase 4".

## Questions checked that produced no finding

- **Wrong addresses, amounts or fee at Q.** The normal path uses `describeAndVerifyNormalPayout` +
  `verifyPayoutTx` + not-complete (`:1691`) + fee cap + guard. The dispute path uses `verifyPayoutTx` against the
  ruling + not-complete (`:2119`) + guard. Both are sound, apart from the fee width in M2.
- **Two different allocations co-signed.** NORMAL against a live DISPUTE is refused. An older ruling against a newer
  one is refused. A newer ruling supersedes by design.
- **Tampered co-signature at the seller.** The seller checks the proposal hash against its outstanding proposal,
  verifies the whole partial against the contract, and refuses a complete set (`:1859-1867`). See M1 for the
  arbitrator.
- **Spoofed `dispute` flag.** `dispute=true` is accepted only at the arbitrator from a trader, and `dispute=false` only
  at the seller from the buyer or the arbitrator. Either completion still needs the hash of P's own stored proposal.
- **Replayed message.** It is ignored once the payout is published. Before that, the wallet refuses it (nonce already
  used) and it gets a NACK, with no renewal while the proposal is live. See H1 for the opposite problem.
- **Arbitrator co-signs a normal payout during a dispute.** This is refused at `:1687` (`isDisputed()` is
  `>= DISPUTE_PREPARING`, so closed disputes are covered too). Remaining gaps: the race before `DisputeOpenedMessage`
  arrives, and L1.
- **Forced-renewal loops.** Neither renewal can be triggered while the proposal is live. Seller renewal is gated by the
  flag (L3). Arbitrator renewal is capped at 5 per process (M4).
- **Guard (CairnportTradeSafety).** The witness, recovery and suspension checks run before every wallet call:
  `checkCanCreateOrSign` before `transfer`, and `requireNotStoppedNow` + `checkCanCreateOrSign` before both
  `sign_multisig` calls. `recordPayout` reaches the witness before the partial or complete set leaves the node.
  Bypass: L1 only.

## Re-check of DESIGN-APPSEC-REVIEW-1

| # | Author's status | Verified in code | Notes |
|---|---|---|---|
| 1 | Open (dispute phase) | **Partly fixed** | Idle and Windows pins, reactive renewal (cap 5), `DisputeManager:1054` renews a proposal that is not live. Missing: expiry driver, renewal on start, restarts that bypass the pins. See M4 and H1. |
| 2 | Fixed | **Verified** | `checkCairnportCanSign(...,fcmp)` at `Trade:4575` skips the freshness rule. `signMultisigWithGuard` calls `requireNotStoppedNow` (`:4549`). Witness, recovery, suspension and allocation checks are kept. |
| 3 | Fixed | **Verified, with residue** | The partial is kept in `ProcessModel` and never stored as the payout. The seller renews on start. See L3 (doubled or blind renewal). |
| 4 | Open (dispute phase) | **Fixed in code; status is stale** | COSIGNED was added to the supersede rule in `checkCanCreateOrSign`, `recordPayout` and `resolvedWithEvidence`. It conflicts with #10 (see Info). |
| 5 | Partly | **Partly; the rule causes H1** | "Renew only if not live" is implemented, but the flag is never cleared after P uses its nonce. Misbehaviour is only logged. Temporary errors are dropped (M3). |
| 6 | Fixed | **Verified** | Q refuses a set that already has a hash (`:1691`, `:2119`). P refuses a "partial" that is complete (`:1863`, `:1929`). Remaining: L6. |
| 7 | Fixed | **Verified; check is weak** | No fee-estimate payout for FCMP++, and the fee is checked before signing. The bound is weak (M2). |
| 8 | Kept | **Verified** | The kept partial is resent. It skips the guard (L1). |
| 9 | Handled | **Verified** | `getTxHashes()==null \|\| isEmpty()` is treated as incomplete everywhere. |
| 10 | Noted | **Open** | The COSIGNED supersede conflicts with "live until spent". The Veylorah review is still required before mainnet. |
| 11 | Kept | **Verified, extended** | The arbitrator still needs the buyer's signed `PaymentSentMessage` (`ProcessPaymentReceivedMessage` → `verifyPaymentSentMessage`) and now also refuses during a dispute. |

## Fix order
H1 → M1 → M2 → M3 → M4, then L1–L4. Add a regression test for each:
- a bad share followed by a good share (P renews and the payout publishes);
- a permanently rejected submit, then renewal;
- a dispute co-signature with an extra output or change sent away (must be refused);
- a fee at 0.4x and at 3x the estimate (both refused);
- a NACK on a temporary error, then the co-signature is sent again.
