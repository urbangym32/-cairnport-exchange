# Crypto payments, stage 1: Bitcoin and Monero as payment coins

Status: in progress (started 7 Dec 2026). Plan: Claude Doc "Adding Monero (XMR) trading to Cairnport: plan".
Isolated test network only. Mainnet is out of scope.

## Goal of stage 1

VEY stays the only escrow coin. Buyers pay in Bitcoin (VEY/BTC) or Monero (VEY/XMR), sent directly to the
seller's own wallet. No bank, card or cash payment methods. Payments are still confirmed by hand in this stage;
automatic payment detection is stages 2 (BTC) and 3 (XMR).

## Findings in the code (Haveno v1.13.0 + Cairnport patches 0001 to 0050)

1. **Code collision.** Inside the app the escrow coin's code is `XMR` (VEY only changes on screen), and
   `Res.getBaseCurrencyCode()` must stay `XMR` (review 7). Monero as a payment coin therefore gets the internal
   code `XMRM`, shown to users as `XMR`.
2. **Text rewriting.** `Res.replaceWords` rewrites every bundle string: `XMR` becomes `VEY` and `Monero` becomes
   `Veylorah`. A Monero payment coin must never be named in bundle text; it is shown only through arguments
   (the currency code and name are inserted after the rewrite). Any new bundle text for Monero payments must be
   checked for this.
3. **Asset network matching.** On the VEY test network (network name `TESTNET`) the registry picks an asset whose
   network is `TESTNET` first. Only `Bitcoin$Mainnet` was registered, so Bitcoin regtest addresses (`bcrt1...`)
   were refused. Added `Bitcoin$CairnportRegtest` (TESTNET, regtest parameters).
4. **Address separation.** `MoneroPayment` accepts Monero prefixes 18/19/42 only (Monero regtest uses mainnet
   prefixes), so a VEY address (prefixes 121 to 126) is refused as a payment address, and the reverse.
5. **Payment methods.** Upstream lists about 80 payment methods. Cairnport keeps `BLOCK_CHAINS` and
   `BLOCK_CHAINS_INSTANT` only.
6. **Enforcement.** The market check (`CairnportMarkets.checkOffer`) runs wherever the trade-size cap runs (maker
   placing an offer, gRPC create/take, maker accepting a take, arbitrator on a new trade, taker) and also when the
   arbitrator signs an offer, so a modified client cannot open another market.
7. **Wallet binary name.** The Monero watcher (stages 2 to 3) needs Monero's own `monero-wallet-rpc`, which has the
   same file name as VEY's. They must live in separate directories and be pinned by hash separately.

## Changes (Haveno patch 0053, branch cairnport-crypto)

| File | Change |
| --- | --- |
| `assets/.../coins/Bitcoin.java` | `Bitcoin.CairnportRegtest` |
| `assets/.../coins/MoneroPayment.java` | new: Monero payment coin, code `XMRM` |
| `assets/.../META-INF/services/haveno.asset.Asset` | registers both |
| `core/.../trade/cairnport/CairnportMarkets.java` | new: allowed coins, methods, display code, offer check |
| `core/.../locale/CurrencyUtil.java` | crypto lists limited to BTC and XMRM; display code in shared helpers |
| `core/.../locale/TradeCurrency.java` | display code in name-and-code strings |
| `core/.../payment/payload/PaymentMethod.java` | payment methods limited to direct crypto |
| `core/.../api/CoreOffersService.java`, `CoreTradesService.java`, `offer/OpenOfferManager.java`, `trade/TradeManager.java` | market check beside every cap check, and on arbitrator offer signing |
| `assets/src/test/.../MoneroTest.java`, `BitcoinTest.java` | address tests (VEY address refused, mainnet BTC refused on regtest) |

## Review fixes (Haveno patches 0054 to 0056)

- 0054 (review 1): the rules switch on for every VEY network; market-based prices refused until stage 4; both
  traders' payment accounts checked (method matches the offer, address valid for the coin and network); a buyer
  whose seller account fails is told "Do not pay, open a dispute" and never sees the address; offer book and offer
  edits run the market rules; more VEY/XMR labels in the desktop; unit test for the rules.
- 0055: payment accounts for other coins or methods are refused when they are created (found by the batch run:
  an LTC account could be created on 0053, though no trade could use it).
- 0056 (review 2): in a dispute the arbitrator checks the seller's account and the trade is flagged if it fails;
  the contract window marks it "INVALID, DO NOT PAY"; gRPC accounts must name their coin and instant crypto
  accounts get the address check; trade steps, take-offer and offer book labels show XMR, not XMRM.

## Results

| Run | Build | Result |
| --- | --- | --- |
| Single trades | 0053 | VEY/BTC 9 VEY at 0.005 BTC, VEY/XMR 9.5 VEY at 0.02 XMR: pass |
| Batch | 0053 | 10 of 10 VEY/BTC and 10 of 10 VEY/XMR trades pass; refusals 4 of 5 (LTC account creation, fixed in 0055) |
| Re-test | 0055 | refusals 5 of 5; 2 VEY/BTC and 2 VEY/XMR trades pass |
| Re-test | 0056 | refusals 5 of 5; 1 VEY/BTC and 1 VEY/XMR trade pass |
| Unit tests | 0056 | new Cairnport market test passes; OpenOfferManagerTest has the same 7 failures as the unchanged base |

Each trade checks: offer and payment address in the contract are the seller's own; volume = amount x fixed price;
buyer pays from their own wallet on the test chain (3 BTC or 10 XMR confirmations); seller sees the payment;
FCMP++ payout (rct_type 7) published and unlocked. Evidence: `evidence/crypto1/results.jsonl` (276 pass,
1 fail = the 0053 LTC account, 4 observations). Payments in stage 1 are still marked "sent" and "received" by
the test script; automatic marking is stages 2 and 3.

Reviews: `/mnt/project-files/crypto1/reviews/REVIEW-1-0053.md` (approve with fixes),
`REVIEW-2-0054-0055.md` (approve with fixes, fixed in 0056).

## Open items

- L-3: the desktop still lists fiat currencies in some pickers (offers in them are refused).
- L-5: on the test network the Monero validator accepts real Monero mainnet addresses (Monero regtest uses
  mainnet prefixes). Mainnet builds use the `Mainnet` asset class.
- N-3: an offer edit refused by the market rules leaves the offer deactivated (same as Haveno's trigger-price error).
- No end-to-end dispute test with a bad seller account yet (the seller's own app refuses to sign with one).
- bitcoinj jar is not byte-reproducible (zip timestamps); a deterministic rebuild pin is waiting for Dave.
