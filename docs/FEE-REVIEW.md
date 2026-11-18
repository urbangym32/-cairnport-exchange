# Phase 4 fee review (Haveno 0022-0028, monero-java 0002)

Isolated VEY testnet only. All numbers below are measured on the testnet
(`evidence/phase4/results.jsonl`, case `s15-fee-review`, run ids ending
`-fee0024`, `-fee0025`, `-fee0026`, `-fee0027`, and for the review fixes `-fee0029`,
`-fee0028b`, `-fee0028c`). Failed runs are kept and listed at the end. 1 VEY = 10^12 atomic units.

## Review of 76f4c40: findings and status

| # | Finding | Change (Haveno 0028) | Result |
| --- | --- | --- | --- |
| 1 | Buyer funds not released after a one-sided refund without close and restart | Once the payout confirms, a trader whose own deposit is in neither the chain nor the pool releases its deposit inputs by itself (section 4) | Seller-only and buyer-only refunds, twice each (the last on the final build): the other party's balance, available balance and reservations equal to before the trade with no close or restart (PASS) |
| 2 | Relay fee check skipped or partial when the arbitrator's in-memory record is missing | Fee and weight rebuilt from the deposit txs held unrelayed in the arbitrator's pool, compared with the verified fee saved with the trade; anything missing or different stops the trade with nothing relayed (section 3) | Rebuilt check logged for both deposits on every relay. With the maker's or the taker's saved fee removed (test hook), the arbitrator stopped before relaying and no funds moved (PASS, final build). An arbitrator restart between the two requests: Haveno removes the unfunded trade on startup, so the trade stops with nothing relayed (PASS; first run FAIL kept) |
| 3 | An earlier approval survives a later request without approval | Approvals carry role and time, expire, are used once, are revoked by an unapproved request, by a fee refusal (taker) and by cancelling the offer (section 3) | Final build: unapproved retries refused (also after a restart), approvals used once, maker expiry and cancel work (all PASS). Found and fixed on the way: a taker's failed attempt used up the maker's approval (FAIL kept) |
| 4 | Larger-trade explanation wrong | Corrected: under the defaults a top-tier deposit is refused at every trade size; the congestion runs used raised limits (section 6) | docs |
| - | Publishing a payout is not settlement | Stated in section 5 and in the limitations; not fixed: payouts are not fee-raised and wait out top-tier congestion | open |

## 1. What "top fee rate" means

The VEY daemon's `get_fee_estimate` returns one fee rate per wallet2 priority tier, in
atomic units per byte of transaction weight. On this testnet:

| Tier | wallet2 name | Rate (atomic/byte) | VEY per kB of weight |
| --- | --- | --- | --- |
| 1 | unimportant (Haveno's default when blocks are not full) | 1,200,000 | 0.0012 |
| 2 | normal | 4,500,000 | 0.0045 |
| 3 | elevated | 18,000,000 | 0.018 |
| 4 | priority ("top fee rate") | 230,000,000 | 0.23 |

The top tier is about 190 times tier 1. A transaction's fee is its rate times its weight.
Weight is larger than the byte size for transactions with more than two outputs (the
bulletproof "clawback"): a deposit with 1 input and 3 outputs is 1,655 bytes but
2,116 weight units; with 2 inputs it is 2,336 bytes and 2,795 weight units.

0022 used the top tier whenever the pool held a block of transactions. 0023 replaced
that rule: a deposit now uses the **lowest tier whose rate beats the "clearing rate"**,
the fee per byte of the transaction at one block's depth when the pool is sorted by fee
per byte. Only when nothing beats the clearing rate (every pending transaction already
pays the top tier, as in the s8a load) does it use the top tier, where equal rates are
mined first come, first served. With less than one block pending (0025: measured against
the median block weight, 300,000), it uses the default tier.

### Measured trades

| Run | Trade amount | Each security deposit (agreed = in escrow) | Deposit tx (inputs, bytes, weight) | Tier, rate | Deposit fee | Fee as % of own deposit |
| --- | --- | --- | --- | --- | --- | --- |
| no load, quote-fee0024 | 6.91 | 1.0365 | seller 1 in, 1,655 B, 2,115 w; buyer 1 in, 1,656 B, 2,116 w | 1, 1.2M | 0.002538 / 0.0025392 | 0.24% |
| load cooperative, load-fee0026 | 7.23 | 1.0845 | both 1 in, ~1,657 B, ~2,117 w | 4, 230M | 0.48668 / 0.48737 | 44.9% |
| load arbitrated, load-fee0026 | 7.27 | 1.0905 | seller 1 in, 2,114 w; buyer 2 in, 2,336 B, 2,796 w | 4, 230M | 0.48622 / 0.64308 | 44.6% / 59.0% |
| load restart, load-fee0026 | 7.29 | 1.0935 | seller 1 in, 2,117 w; buyer 2 in, 2,335 B, 2,795 w | 4, 230M | 0.48691 / 0.64285 | 44.5% / 58.8% |
| s8a final0022b (0022, before the review) | 6.87 | 1.03 (escrow got 0.54) | 1 in, ~2,117 w | 4, 230M | 0.48691 each | 47% |

So the concern was right: at the top tier a deposit costs about 0.49 VEY (one input)
to 0.64 VEY (two inputs), around half of a 1.08 VEY security deposit at this trade size.

## 2. Who pays the deposit fee

**Before this review (Haveno as shipped, and 0022):** the deposit fee was deducted from the
depositor's own security deposit inside escrow (`setSubtractFeeFrom(0)`; escrow received
`trade amount + security deposit - fee`). In s8a final0022b the seller's deposit in escrow
was 0.5385 VEY instead of 1.03. The trade amount was not touched, and the payout was
"agreed terms minus own fee", but the agreed security deposit was not intact.

**Since 0023:** the depositor's wallet pays the fee **on top** of the agreed amount. Escrow
receives exactly `trade amount + agreed security deposit` (seller) or `agreed security
deposit` (buyer). The arbitrator verifies that exact amount. Checked on every trade in
s15 (row "escrow holds the agreed security deposits", PASS on all 12 trades, including the
three under load). `-Dcairnport.depositFeeOnTop=false` restores the old behaviour.

**Payout fee:** unchanged. It is split equally between buyer and seller, so each recipient
gets exactly `agreed amount - own half of the payout fee` (`payout_check`, PASS on every
completed trade). The payout fee is about 0.0027 VEY without load and 0.0102 VEY under
load (Haveno's default priority picks tier 2 when blocks are full). It is capped at
0.05 VEY by `-Dcairnport.maxPayoutFee`.

## 3. Fee quote, approval and limits (0023, 0026)

- **Quote:** gRPC `Trades.GetDepositFeeQuote(amount, as_seller, security_deposit_pct)`. It returns the
  tier, the rate, the clearing rate, the pool backlog, and a **dry-run fee and weight**.
  The dry run builds the deposit-shaped transaction from the user's own spendable inputs,
  without relaying or freezing anything. It also returns the configured limit. (0026: the first
  quote used a fixed 2,200-weight estimate, and a seller whose wallet needed 7,562 weight was
  refused; FAIL kept.)
- **Approval:** `TakeOfferRequest.approved_max_deposit_fee` and
  `PostOfferRequest.approved_max_deposit_fee` hold the ceiling the user approved after
  seeing the quote. With `-Dcairnport.requireDepositFeeApproval=true` (default), a deposit with
  no approval is refused.
- **Approval rules (0028, review of 76f4c40).** Before 0028 an approval was kept per offer
  with no expiry, and a request without an approval left an earlier one in place, so a retry
  could reuse earlier consent. Now:

  | Event | Taker approval | Maker approval |
  | --- | --- | --- |
  | Set | by each `TakeOffer` request; it replaces any earlier one | by `PostOffer` for that offer |
  | Request without approval (absent or 0) | **revokes** any earlier approval for the offer | the offer has none |
  | Expiry | `-Dcairnport.takerApprovalTtlSec`, default 600 s | `-Dcairnport.makerApprovalTtlSec`, default 24 h |
  | Deposit created within the limit | consumed (used once) | kept until the deposit is committed |
  | Deposit committed (relayed by the arbitrator) | - | consumed (used once) |
  | Attempt fails before the deposits are relayed | the next request sets or revokes it | kept (the deposit was never committed, so the consent was not used) |
  | Deposit refused by a fee limit | revoked; a retry needs a new approval | unchanged (the fee was above it, so it was not used) |
  | Offer cancelled | - | revoked |
  | Restart | kept with its creation time, so expiry still applies; approvals saved before 0028 (no role or time) are dropped | same |

  Measured on the final 0028 build (`p4-s15-approval-fee0028c`, all PASS):

  | Case | Result |
  | --- | --- |
  | a. Take approved at 1 atomic unit, refused by the fee limit; retry without approval | refused ("exceeds the limit"), approval revoked; retry refused ("needs the user's approval") |
  | b. Approved take fails (arbitrator offline); retry without approval | approval stored with role and time; retry refused and the stored approval revoked |
  | c. As b, with a taker restart in between; then a fresh approval | approval still stored after the restart; unapproved retry refused; fresh approval takes the offer, the taker's approval is used up, the maker's approval is used up when its deposit is committed; payout amounts exact |
  | d. Maker approval lifetime set to 60 s, take after 90 s | stopped before the maker's deposit; maker logs the expiry |
  | e. Maker cancels the offer | its approval is removed |

- **Limits:** a deposit is created only if its **actual** fee is at or below
  `min(approval, -Dcairnport.maxDepositFee [default 0.05 VEY], -Dcairnport.maxDepositFeePct
  [default 2%] x trade amount)`.
- **Pause:** if the fee is over the limit, the deposit is never sent to the arbitrator.
  Its inputs are released, the trade stops with a message showing the fee and the limit,
  and the offer stays open. The user can re-quote, raise the approval or the limits, and
  take again. Haveno has no "paused trade" object; the trade simply was never committed.
  Measured: no approval (refused), approval below the fee (refused), and the default limits
  under load (0.487 VEY > 0.05 VEY, refused). In each case the buyer's balance and
  reservations were unchanged and the offer was still open (all PASS). After the user raised
  the limits to 1 VEY and 20% and approved each quote plus 25%, three trades funded under load.
- **Relay-time re-check:** the arbitrator relays both deposits together. Right before relaying,
  it re-reads the pool. If either deposit would now sit below the clearing rate (and is not
  at the top tier), neither is relayed and the trade stops (0023).
  **Fixed in 0028 (review of 76f4c40):** 0023 read each deposit's fee and weight from an in-memory
  map. After an arbitrator restart between the two deposit requests, a missing maker record
  skipped the check, and a missing taker record left that deposit out. Since 0028 the
  arbitrator first submits both deposits to its daemon without relaying them. It then reads each
  deposit's fee and weight from the transaction in its pool and compares the fee with the fee it
  verified and saved for that depositor (saved with the trade, so it survives a restart). If either
  deposit is missing from the pool, has no fee or weight, has no saved fee, or the fees differ,
  both are flushed and nothing is relayed. The clearing rate is computed without the two deposits.

  Measured: every relay in the review runs logged both rebuilt records (4 of 4 lines in the fee0029
  runs). With `-Dcairnport.test.dropDepositFeeRecord=maker` or `=taker` on the arbitrator, the take
  failed with "no verified fee recorded for the maker (taker) deposit ... neither deposit was
  relayed"; the taker's funds were unchanged and the maker's offer was open again with its funds
  (`p4-s15-droprecord-*-fee0028b` and `-fee0028c`, PASS). An arbitrator restart while the taker held
  its deposit request (`p4-s15-arbrestart-fee0029b`): on startup Haveno removed the arbitrator's
  unfunded trade, the taker's late request was refused, nothing was relayed and no funds moved (PASS).

## 4. One deposit committed, the other not

Haveno submits both deposits to the arbitrator's daemon without relaying them, and then
relays them together. If either submit fails, both are flushed. So a fee rise before that
point cannot leave one deposit committed. Each trader also re-publishes its own deposit
for redundancy. A one-sided escrow can still arise after relay, for example if one deposit
is double-spent before it confirms or is dropped from every pool.

Recovery (0027): Haveno already lets a trader open a dispute when one deposit has unlocked
and the other is missing. Haveno's standard ruling, however, pays the trade amount plus the
winner's deposit to the winner, and the loser's deposit back to the loser, even when the
loser's deposit never reached escrow. That over-allocates, and the arbitrator's payout is
refused (s15 oneside-fee0026, FAIL kept; no funds moved). With 0027, when only the winner
funded the escrow, the whole escrow balance returns to that party, which pays the payout
fee. Nothing is left locked, and the party whose deposit never committed loses nothing.

Measured on 0027 (`p4-s15-oneside-fee0027b`; the arbitrator and the taker ran with the test
flag `-Dcairnport.test.relayOnlyMakerDeposit=true`, so only the seller's deposit was relayed):

- Only the seller's deposit was on chain, and the buyer's never existed (PASS).
- The seller, who funded the escrow alone, opened a dispute once its wallet saw its deposit
  unlocked (PASS).
- The arbitrator ruled for the seller. The seller received 8.0366688 VEY, which is the escrow
  of 8.0385 VEY minus the 0.0018312 payout fee. The buyer received 0 (PASS).
- The same 0027 arbitrator also refunded the stuck one-sided trade from the fee0026 run:
  8.0136688 of 8.0155 VEY (PASS).
- The buyer's never-relayed deposit was still counted by its wallet right after the refund
  (FAIL row kept). After the buyer closed the trade and its node restarted, its balance and
  reservations were exactly as before the trade (PASS). Release without that restart was not shown.

**Fixed in 0028 (review of 76f4c40): automatic release.** The cause of that FAIL: the trade stays
open on the side whose deposit never committed (Haveno keeps it until the user closes it), and an
open trade's deposit inputs stay frozen and counted as reserved. Since 0028, once the payout is
confirmed, each trader checks its own deposit against the daemon. If the deposit is neither in
the chain nor in the pool, the payout cannot depend on it, so its inputs are no longer reserved:
Haveno thaws them, re-checks the wallet's spent flags against the daemon, saves the wallet and
updates the balance. This runs on every new block and wallet poll, with no close or restart.

Measured on 0028 with both cases (test flag `-Dcairnport.test.relayOnlyDeposit=maker|taker` on all
three nodes; the party whose deposit is dropped also skips its own re-publish):

| Run | Committed | Refund | Other party's funds without close or restart |
| --- | --- | --- | --- |
| `p4-s15-oneside-seller-fee0029` | seller only (maker, 6.61 VEY trade) | seller 7.5996652 of 7.6015 escrow, minus 0.0018348 payout fee; buyer 0 (PASS) | buyer's balance, available balance and reservations equal to before the trade by the time the refund unlocked; release logged (PASS) |
| `p4-s15-oneside-buyer-fee0029` | buyer only (taker, 6.63 VEY trade) | buyer 0.992664 of 0.9945 escrow, minus 0.001836 payout fee; seller 0 (PASS) | seller's balance, available balance and reservations equal to before the trade by the time the refund unlocked; release logged (PASS) |

| `p4-s15-oneside-seller-fee0028c` (final build) | seller only (6.21 VEY trade) | seller 7.1396688 of 7.1415 escrow, minus 0.0018312 payout fee; buyer 0 (PASS) | buyer's funds as before the trade; release logged (PASS) |
| `p4-s15-oneside-buyer-fee0028c` (final build) | buyer only (6.23 VEY trade) | buyer 0.93267 of 0.9345 escrow, minus 0.00183 payout fee; seller 0 (PASS) | seller's funds as before the trade; release logged (PASS) |

In all four runs the trade of the party without a committed deposit stayed open
(`ARBITRATOR_PUBLISHED_DEPOSIT_TXS`, payout `PAYOUT_UNLOCKED`) while its funds were already free.

## 5. Payouts under sustained congestion (s15 load-fee0026)

Load: top-tier self-transfers keep every block full (13 of 13 loaded, 1,727 sends).
Three trades funded under that load, and each deposit unlocked. Then, with the load still running:

| Payout | Published | Recipient amounts | Confirmed during 15 more minutes of load | After load stopped |
| --- | --- | --- | --- | --- |
| Cooperative | yes, no dispute | buyer 8.309424, seller 1.079424 = agreed minus 0.005076 each (PASS) | no | unlocked (PASS) |
| Arbitrated (buyer wins) | yes | buyer 8.35541275, seller 1.08541275 = ruling minus 0.00508725 each (PASS) | no | unlocked (PASS) |
| Seller killed and restarted after payment sent | yes, no dispute | buyer 8.37841725, seller 1.08841725 (PASS) | no | unlocked (PASS) |

**Publishing a payout is not settlement.** None of the three payouts confirmed while the load
ran (15 minutes observed). Until a payout confirms (and unlocks after 10 blocks), the trade is
not settled: the escrow is spent by a transaction that sits in the pool and the recipients cannot
spend the funds. Under a longer top-tier load the payout would wait for as long as the load
lasts. All three confirmed and unlocked only after the load stopped. In Haveno's trade state this
is `PAYOUT_PUBLISHED`, which comes before `PAYOUT_CONFIRMED` and `PAYOUT_UNLOCKED`; only the
last one means the recipients have their money.

Funding source: the payout fee comes out of escrow, split equally. The deposit fees were
paid on top by each depositor (section 2). Payouts pay Haveno's default fee (tier 2 under
load, about 0.0102 VEY), so they wait behind top-tier traffic. They are signed and published,
the escrow is spent, and only their confirmation waits. They are not raised to the top tier,
because that would cost about 0.5 VEY out of the recipients' amounts and exceed the 0.05 VEY
payout cap.

## 6. Small trades and a minimum trade size (s15 small-fee0026, no load)

| Trade | Security deposits | Maker + taker fee | Deposit fees (buyer / seller) | Payout fee | Miner fees % of amount | All fees % |
| --- | --- | --- | --- | --- | --- | --- |
| 0.10 | 0.1 / 0.1 | - | 0.0033528 quoted for the buyer | - | refused: above 2% (0.002) | - |
| 0.26 | 0.1 / 0.1 | 0.00169 | 0.0033528 / 0.002532 | 0.0027132 | 3.31% | 3.96% |
| 0.51 | 0.1 / 0.1 | 0.003315 | 0.0033516 / 0.0025356 | 0.0027084 | 1.69% | 2.34% |
| 1.01 | 0.1515 / 0.1515 | 0.006565 | 0.003354 / 0.0033516 | 0.0027144 | 0.93% | 1.58% |
| 2.01 | 0.3015 / 0.3015 | 0.013065 | 0.002538 / 0.0033564 | 0.002712 | 0.43% | 1.08% |
| 5.01 | 0.7515 / 0.7515 | 0.032565 | 0.0033528 / 0.0033552 | 0.0027108 | 0.19% | 0.84% |

Miner fees are close to a fixed 0.009 VEY per trade without load (two deposits and one
payout). Under top-tier load they are about 0.97-1.29 VEY per trade (two deposits at 0.49-0.64
each, plus the payout).

**Proposed minimum trade size:** **1 VEY**. At 1 VEY, miner fees are under 1% and all fees
under 1.6% without load. The minimum is a recommendation and is not yet enforced in the code.

**Correction (review of 76f4c40).** An earlier version of this section said that a top-tier
deposit passes the default limits for trades of about 25-32 VEY or more. That was wrong. The
default limit is the **lower** of 0.05 VEY and 2% of the trade amount, so it is never above
0.05 VEY. A top-tier deposit fee of 0.49-0.64 VEY is therefore refused at **every** trade size
under the default settings. A larger trade only raises the 2% part, not the 0.05 VEY cap.

| Setting | Limit for a deposit | Top-tier deposit (0.49-0.64 VEY) |
| --- | --- | --- |
| Defaults (`maxDepositFee` 0.05 VEY, `maxDepositFeePct` 2%) | 2% of the amount below 2.5 VEY, 0.05 VEY above | refused at every trade size; the trade stops before funds are committed |
| Raised for the s15 congestion tests (`maxDepositFee` 1 VEY, `maxDepositFeePct` 20%, approval = quote x 1.25) | 20% of the amount below 5 VEY, 1 VEY above | allowed from about 2.5-3.2 VEY of trade amount |

So, in normal operation (defaults), trading pauses during top-tier congestion. The s15 load
runs that funded trades under congestion used the raised settings above, which an operator
would have to set and each user would have to approve. They show the mechanics under load, not
the default behaviour.
Haveno's own minimum is 0.05 VEY, and its minimum security deposit is 0.1 VEY.

## Failed runs kept

Review fixes (0028, runs `-fee0029`, `-fee0028b`, `-fee0028c`):

- arbrestart-fee0029: the taker held its deposit request for 240 s, longer than Haveno's 180 s
  protocol timeout, so the trade timed out before the relay step (coverage FAIL; nothing relayed).
  The same run's funds check compared the maker's balance alone and FAILED, because the maker's
  offer re-opens after a failed take and its funds are reserved for it again; totals were unchanged
  (correction row PASS). Rerun with a 150 s hold and a kill instead of a graceful stop (fee0029b):
  on restart Haveno removes the arbitrator's unfunded trade, so the trade stops with nothing relayed.
  The relay step is therefore not reachable after an arbitrator restart; the missing-record path was
  tested directly instead (droprecord).
- approval-fee0029: the test took offers before they were on the buyer's book, and the maker's
  offers did not reappear after its restart (test design; 5 FAIL rows). approval-fee0029b: Haveno
  answered "temporarily unavailable" and limited TakeOffer to 3 calls a minute (test retries; 5 FAIL
  rows).
- approval-fee0028b: **a real bug.** A taker's attempt that failed after the maker had created its
  deposit used up the maker's approval, so the next, approved take failed (FAIL kept). Fixed in the
  final 0028 build: the maker's approval is consumed only when its deposit is committed.

Fee review (0022-0027):

- s8a final0021: deposits at the default tier were starved for an hour (fixed by 0022).
- s8a final0022: same-amount trade refused (harness). final0022b: the generator's wallet-rpc
  crashed, so the in-run payout did not unlock (harness).
- s15 oneside-fee0024: the arbitrator-only fault did not hold, because the taker re-publishes
  its deposit; then the test did not mine (test bug). 0024 now also stops the re-publish under
  the test flag.
- s15 small-fee0024: the backlog was measured against the last block weight, so on a quiet
  chain two pending deposits raised the tier (fixed by 0025). Costs from that run are not used.
- s15 load-fee0024: the seller's deposit (7,562 weight) was refused against an approval based on
  a 2,200-weight estimate (fixed by the 0026 dry-run quote).
- s15 oneside-fee0026: the seller could not open a dispute at once (Haveno: deposits pending),
  and Haveno's ruling over-allocated the one-sided escrow (fixed by 0027).
- s15 small 0.10: refused by the 2% limit. This is expected behaviour; it is recorded as a FAIL row
  because the trade did not start.

## Remaining limitations

- Top-tier deposits are expensive on VEY (about 190 times tier 1). The limits stop a trade
  instead of overpaying, but a user who raises them pays about 45-60% of a 1 VEY-scale deposit.
- **Settlement under congestion is not established.** Payouts are not fee-raised. Under sustained
  top-tier load they are published but confirm only when the load eases (s15: none confirmed during
  15 minutes of load). Funds are out of escrow but not spendable, and a trade is not settled until
  its payout unlocks.
- Under the default limits, trading pauses during top-tier congestion at every trade size (section 6
  correction). Trades funded under load in s15 used raised limits.
- A deposit that ties at the top tier relies on first-come-first-served ordering among equal
  rates. Traffic paying the top tier for longer than the pool expiry (3 days) could still delay it.
- The quote is a dry run. Between quote and deposit the pool can change, and the approval is
  checked against the actual fee, so the trade may stop and need a re-quote.
- The one-sided refund and the automatic release were tested with an injected fault (test flag),
  not with a real double spend or a deposit dropped from every pool.
- After the release, a copy of the never-committed deposit could in principle still be mined if
  some other node kept it in its pool; it would send funds to an escrow that has already been paid
  out. The release does not spend the freed inputs to invalidate such a copy. Not tested.
- An arbitrator restart between the two deposit requests stops the trade (Haveno removes the
  unfunded trade on startup), so the rebuilt relay check cannot be shown after a restart; it is
  shown on every relay, and its fail-closed path with an injected missing record.
- Expired approvals stay in the approvals file until that offer id is used again; they are never
  accepted (the expiry is checked on use).
- When a maker's approval has expired, the taker only sees a protocol timeout or a generic peer
  error, not the reason (the maker's log has it).
- A maker approval has no gRPC call to renew it; after it expires or is used, the maker must cancel
  and post the offer again.
- The 1 VEY minimum is a proposal and is not enforced.
- The load tests ran with one load pattern (top-tier self-transfers from one wallet) on a
  two-node testnet. Real congestion has mixed fee rates, where the clearing-rate rule picks a
  cheaper tier; that mix was not tested.
