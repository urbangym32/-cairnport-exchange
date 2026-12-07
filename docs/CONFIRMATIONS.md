# Deposit confirmation threshold (R9): formula, assumptions, limits

**Summary.** Cairnport holds a trade's deposits as not yet usable until they
reach a per-trade confirmation threshold. The threshold is a configured
operator setting chosen to make a deposit reversal cost more than the trade is
worth. It is **not** a guarantee of finality. VEY has no finality: any number
of blocks can be replaced by a longer chain if an attacker has enough hash
power. Cairnport therefore also watches for reorganisations and suspends
affected trades.

## Formula

```
required = max(MIN, ceil(MULTIPLE × escrow ÷ block_reward))
```

| Symbol | Meaning | Default | Setting |
|---|---|---|---|
| `escrow` | Total VEY locked by both deposits (trade amount + both security deposits), atomic units | per trade | n/a |
| `block_reward` | Reward of the chain tip block when both deposits are first seen, atomic units | read from the daemon | n/a |
| `MULTIPLE` | How many times the escrow an attacker should have to give up in block rewards | 2 | `-Dcairnport.securityMultiple` |
| `MIN` | Floor, equal to Haveno's normal unlock depth | 10 | `-Dcairnport.minConfirmations` |
| `CAP` | Most confirmations a trade may need (about one day at 2-minute blocks) | 720 | `-Dcairnport.maxConfirmations` |

Both `escrow` and `block_reward` are in VEY, so the exchange rate cancels.
Integer arithmetic only (`CairnportTradeSafety.computeRequiredConfirmations`). Outputs for sample values,
including a 20,000 VEY trade refused above the cap, are in `evidence/phase4/confirmation-formula.txt`.

The requirement is computed **once**, when both deposits are first known, and
stored in the trade's guard record (`requiredConfirmations`, `escrowAmount`,
`blockRewardAtCalc`). It does not change later even if the reward changes.
Above `CAP`, the trade never unlocks; the stored record says so.

### Worked example: 58

On the isolated testnet the reward is about 35.157 VEY per block. A
1,000 VEY escrow needs `ceil(2 × 1000 ÷ 35.157) = ceil(56.89) = 57`. It needs
58 whenever the reward is at least 34.483 VEY (2000/58) and below 35.088 VEY (2000/57); for example the Phase 3d run `d1` measured a reward of 34.4988 VEY and got 58 for 1,000 VEY. The
58 figure is therefore an output of the formula at one reward level, and it
moves with the reward, the escrow size and the settings. Operators should treat whatever number the
record shows as a configured threshold.

## Assumptions (all unverified for mainnet)

1. **Rational attacker.** The formula only prices the block rewards an
   attacker forgoes by mining a private chain. It ignores rented hash power
   costs (which can be lower than the rewards if rental markets are deep), and
   an attacker who values harming the exchange more than profit.
2. **Honest-majority approximation.** It assumes the attacker must mine
   roughly as many blocks as the honest chain. An attacker with more than 50%
   of hash power can reverse any depth given time.
3. **Reward is a fair proxy for hash cost.** True when mining is competitive.
   VEY's mainnet hash rate and rental prices were not measured (live network
   access was out of scope), so `MULTIPLE` = 2 is a placeholder to review.
4. **Block time.** The 720 cap assumes ~2-minute blocks (about one day).
5. **One trade at a time.** An attacker reversing several trades in the same
   blocks gains their total; the per-trade formula does not account for that.
   Operators should also limit the total escrow open at once.

## Reorganisation handling

- Each deposit's block hash and height are recorded when it first confirms.
- Two checks compare it with the main chain. The wallet-based check runs when
  Haveno reads the trade wallet's transactions. The daemon-only check (patch
  0011) runs at the start of every trade poll and before the buyer's
  payment-sent and the seller's payment-received confirms, and needs no open
  wallet. If the block is no longer on the main chain (different hash at that
  height, or the deposit is unconfirmed again or missing), the trade's
  `settlementSuspended` flag is set with the reason, and the reorg is counted.
  Before 0011 only the wallet-based check existed, and in the Haveno scenario
  it did not fire within 15 minutes of a reorg (s6 runs 4 and 8, FAIL rows kept).
- While suspended: if the deposits have not yet unlocked, they do not unlock.
  If they had already unlocked, Haveno's trade phase stays "unlocked" (Haveno
  phases never move backwards), but the buyer cannot confirm payment sent, the
  seller cannot confirm payment received, and no payout is created or signed.
- Settlement resumes automatically only after every deposit is back on the
  main chain and has again reached the stored requirement, counted from its
  new block.
- Tested on the testnet with a competing chain from node B (see
  `docs/PHASE4-RESULTS.md`). The Haveno scenario detaches tens of blocks; the
  wallet-layer test `review_fixes.py deepreorg` detaches at least 300. Deeper
  reorgs were not tested, and a reorg that races a payout broadcast was not
  tested.
- Wallets stop syncing at a reorg deeper than 100 blocks (wallet2
  `max-reorg-depth`). Recovery is an operator action: rescan, reopen, fresh
  multisig export. See REVIEW-FIXES section 1.
