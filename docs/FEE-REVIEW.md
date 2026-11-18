# Phase 4 fee review (Haveno 0022-0027, monero-java 0002)

Isolated VEY testnet only. All numbers below are measured on the testnet
(`evidence/phase4/results.jsonl`, case `s15-fee-review`, run ids ending
`-fee0024`, `-fee0025`, `-fee0026`, `-fee0027`). Failed runs are kept and listed
at the end. 1 VEY = 10^12 atomic units.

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
  no approval is refused. Maker approvals are saved per offer, so they survive restarts.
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

## 5. Payouts under sustained congestion (s15 load-fee0026)

Load: top-tier self-transfers keep every block full (13 of 13 loaded, 1,727 sends).
Three trades funded under that load, and each deposit unlocked. Then, with the load still running:

| Payout | Published | Recipient amounts | Confirmed during 15 more minutes of load | After load stopped |
| --- | --- | --- | --- | --- |
| Cooperative | yes, no dispute | buyer 8.309424, seller 1.079424 = agreed minus 0.005076 each (PASS) | no | unlocked (PASS) |
| Arbitrated (buyer wins) | yes | buyer 8.35541275, seller 1.08541275 = ruling minus 0.00508725 each (PASS) | no | unlocked (PASS) |
| Seller killed and restarted after payment sent | yes, no dispute | buyer 8.37841725, seller 1.08841725 (PASS) | no | unlocked (PASS) |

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
under 1.6% without load. The default 2% deposit-fee limit also pauses itself under
congestion: a top-tier deposit (0.49-0.64 VEY) passes the 2% limit only for trades of about
25-32 VEY or more. Below that, trades stop before funds are committed until fees fall or the
user raises the limit. The minimum is a recommendation and is not yet enforced in the code.
Haveno's own minimum is 0.05 VEY, and its minimum security deposit is 0.1 VEY.

## Failed runs kept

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
- Payouts are not fee-raised. Under sustained top-tier load they confirm only when the load
  eases. Funds are already out of escrow but not yet spendable.
- A deposit that ties at the top tier relies on first-come-first-served ordering among equal
  rates. Traffic paying the top tier for longer than the pool expiry (3 days) could still delay it.
- The quote is a dry run. Between quote and deposit the pool can change, and the approval is
  checked against the actual fee, so the trade may stop and need a re-quote.
- The one-sided refund was tested with an injected fault (test flag), not with a real double
  spend.
- The 1 VEY minimum is a proposal and is not enforced.
- The load tests ran with one load pattern (top-tier self-transfers from one wallet) on a
  two-node testnet. Real congestion has mixed fee rates, where the clearing-rate rule picks a
  cheaper tier; that mix was not tested.
