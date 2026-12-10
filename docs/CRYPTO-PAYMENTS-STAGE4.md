# Crypto payments, stage 4: fixed or market price per market

This stage was tested on the isolated test network only: VEY FCMP++ testnet, Bitcoin regtest and Monero regtest. Nothing was run on mainnet.

Haveno patches:

- **0094:** policy pricing.
- **0095:** watch-key methods for the settings screen.
- **0096:** fixes from review 8.
- **0097:** fixes from review 9.

Tests are in `tests/crypto1/stage4.py`. The test price feed is `tests/crypto1/fakeprices.py`.

> **Updated design (second sweep P-3, P-4, P-9 and review R4).** This page records stage 4 as built and tested. Three
> things have changed since, and the sections below are updated where they differ:
> - **No single price feed.** Fixed prices are converted only with Cairnport's own price nodes, pinned in the build
>   (`CairnportPriceQuorum.PRICE_NODES`). A coin's USD price counts only when at least two different hosts answer with
>   fresh prices that agree within 1% and are a majority of the fresh answers; the median of those is used. Haveno's
>   public price nodes and its clearnet fallbacks are never used, and `--providers` works only in the isolated test
>   harness. One wrong price node can only stop fixed-price trading, never move the price. Pin three or more price nodes:
>   with two, one that is down stops every fixed-price market. None are pinned yet, so fixed-price markets cannot be
>   priced until a build pins them (release blocker).
> - **The arbitrator's price is final.** The arbitrator sets the trade price from its own policy price, and the maker and
>   taker adopt it. Each node accepts a price only within the price quorum's own spread (1%) of its own figure, so honest
>   nodes that polled the price nodes a minute apart do not fail takes. A price a modified client sends never becomes the
>   trade price.
> - **A waiting price change holds its market.** A price or mode change that waits for a second admin is public, so its
>   market takes no new offers or takes while it waits. It can wait at most 6 hours (then it must be signed again), and
>   one admin can start at most one such hold a day. Price, mode and fee records may be dated at most 60 seconds ahead.

## What happens now

The operator chooses, per market (VEY/BTC and VEY/XMR), either **fixed price** or **open market**. The choice is a signed admin record (`SET_MARKET_POLICY`, from the admin build) and is logged.

### Fixed price

The admin sets a USD price per VEY, for example $10.

- **Sellers choose only the quantity.** The app makes the offer itself. It is market-based, its margin is 0, and it carries the admin record's hash (`cairnport.policy`).
- **A seller's own price is refused**, and so is a margin or a trigger price.
- **How the price is worked out:** the price in the payment coin is the USD price divided by that coin's USD price, as the pinned price nodes agree on it (see the note at the top; at stage 4 this was one price feed).
  - Monero: the agreed USD price.
  - Bitcoin: each price node's USD price ÷ its BTC-per-Monero price, then agreed across the price nodes.
  - The result has 8 decimals, rounded half up.
- **Example:** at $10 per VEY and BTC at $100,000, the price is 0.00010000 BTC per VEY.
- **Feed limits:** each price node's answer must be at most 10 minutes old. For BTC, the two feed entries must be within 2 minutes of each other. If either rule fails, nothing is priced and no offer can be made or taken.
- **Price floor:** a price below 400 units (0.00000400 coin per VEY) is refused. Below that, one rounding step is more than 0.25%. Example: with BTC at $100,000, the lowest workable price is $0.40 per VEY.
- **Three-way price check:** the arbitrator works out the trade price from the USD price itself, and that price is final. The maker and the taker each accept it only if it is within 1% (the price quorum's spread; 0.5% at stage 4) of their own figure.
- **Who checks the offer:** the maker, the taker and the arbitrator all check it against the market's current record, at placement, at take and when the arbitrator signs. This closes review A2-02.

### Open market

Sellers set their own price, as before. Market-based offers are refused, because VEY has no outside market price.

### Switching modes or changing the price

- **Open offers made under the old record expire.** The maker's node removes its own offers. Other nodes take them out of their offer book. Nobody can take one, because every check refuses it.
- **Accepted trades keep their agreed price.**
- **A take still in progress when the switch lands fails** before any deposit, so no off-policy price is possible. The buyer can take a new offer.
- **Nodes that are behind** keep offers that name a record they haven't counted yet aside, and retry them once the record arrives. They don't drop them.
- **Until the price rules are loaded,** strict checks refuse every offer on a Cairnport market. "Loaded" means the first admin recount has happened after the node received network data from a peer.

## Testnet results

On the first build (0094 + 0095), all four trades completed automatically at both ends:

- fixed VEY/BTC;
- fixed VEY/XMR;
- price switch, $10 to $12;
- open market.

Two checks failed. The buyer's book still showed an offer made under the old price, which became review finding M-1, now fixed. The second was the missing-feed check, a test timing issue explained in the next section.

On the fixed build (0094 to 0097, run together with the admin build's 0065 to 0067 and 0110), all checks pass:

| Case | What was checked | Result |
| --- | --- | --- |
| Fixed VEY/BTC, $10 per VEY | A seller's own price is refused. The quantity-only offer is priced at 0.00010000 BTC on both sides. Paid, marked sent and released automatically after 3 confirmations. FCMP++ payout with the exact amounts. | PASS |
| Fixed VEY/XMR, $3 per VEY | Priced at 0.02000000 XMR. Marked sent automatically. The arbitrator's proof check passes. Released after 10 confirmations. | PASS |
| Price switch, $10 to $12 | The old offer is removed by the maker and is gone from the buyer's book. The trade accepted before the switch keeps 0.00010000. A new offer is priced at 0.00012000. Both trades complete automatically. | PASS |
| Switch to open market | Fixed-price offers are removed. A feed-based price is refused. The seller's own price (0.005) is used, and the trade completes automatically. | PASS |
| BTC price missing from the feed | No fixed-price offer can be made. | PASS |

The test run left the payment status it read at each step (from the admin build's GetPaymentStatus) in
`/mnt/project-files/admin-user/stage2/e2e/` for the admin build.

The missing-feed check failed on the first build because a Haveno client keeps the last price it saw when an entry drops out of the feed, and the test waited only 60 s. With the new 2-minute USD/BTC rule, that stale entry is refused, and the test now waits 200 s.

## Reviews

- **Review 8** (`/mnt/project-files/crypto1/reviews/REVIEW-8-STAGE4.md`): approve with fixes, no High findings. Fixed: M-1, L-1, L-2, L-3, L-4, I-1, I-2 (trigger price), I-3, and I-4 (tests).
- **Review 9** (`REVIEW-9-STAGE4-FIXES.md`): approve with fixes. It found no new path to an off-policy trade and no deadlock. Fixed: N-1 (rescan the network's offers on a policy change), N-2 (book-side mismatches are retried), N-3 (rules load only after network data from a peer), N-4 (the offer book starts the watch too), and the log noise.

### Left open, documented

- **L-5:** a take in progress during a switch fails rather than keeping its price. This is the safe direction.
- **N-5:** the feed age is checked against the local clock. The 2-minute BTC/USD rule assumes the price node stamps both entries in the same fetch. Check this on Cairnport's real price node before mainnet.
- **N-6:** the price floor leaves 0.25% of the 0.5% tolerance for feed differences between nodes. The admin price screen should warn about the floor (passed to the admin build).
- **"% from market" column:** in the desktop app it means nothing for fixed-price offers, because it compares against the feed's Monero price. Passed to the admin build.
- **Feed lag risk:** on a fixed-price market the seller can't set a margin, so the seller carries the price nodes' lag of up to 10 minutes.
- **BTC/USD through Monero (still open, price-node side):** the price nodes derive BTC/USD through two XMR markets. Have them read BTC/USD directly before mainnet.
- **Monero account type:** `setXmrWatchKey` does not check that the payment account is a Monero account. The settings screen offers it only on Monero accounts.

## Legal notes (notes only)

The fixed-price rule (the operator sets the price, sellers choose only the quantity) still needs a lawyer's view in whichever country the operator is in. Dave decided that no regulatory work is needed now.
