# Review of e7f69fc (Cairnport phase 6: brand name, brand theme, VEY display code)

**Verdict: reject.** Finding 1 puts the display code "VEY" into every new OfferPayload, and that breaks offers on VEY_TESTNET. The other findings are smaller.

Scope: `git show e7f69fc` (parent 4950c83), plus the code around it: Res, CreateOfferService, Offer/OfferPayload, HavenoUtils.formatXmr callers, DisplayUtils.formatCompactXmr, CssTheme/GUIUtil, Config. I did not run any tests or builds.

---

## 1. HIGH: "VEY" is written into OfferPayload.baseCurrencyCode, so every new offer is treated as inverted
- **Where:** core/src/main/java/haveno/core/locale/Res.java:47 (`setBaseCurrencyCode(baseCurrencyNetwork.getDisplayCode())`), which is read by core/src/main/java/haveno/core/offer/CreateOfferService.java:201 (`String baseCurrencyCode = Res.getBaseCurrencyCode();`) and goes into the payload at :236.
- **Failure:** `Res.setup()` runs in both the daemon and the desktop app (CoreSetup.setup, called from HavenoExecutable:153). On VEY_TESTNET, which is also the static default (`Config.BASE_CURRENCY_NETWORK_VALUE`), every offer created through the API or the UI is signed and broadcast with `baseCurrencyCode = "VEY"`. Then:
  - `Offer.isInverted()` (Offer.java:556-557) returns `!"VEY".equals("XMR")`, which is `true`.
  - `Offer.getCounterCurrencyCode()` returns "VEY" and `getBaseCurrencyCode()` returns "USD" (or whatever the counter currency is). `OfferPayload.getCurrencyCode()` (:323-324) also returns "VEY".
  - `Offer.getPrice()` (:189-196) inverts a fixed price and labels it "VEY". For a market-based price it looks up `priceFeedService.getMarketPrice("VEY")`, which does not exist, so the price is null.
  - Trade.java:3856, TradeStatistics3:474 and OpenOfferManager:2523/2572 invert prices for these offers. `OfferInfo.baseCurrencyCode` in API responses becomes "VEY".
  
  The result: on the Cairnport network, new offers show wrong prices and amounts, market-price offers have no price, and currency filters and the order book do not match. All of this is in payloads that are signed and persisted. Edited offers keep the old payload's code (CreateOfferService:338), which is why only new offers are affected.
- **Fix:** Keep two separate values. Either:
  - leave `Res.setup()` calling `setBaseCurrencyCode(network.getCurrencyCode())` and add a separate `Res.baseCurrencyDisplayCode` that only `replaceCurrency` and the UI-label call sites use; or
  - change CreateOfferService:201 (and any other protocol path) to `Config.baseCurrencyNetwork().getCurrencyCode()`.
  
  The second option is fragile, because `Res.getBaseCurrencyCode()` has about 50 callers and new ones would get it wrong again. The first option is safer. Add a test that creates an OfferPayload on VEY_TESTNET and asserts `baseCurrencyCode == "XMR"` and `!offer.isInverted()`.

## 2. MEDIUM: Other non-UI consumers of Res.getBaseCurrencyCode() now emit "VEY"
- **Where:**
  - core/.../trade/statistics/TradeStatisticsManager.java:298: the `crypto_currency_list` JSON on disk lists "VEY" as a currency code.
  - core/.../offer/OfferForJson.java:104 and core/.../trade/statistics/TradeStatisticsForJson.java:57: `currencyPair` becomes "VEY/USD" in the dumped statistics JSON.
  - core/.../trade/TradeUtil.java:194: the API field `TradeInfo.role` becomes "VEY buyer as maker". The bundled CLI only checks `contains("taker")`, so it still works, but other API clients see the change.
  - desktop/.../settings/about/AboutView.java:72: `isXmr = Res.getBaseCurrencyCode().equals("XMR")` is now false on VEY_TESTNET, which silently drops the "apisWithFee" and fee-estimation rows. Whether that is right should be decided on purpose, not as a side effect of the display code.
- **Failure:** External tools that read the dumped JSON files or the API get a currency code that no lookup accepts.
- **Fix:** The split from finding 1 covers these. Use the internal code for the JSON dumps, the role string and the `isXmr` check, and use the display code only for on-screen labels.

## 3. MEDIUM: The "haveno." exclusion skips branding in many ordinary sentences that end with "Haveno."
- **Where:** core/src/main/java/haveno/core/locale/Res.java:152, `text.toLowerCase(ROOT).contains("haveno.")`
- **Failure:** The check is meant to catch domains such as haveno.exchange or haveno.network. It also matches a sentence that ends in "Haveno.". In displayStrings.properties, 27 lines match, and 26 of them contain no URL. Examples:
  - `startupWizard.mode.subtitle` ("Choose how you would like to set up Haveno.")
  - `popup.warning.startupFailed.twoInstances`
  - `settings.net.torPending`
  - `setting.preferences.useSoftwareRendering.info`
  - `tradeFeedbackWindow.feedback.body`
  - `support.wrongVersion`
  
  These whole strings keep "Haveno" while the rest of the UI says "Cairnport Exchange", so the branding is inconsistent.
- **Fix:** Match only real hosts, for example `(?i)haveno\.(exchange|network|com|org)\b` or `haveno\.[a-z]{2,}`. Better still, reuse the URL regex: apply the brand only outside URL spans, the same way `replaceOutsideUrls` does. Add a test that "restart Haveno." becomes branded.

## 4. LOW: A brand name containing "XMR" or "Monero" gets rewritten by the currency substitution
- **Where:** Res.java:163, `replaceOutsideUrls(applyBrand(...))`
- **Failure:** The brand is applied first and the currency substitution runs on the result. With `--brandName "Monero Market"`, the UI shows "Veylorah Market" on VEY_TESTNET.
- **Fix:** Run the currency substitution on the raw bundle text first, then apply the brand.

## 5. LOW: brandName is not validated, and "{" breaks every branded string that takes arguments
- **Where:** common/.../config/Config.java:850 (only trims and checks for empty); Res.java:105 (`MessageFormat.format(escapeQuotes(get(key)), args)`)
- **Failure:** Single quotes are escaped, but curly braces are not. With `--brandName "Foo{X}"`, every `Res.get(key, args)` whose text contains "Haveno" throws IllegalArgumentException from MessageFormat. One example is `mainView.footer.p2pPeers`. These calls run in UI paths that are not guarded.
- **Fix:** In Config, reject `{`, `}` and control characters and cap the length, the same way `--brandTheme` is validated. Alternatively, escape braces when substituting the brand.

## 6. LOW: The tests now follow the display code, so they no longer guard the internal/display split
- **Where:** core/src/test/.../CoinUtilTest.java:123-150 and desktop/src/test/.../DisplayUtilsTest.java:57-60 compare against `Config.baseCurrencyNetwork().getDisplayCode()`. ResBrandTest.java:199 resets Res to "XMR"/"Monero", while formatXmr keeps using the static VEY_TESTNET display code.
- **Failure:** None of these tests would catch finding 1. In the same JVM, ResBrandTest also leaves Res set to XMR while formatted amounts say VEY, so whether later tests pass can depend on test order.
- **Fix:** In @AfterEach, restore Res from `Res.setup()` instead of hard-coding "XMR". Add the protocol-level assertion described in finding 1.

---

## Checked and found correct
- **Plain XMR networks:** XMR_MAINNET, XMR_STAGENET and XMR_LOCAL all pass `displayCode` "XMR". `formatXmr` and `formatCompactXmr` produce the same output as before.
- **formatCompactXmr:** It strips both " <displayCode>" and " XMR", so the BalancePresentation strings it parses back still parse. I found no other code that parses a `formatXmr(..., true)` string back. The callers in CoreDisputesService:304-315 and DisputeManager build free-text summaries only.
- **brandTheme path safety:** Config.java:852-853 validates the theme against `none|[a-z0-9][a-z0-9-]{0,31}` before it is used. `CssTheme.setBrandTheme` also requires the resource to exist. `brandImage` only takes the last path segment of a hard-coded resource path. There is no path traversal.
- **CSS:** The brand CSS sits next to theme-dark.css (src/main/java is a resource directory, build.gradle:813). Its `../../images/brand/veylorah/...` URLs resolve to resources that exist.
- **QR code icon:** It now uses the internal `getCurrencyCode()` (GUIUtil:2350), which is correct.
- **Brand off:** `setBrandName(null/blank/"Haveno")` sets the brand to null and `applyBrand` returns early. `brandTheme` "none", or a missing resource, turns all brand branches off.
- **URL regex:** It protects the `[HYPERLINK:...]`, `https?://` and `www.` forms. The only bare "monero" host in the bundle (line 633) is inside a hyperlink.
