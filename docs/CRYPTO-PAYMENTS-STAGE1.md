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

## Changes (Haveno patch 0051, branch cairnport-crypto)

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

## Still to do in stage 1

- Desktop: audit every place a currency code is shown and use `CairnportMarkets.displayCode`.
- Test chains: Bitcoin Core v29.0 regtest and Monero v0.18.5.5 regtest, built from source, in the isolated network.
- 10 VEY/BTC and 10 VEY/XMR trades with payments made on the test chains, confirmed by hand.
- Refusal tests: fiat offer, other coin, other payment method (maker, taker, arbitrator signing).
- Independent security review 1, fixes, report.
