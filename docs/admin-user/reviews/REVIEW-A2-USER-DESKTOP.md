# REVIEW A2: Cairnport patches 0060 (user section) and 0061 (desktop screens)

Reviewer: independent code review (correctness and security)
Tree: /home/claude/up/haveno, 0060 = 703b79e19 (HEAD~1), 0061 = 79a32449a (HEAD)
Compile check: `./gradlew --no-daemon -q --max-workers=1 -x :core:havenoDeps :desktop:compileJava` passed (exit 0; only the usual deprecation and unchecked notes). No tests were run. Nothing was launched to check the UI by eye.

Scope: core/cairnport/user/*, GrpcCairnportUserService, the declaration checks in OpenOfferManager.placeOffer and TradeManager.onTakeOffer, CreateOfferService (fixed-price rule and extraData), and the desktop files AdminView (+fxml), MainView, MainViewModel, AccountView, AssetsForm, MutableOfferView and theme-brand-veylorah.css.

Severity scale: Critical / High / Medium / Low / Info.

---

## Findings

### A2-01 (Critical): the operator's fixed USD price is never used to price an offer or a trade
- Files: core/src/main/java/haveno/core/offer/CreateOfferService.java:161-167, 222-226, 393-400; desktop/.../offer/MutableOfferView.java:1048-1070
- Problem: on a FIXED market, CreateOfferService only *forces* the offer to be market-based with margin 0, and adds `cairnport.policy = <record hash>` to extraData. Nothing turns `MarketPolicy.usdPrice` (USD per VEY) into a BTC or XMRM price. The only code that reads `getUsdPrice()` is in error and tooltip text and in the admin view. PriceFeedService has no Cairnport or VEY override. So the offer's price is the feed's VEY/BTC (or VEY/XMRM) price with margin 0, and it moves with the feed. The MutableOfferView javadoc says "the admin policy's USD price converted at the feed", and the CairnportAdminService javadoc says "trade enforcement (offer expiry, conversion) is done by the payments code". Neither exists in the tree.
- Impact: the product rule "on an operator fixed-price market ... accepted trades keep their price" is met only because Haveno already fixes the price when a trade is taken. The operator's price itself has no effect on any trade. Sellers and buyers are shown "Fixed Cairnport price: $X per VEY" and then trade at a different price. This misleads users about money. Also, if there is no recent external feed price for the VEY market, `updatePriceToggleButtons` falls back to a fixed price (`marketPriceAvailable == 0`). CreateOfferService then refuses that offer, so on that market no offer can be made at all.
- Fix: add one price source for a FIXED market: price = usdPrice / (USD price of the payment coin), computed in PriceFeedService.getMarketPrice (or in a Cairnport price provider), with a documented rounding and staleness rule. Use it the same way on maker, taker and arbitrator. Or store the computed counter-currency price in the offer as a fixed price and check it (see A2-02). Until that exists, take the "Fixed Cairnport price" wording out of the UI and the error messages.

### A2-02 (High): only the maker's own node checks the fixed-price rule. The arbitrator and the taker do not.
- Files: CreateOfferService.java:163-167 (the only check). No check in OpenOfferManager.handleSignOfferRequest, in the offer-book filter, or in the taker's offer validation (grep for `CAIRNPORT_POLICY_KEY` and `cairnportFixedPolicy` finds only CreateOfferService and MutableOfferView).
- Problem: the rule lives in CreateOfferService on the maker. A modified client, an old Haveno build, or a node whose admin store has not synced yet (`cairnportFixedPolicy` then returns null and the rule is skipped) can publish an offer at any fixed price or margin on a fixed market. The arbitrator signs it and takers can take it. The extraData policy hash is written but never checked.
- Impact: the fixed-price lock can be bypassed, so the product rule is not enforced across the network.
- Fix: add the same check to the arbitrator's sign-offer handler (both the sign request and the re-sign path) and to the taker's offer validation before it takes an offer: on a FIXED market, require `useMarketBasedPrice && margin == 0 && extraData[cairnport.policy] == current policy hash` (or a hash in force within a grace window, like CairnportFees). Also filter non-conforming offers out of OfferBookService.

### A2-03 (High): offers made before a policy change are not expired, although the admin UI says they are
- Files: AdminView.java:305-307 (confirmation text); CairnportAdminService.java:55-56 (javadoc)
- Problem: the confirm dialog says "All open offers in this market expire and must be re-posted." No code removes or deactivates open offers when a MarketPolicy changes. An offer posted with a custom fixed price before the market switched to FIXED stays on the book and can be taken.
- Impact: the admin is misinformed about what the action does. Offers that break the new policy stay tradeable, so this is another way around the lock.
- Fix: in OpenOfferManager, listen for admin-state changes and deactivate or cancel own open offers whose market policy hash no longer matches. Together with A2-02, have takers and arbitrators refuse such offers. Until that is done, change the dialog text.

### A2-04 (High): the declaration check fails open on any VEY network other than VEY_TESTNET
- File: core/src/main/java/haveno/core/cairnport/user/CairnportUserRules.java:29-34
- Problem: `isActive()` is `baseCurrencyNetwork == VEY_TESTNET`. CairnportMarkets.active() covers any network whose display code is VEY and says it "fails closed" for a future VEY mainnet. On a VEY mainnet, `requireAccepted()` does nothing: no declaration is needed to post or take an offer. The AccountView fiat-tab removal and the AssetsForm BTC/XMR filter also switch off there.
- Impact: the UK-declaration control and the payment-account restriction in the UI silently disappear at mainnet launch.
- Fix: `return CairnportMarkets.active();` (or the same network check). Also make `requireAccepted()` fail closed when `instance == null` on an active network (throw instead of skipping).

### A2-05 (Medium): open offers and maker-side trades keep working without the declaration
- Files: OpenOfferManager.java:801 (activateOpenOffer), :923-937 (editOpenOfferPublish), :2644+ (republishOffers / processOffers at startup); TradeManager maker-side init-trade handling
- Problem: the declaration is checked only in `placeOffer` and in the taker's `onTakeOffer`. An offer that already exists (for example from before 0060, or after the user pressed "I am resident in the UK") is still republished on start-up, can be re-activated or edited, and can be taken. The maker's node then trades with no check.
- Impact: a user who declared UK residence keeps trading as maker. The popup says "trading is turned off on this computer", which is not true.
- Fix: on an active network, check `requireAccepted()` in activateOpenOffer, editOpenOfferPublish, the start-up republish loop (deactivate own offers while the declaration is missing), and the maker's handler for the taker's InitTradeRequest (refuse with a NACK). When the user declines, deactivate all own open offers.

### A2-06 (Medium): admin tables reload every 5 seconds and lose the row selection, so "Ban offer" fails
- File: desktop/.../cairnportadmin/AdminView.java:163-165 (timer), 198 (refreshers), 466 (moderation `offers.setItems`), also 328/332/367/410/432/509/551
- Problem: every refresher calls `setItems(FXCollections.observableArrayList(...))` every 5 s. This clears the selection and resets scrolling. In "Users and offers" the admin picks an offer, types the required reason (usually more than 5 s), then presses Ban. `withOffer` then finds no selection and says "Select an offer first." The audit log also jumps back to the top while the admin reads it.
- Impact: moderation is unreliable and the views are hard to use.
- Fix: refresh only on admin-state or offer-book change events, not on a timer. Keep the timer just for the lock and status line. Or update one ObservableList in place and keep the selection (save the selected id and select it again after the update).

### A2-07 (Medium): "Go to account" links open a fiat tab that was removed
- Files: AccountView.java:98 (tab removed); navigation still goes to TraditionalAccountsView from MutableOfferView.java:343, GUIUtil.java:910 and 988 (the "no trading account" popup, which is the first-run path), OfferBookView.java:770, AccountView.java:103-109, 156, 204-219, 246
- Problem: on Cairnport the Traditional tab is removed from the TabPane, but many paths still navigate to TraditionalAccountsView. `loadView` then puts the view into a Tab that is not in the pane and selects it, so the Account screen shows nothing useful. The first-run "you have no trading account, go to Account" button is one of these paths.
- Impact: new users cannot reach the screen where they add a BTC or XMR account from the prompt meant to send them there.
- Fix: in AccountView's navigationListener, when `CairnportUserRules.isActive()` and the target is TraditionalAccountsView, redirect to CryptoAccountsView. Or replace those navigation targets with a helper that picks CryptoAccountsView on Cairnport.

### A2-08 (Medium): the locked margin field shows "0", but the data model keeps the old margin
- File: MutableOfferView.java:1055-1058
- Problem: `model.marketPriceMargin.set("0")` only updates the data model when `inputIsMarketBasedPrice` is true (MutableOfferViewModel:350-377). That flag is set by focus events, so a programmatic set leaves `dataModel.marketPriceMarginPct` unchanged. In edit, clone and duplicate flows, and when the user typed a margin before switching to a fixed market, the offer is built with the old margin. CreateOfferService then refuses it with "choose only the quantity (market-based price, margin 0)" while the screen shows 0.
- Impact: sellers get a confusing error they cannot fix, because the fields are disabled.
- Fix: call `dataModel.setMarketPriceMarginPct(0)` (and `setUseMarketBasedPrice(true)`) directly, then recalculate (`onFocusOutPriceAsPercentageTextField` or `calculateVolume`/`calculateTotalToPay`). Also subscribe to admin-state changes so a policy change while the screen is open re-applies the lock.

### A2-09 (Low): the declaration popup also appears on networks where it does not apply, and the Admin button is checked only once
- Files: MainViewModel.java:327-348; MainView.java:216-219
- Problem: `maybeShowCairnportDeclaration` checks only `d != null`, not `CairnportUserRules.isActive()`, so plain Haveno or XMR networks also get the UK popup. `showAdmin` is computed once when MainView starts. This is cosmetic (the core enforces every action). The button reuses the "image-account" icon and the label "Admin" is not localised.
- Fix: return early when the rules are not active. Use an admin icon or style class and a Res key.

### A2-10 (Low): scrypt key creation, unlock and P2P publish run on the JavaFX thread
- File: AdminView.java:213-218, 228-232, 308-314 and every `confirm` -> `run`
- Problem: `createAdminKey`, `unlock` (scrypt) and `publish` (signing and adding to the P2P store) are called inside button handlers. The UI freezes during scrypt, possibly for seconds.
- Fix: run them with ThreadUtils or a background executor and show the result with UserThread.execute. Disable the buttons while the work runs.

### A2-11 (Low): a missing maker address causes an uncaught NullPointerException in the "Ban maker node" buttons
- File: AdminView.java:453-454
- Problem: `o.getMakerNodeAddress().getFullAddress()` runs outside `run(...)`, so a null address throws on the FX thread with no popup. Line 445 already handles null.
- Fix: check for null and show a warning, or wrap the handler in `run`.

### A2-12 (Low): user-facing text hard-codes "VEY" instead of Res.getBaseCurrencyDisplayCode()
- Files: CreateOfferService.java:165 ("per VEY"); AdminView.java:284, 297, 305, 337, 377, 393-394, 442, 444, 564; CairnportAdminRules.marketDisplayName ("VEY/")
- Problem: this breaks the rule that the escrow coin's name comes from Res.getBaseCurrencyDisplayCode() (MutableOfferView already does this). No hard-coded "XMR" was found for the escrow coin. "XMR" appears only as the display code of the Monero payment coin (XMRM), which is correct. No "Haveno" text is visible to users in the reviewed changes.
- Fix: use `Res.getBaseCurrencyDisplayCode()` everywhere these strings are built.

### A2-13 (Low): Admin view text is hard-coded and some of it is stale
- File: AdminView.java:368 ("built-in fees (0.15% maker, 0.5% taker)"), 378 ("2%" and "the 15% rule", although MAX_OVER_EXPECTED_PCT can be configured lower through CairnportSettings.atMost), 236 (unlock throttle numbers)
- Fix: build this text from the constants (HavenoUtils maker/taker crypto fee getters, `CairnportPayoutFee.MAX_OVER_EXPECTED_PCT`, the deposit cap constant and the unlock throttle constants).

### A2-14 (Low): the CSV export defence is good but incomplete
- File: AdminView.java:653-657, 539-543
- Problem: free-text fields are quoted and get a `'` prefix when they start with `= + - @ TAB CR`. Leading spaces or a line feed before `=` are not covered, and some spreadsheet programs trim those. signerHex, type and status are written unquoted. They are hex or enum values today, but `getType()` is a String read from the record.
- Fix: strip leading whitespace before the check (or prefix whenever the trimmed text starts with a formula character) and pass every field through `csv()`.

### A2-15 (Info): sign-up declaration service and API
- CairnportDeclarationService: the declaration is a self-declaration stored in the data folder, so anyone can create the file. That is the intended control ("only the declaration"). The file is written atomically, and a missing or bad field counts as not accepted (fails closed). `isAccepted()` reads the disk on every place or take call, which is acceptable.
- GrpcCairnportUserService: protected by the server-wide password interceptor (GrpcServer:90). It has no rate-limit interceptor, which is harmless for these two calls. Requiring the text hash is a good touch. Make sure API clients really show `text`, and document this in the API guide.
- The desktop take flow lets the user fill in the whole take screen before the core refuses. Check the declaration when the take-offer view opens to avoid wasted effort.

### A2-16 (Info, legal): AGPL notices and declaration wording
- The new Cairnport-only files (cairnport/user/*, AdminView, GrpcCairnportUserService) carry the "This file is part of Haveno" AGPL header. Keeping AGPL is right. AGPL §5(a) also asks for a prominent notice that files were modified, with a date. Suggest "Copyright (C) 2026 Cairnport. Modified from / part of a fork of Haveno" on new and changed files, and make sure the About screen and the distributed source offer cover the fork. These notices are allowed to name Haveno.
- In the declaration text, "Cairnport may close my access" promises an ability the operator only has through node and offer bans. The code already says the operator's lawyer should review the wording; keep that action open before release.

---

## Checked and found OK
- The declaration check in placeOffer covers new offers, API create and clone (API and desktop clone both go through placeOffer). The take check in TradeManager.onTakeOffer covers both desktop TakeOfferDataModel and API CoreTradesService.
- The fixed-price rule is applied for API create, API edit, API clone, desktop create, desktop edit and desktop clone, because all of them call `createAndGetOffer` and `createClonedOffer` copies extraData. Only the maker's node checks it (see A2-02).
- AdminView: the state listener is added in activate and removed in deactivate, the timer is stopped, listener callbacks go through Platform.runLater, controls follow the certificate's roles, and the idle lock is shown within 5 s (`getStatus` does not reset the idle timer). The core re-checks every role (records are signature- and role-checked when parsed).
- AssetsForm and AccountView limit the UI to BTC and XMRM on the testnet (see A2-04 for mainnet). Core refusal of other payment methods is in place from c1675b938.
- theme-brand-veylorah.css: style classes only, no problems.

## Verdict
**Changes required before release.** The declaration plumbing and the admin desktop screens are mostly sound. But the central fixed-price feature does not do what users are told: the operator's USD price is never applied (A2-01), only the maker's own node checks the lock (A2-02), and offers are not expired when the policy changes (A2-03). The UK declaration check also stops working on any VEY network other than testnet (A2-04) and does not cover existing offers or maker-side trades (A2-05). Fix A2-01 to A2-05 before release, and fix A2-06 to A2-08 in the same pass because they break the admin and seller flows.
