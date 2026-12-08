# Crypto payments, stage 5: confirmation tiers, emergency pause, market-data API, pilot

This stage was tested on the isolated testnet only (VEY FCMP++ testnet, Bitcoin regtest, Monero regtest). Nothing was run on mainnet.

**Haveno patches:**

- 0098: value-scaled confirmations and the pause hook. Applies on 0097.
- 0099: market-data API. Applies on 0098.
- 0100: tiers and pause wired to the admin's signed records, plus the review 10 fixes. Needs the admin build's 0070 (admin stage 3: multisig admin keys, emergency pause, tier records).

**Tests:**

- `tests/crypto1/stage4.py tiers`
- `tests/crypto1/pilot5.py`
- `CairnportSecurityPassTest`

## Bigger trades need more confirmations

Dave approved this on 8 Dec 2026. The seller's node releases the VEY only after the payment has enough confirmations for its size.

| Coin | Default tiers |
| --- | --- |
| BTC | 3 confirmations up to 0.05 BTC, 6 up to 0.5 BTC, 12 above |
| XMR | 10 confirmations up to 5 XMR, 15 up to 50 XMR, 20 above |

- **Admin control:** admins can replace these tiers with a signed `SET_CONFIRMATION_TIERS` record (admin build). The admin build adds these limits:
  - BTC never goes below 3 confirmations and XMR never below 10; the maximum is 100;
  - lowering any tier needs two safety admins;
  - very high tiers need a co-signature.
- **Validation:** the watcher checks the tiers again and uses the defaults if they are invalid. The node's own minimum setting always applies.
- **Locked at first check:** a trade's requirement is fixed when the seller's node first checks the trade, and stored with it. A later admin change can raise it but never lower it.
- **Splitting doesn't help:** the tier looks at everything the seller has waiting for payment in that market. Splitting a big purchase into small trades therefore doesn't lower the confirmations needed.
- **Arbitrator:** the dispute chain checks report the confirmations needed for the amount.
- **VEY side:** the escrow deposit depth was already value-scaled in Phase 3d and 4, at least 10 blocks and more for bigger trades. It is unchanged.

**Testnet results** (default tiers, open-market trades):

- 0.0605 BTC payment: released only after 6 confirmations.
- 6.15 XMR payment: released only after 15 confirmations (16 blocks mined).

## Emergency pause

The admin build provides a signed pause per market or for all markets. It ends by itself, lasts at most 6 h with one admin, and longer needs two admins. The admin build also refuses new offers and takes on a paused market.

On the payment side:

- **No automatic release** while a market is paused. The status shows PAUSED.
- **Monero re-check:** the pause is checked again right before a Monero release, because the final chain check before it takes a while.
- **Fails closed:** until the node has loaded the admin and price rules from a peer, every market counts as paused. So a pause or stricter tiers published while the node was offline cannot be missed.
- **The buyer side is not paused:** the buyer's node still marks a payment as sent, so nothing is lost. The release waits until the pause ends.

**Live pause test:** **Passed on the final combined series** (`tests/crypto1/admin2.py pause`). A fixed-price VEY/BTC trade went through these steps:

1. The deposits unlocked.
2. One SAFETY admin paused the BTC market for 20 minutes.
3. The buyer paid, and the payment reached 8 confirmations.
4. The buyer's node marked the payment sent.
5. The seller's node released nothing, and its payment status showed `PAUSED`.
6. The admin resumed the market, and the seller's node then released by itself.

## Free market-data API

This API lets price trackers and other exchanges list Cairnport's markets. It is turned on with `-Dcairnport.marketApiPort=PORT` on any Cairnport node. The operator normally runs it behind a web server with TLS.

| Endpoint | What it gives |
| --- | --- |
| `GET /api/v1/pairs` | `VEY_BTC`, `VEY_XMR` |
| `GET /api/v1/tickers` | last price, 24 h volume in VEY and in the coin, 24 h high and low, best bid and ask |
| `GET /api/v1/orderbook?ticker_id=VEY_BTC&depth=100` | bids and asks as [price, VEY quantity] |
| `GET /api/v1/historical_trades?ticker_id=VEY_BTC&limit=100` | recent trades: id, price, volumes, time |
| `GET /api/v1/markets` | Cairnport extra: each market's price mode and fixed USD price |

**Layout and data:**

- The API follows the CoinGecko exchange API layout.
- Prices are in coin per VEY, with 8 decimals.
- It serves only what the P2P network already makes public. No accounts, addresses, trade parties or trade directions are exposed, so a trade's `type` is `unknown`.
- Trade statistics are fuzzed slightly by the network for privacy (price, amount and time).
- Any peer can publish trade statistics, so trades priced more than 3 times above or below the recent median are left out.

**Protection:**

- It binds to 127.0.0.1 unless `-Dcairnport.marketApiPublic=true` is set.
- GET only.
- 60 requests per minute per address, with IPv6 counted per /64. This can be changed with `cairnport.marketApiRatePerMinute`.
- Answers are cached for 10 s, and the cache is a 64-entry LRU keyed on the normalised request.
- It serves at most 2 requests at once and 64 connections.
- A slow client is cut off after 10 s.
- Errors are not cacheable.

**Testnet results:**

- All endpoints answered with real testnet trades.
- The 61st request in a minute got HTTP 429.
- A half-sent request was cut off after about 11 s.

Example ticker:

```
{"ticker_id":"VEY_BTC","base_currency":"VEY","target_currency":"BTC","last_price":"0.00503652","base_volume":"124.307611541397",
 "target_volume":"0.62660882","bid":null,"ask":null,"high":"0.00504945","low":"0.00500366"}
```

**Note:** the outlier filter also drops real trades when a market's price jumps more than 3 times, for example on a switch between the open market and a fixed price. On the testnet, the fixed-price trades at 0.0001 BTC were dropped next to earlier open-market trades at 0.005. On mainnet, keep the fixed price close to the open-market price when switching, or expect the ticker to settle once newer trades come in.

## 50-trade pilot

**Result: 50 of 50 trades completed automatically at both ends** (`tests/crypto1/pilot5.py`). In every trade:

- the price was correct;
- the buyer's node marked the payment sent by itself;
- the seller's node released by itself after the required confirmations;
- the VEY payout was FCMP++ (rct_type 7), with the exact agreed amounts.

**The mix:** 30 fixed-price VEY/BTC trades at $10 per VEY and 20 fixed-price VEY/XMR trades at $3 per VEY, from 10.25 to 22.5 VEY each.

**API checks:** the market-data API answered at trades 10 to 50.

**Builds used:**

- **Trades 1 to 27:** a build with the admin build's stage 3 preview.
- **Trades 28 to 50:** the **final combined patch series**, applied with plain `git am` in number order from Haveno v1.13.0:
  - 0001 to 0064 and 0090 to 0093 (main);
  - admin 0065 to 0068 and 0070;
  - 0094 to 0100 (this work);
  - admin 0110 and 0111.

  On that series, unit tests pass (CairnportAdminTest 51/51, CairnportSecurityPassTest 20/20, CairnportFcmpTest 4/4), and the fixed prices were set under the new admin rules:
  - each certificate approved by two testnet root keys;
  - each switch to a fixed price co-signed by a second PRICING admin (`tests/crypto1/admin2.py`).

**Why the pilot used fixed prices only:** under the admin build's stage 3 rules, switching a market between fixed and open price needs a second admin's co-signature. The pilot therefore stayed on fixed-price markets, which needs no switching. Switching itself and open-market trades are covered by the stage 4 tests and the tier trades.

## Review

**Review 10** (`/mnt/project-files/crypto1/reviews/REVIEW-10-TIERS-API.md`): approve with fixes, no High findings. It confirmed that no release can happen with fewer confirmations than the tier for the trade's amount.

Fixed:

- **M-1:** the tiers and pause are wired to the admin records and fail closed.
- **M-2:** slow-client limits.
- **M-3:** the outlier filter.
- **M-4:** bounded, normalised cache and the statistics memo.
- **L-1:** pause re-check before a Monero release.
- **L-2:** tier by the seller's total waiting amount.
- **L-3:** IPv6 /64 buckets.
- **L-4:** one price per offer per answer.
- **L-5:** shutdown no longer builds the API.
- **L-6:** price mode shows UNKNOWN until loaded.
- **L-7:** errors are not cacheable.
- **I-3:** defaults are private.
- **I-7:** only client errors give HTTP 400.

Left open, documented:

- **L-6:** offers from banned nodes still show in the public order book. They cannot be taken.
- **I-2:** the arbitrator's Monero check uses the current tier, not the seller's locked one. It is information only.
- **I-5:** only part of the CoinGecko layout is implemented.
- **I-6:** `Access-Control-Allow-Origin: *`. The data is public anyway.
- **I-9:** the HTTP layer has no automated test. It was checked by hand on the testnet.
- **Behind a reverse proxy,** all clients share one rate bucket. Set the rate limit at the proxy.
