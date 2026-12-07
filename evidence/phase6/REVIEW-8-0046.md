# Review 8 (0046): commit 884fc1e (parent e7f69fc)

**Verdict: approve with fixes.**

The display-code split works: offers, files and the API use the internal code again. The fixes needed are in the brand-link mapping and in `Res.brandText` on popup text. Finding 1 can silently break the AGPL source link, and finding 2 changes user data shown in popups and copied into bug reports. The packaging and translation issues are smaller.

How this was checked: I read the diff and the code around it, and ran `ResBrandTest` (8 of 8 pass). I also ran throwaway probes against the compiled `Res` classes, kept in the scratchpad (no repo files changed). Every result quoted below comes from those probes or from code I read.

## Findings

### 1. High: an operator URL that contains "haveno" is rewritten when clicked, which can break the AGPL source link
- **Where:** `desktop/.../util/GUIUtil.java:789` (`openWebPage` runs every target through `Res.brandUrl`) and `core/.../locale/Res.java:152-159` (`brandUrl` matches any URL containing the substring "haveno"). The About page sends `config.brandSourceUrl`, `brandWebUrl` and `brandSupportUrl` through `addHyperlinkWithIcon` → `GUIUtil.openWebPage` (`AboutView.java:192,200,208`).
- **What goes wrong:** an operator's fork is very likely hosted at a URL like `--brandSourceUrl=https://github.com/cairnport/haveno`.
  - Clicking "Source code" then opens `brandWebUrl` instead.
  - If no web URL is set, it opens `brandSupportUrl`.
  - If neither is set, `brandUrl` returns "" and `openWebPage` returns without doing anything.
  - A source URL such as `.../haveno/blob/main/LICENSE` is changed to the gnu.org URL.
  - Probe: `brandUrl("https://cairnport.example/haveno/license")` returned the AGPL URL.
- **Effect:** the one link that tells users where to get the source can silently fail.
- **Fix:** don't map URLs the operator configured. Either check `url.equals(brandWebUrl/brandSupportUrl/brandSourceUrl)` first in `brandUrl`, or match Haveno's own hosts exactly (`haveno.exchange`, `*.haveno.exchange`, `haveno.network`, `github.com/haveno-dex`, `matrix.to/#/#haveno`, keybase) instead of `contains("haveno")`. Better still, have AboutView use a direct open that skips `brandUrl` for operator links. Add a test with a fork URL.

### 2. Medium: `brandText` on every popup message changes file paths, URLs and error text, including what is copied into bug reports
- **Where:** `desktop/.../overlays/Overlay.java:1443` (`preProcessMessage` → `Res.brandText`) and `Res.java:222-235`.
- **What goes wrong:** `brandText` runs on the finished message, after the arguments are filled in. Probe results:
  - `"Could not open wallet '/home/u/.local/share/Haveno/xmr_mainnet/...'"` → `.../share/Cairnport Exchange/xmr_mainnet/...`
  - `C:\...\Roaming\Haveno\xmr_mainnet` → `...\Roaming\Cairnport Exchange\...`
  - `HAVENO_WORD` treats `/` and `\` as word boundaries, so path segments named "Haveno" are replaced.
  - Any URL containing "haveno" is replaced with the operator link, or with the words "Cairnport Exchange support" when there is none. For example, `"Peer wrote: my site www.haveno-fan.example/pay"` became `"...my site Cairnport Exchange support"`.
- **Concrete cases:**
  - The backup and export success popups show the chosen path (`BackupView.java:185` `account.backup.success`, `GUIUtil.java:265` `accountExport.savedToPath`). A user who backs up to a folder named `.../Haveno/` is shown a folder that does not exist.
  - Existing data dirs named Haveno (`--appName`, or migrated installs) appear wrong in wallet and RPC error popups.
  - The error-report button copies the processed `message` (`Overlay.java:1320`). Bug reports then contain rewritten paths, and price-node or other haveno URLs replaced by "Cairnport Exchange support".
- **Fix:** don't rewrite whole messages. Brand only the template, which `Res.get` already does, plus specific known core exception texts. If `brandText` stays, restrict it to bounded prose: whole-word "Haveno" not next to `/`, `\`, `.`, `-` or `_`. Leave URLs alone except inside `[HYPERLINK:...]` tags. Copy the unprocessed original to the clipboard.

### 3. Medium: Linux packaging fails at the Flatpak step, and the installer name is only partly configurable
- **Where:** `desktop/package/package.gradle:413-449` together with `desktop/package/linux/exchange.haveno.Haveno.yml`.
- **What goes wrong:** the deb is now `cairnport_*.deb` and installs to `/opt/cairnport/bin/Cairnport`. The Flatpak manifest still runs `mv temp-*/binaries/haveno_*.deb`, `cp -r opt/haveno/lib` and `install -D opt/haveno/bin/Haveno`, so `flatpak-builder` fails and `packageInstallers` aborts on Linux after the deb, AppImage and rpm steps.
  - The Flatpak id, desktop file and metainfo are also still Haveno (`exchange.haveno.Haveno`, `haveno.flatpak`, `Haveno.desktop` with `Name=Haveno`).
  - `macosx/finalize.sh` still expects `Haveno-$version.dmg` and similar names.
- **`-PbrandAppName` problems:**
  - `--name ${appNameAndVendor}` and `--vendor ${appNameAndVendor}` are unquoted (`package.gradle:269,273`), so a value with a space breaks the jpackage command line.
  - The value has to match existing resource files: `windows/<name>.ico`, `linux/<name>.AppDir`, `jpackage.deb/<name>.desktop`, and the macOS `Info.plist` `CFBundleExecutable`/`CFBundleIconFile` (hard-coded "Cairnport").
- **Fix:** update or parameterise the Flatpak manifest (or skip the Flatpak step) and `finalize.sh`. Quote `--name` and `--vendor`. Either drop `brandAppName` or check that the matching resources exist.
- The Groovy syntax itself is fine (`?:`, GStrings, `toLowerCase()`). The `DEFAULT_APP_NAME` regex still matches the line with its trailing comment.

### 4. Medium (flag, not legal advice): licence and source information may not be enough by default
- **Where:** `AboutView.java:182-210`, `Config` `brandSourceUrl` (default ""), `package.gradle:263-282`.
- **What's missing:**
  - The installer does not pass `--brandSourceUrl`, and the default is empty. A default branded build therefore shows no source link anywhere, and the Haveno GitHub "code" link is removed under a brand.
  - The licence is only an external gnu.org link. No licence text is shipped with the package (no `--license-file` in jpackage), so the deb/rpm have no licence file.
  - The credits line asserts "modifications copyright © 2026 {0}" with `{0}` = the brand name, which may not be the legal copyright holder. "Copyright © the Haveno and Bisq contributors" is a generic notice, not the project's own notice text.
  - Under a brand, `tacWindow.legal.section1.body` now reads "Cairnport Exchange is free and open-source software…" and the warranty disclaimer is applied to the brand name. Earlier code kept legal texts unbranded.
- **Suggestion:** require `--brandSourceUrl` whenever a brand is set, or bake it into the installer arguments. Ship `LICENSE` (`--license-file`) and link to the bundled copy. Have someone qualified check the notice wording.

### 5. Low: English brand overrides replace translations in all 15 other locales
- **Where:** `Res.java:237-240` (`raw`). The `brand.*` keys exist only in the root bundle and win over the localized key through bundle parent fallback.
- **What goes wrong:** with a brand set, about 28 keys show in English in every locale. Each of the 15 locales has its own translation of these keys (verified by grep), including `setting.about.*`, `popup.reportError`, `supportInfoWindow.*` and `portfolio.pending.failedTrade.*`. The French bundle still shows lowercase "haveno" in 3 strings (for example `popup.warning.startupFailed.twoInstances` "…deux instances de haveno"). `ResBrandTest` checks only the root locale.
- **Fix:** use the override only when the localized bundle has no own value for the key (`handleGetObject` on the leaf bundle), or translate the overrides. Make replacement of the bare word case-insensitive, or fix the French string.

### 6. Low: dropped or replaced links leave broken sentences
- **Where:** `Res.java:182-199` (`mapLinks`), `Res.java:161` (`URL` pattern).
- **What goes wrong:**
  - When the operator has no links, a dropped `[HYPERLINK:]` leaves sentences such as "Please download and verify manually at" (`displayUpdateDownloadWindow.*.failed`), "For further information, please visit." and "Setup Guide at.".
  - Plain URLs are replaced with "<brand> support", which produces "contact Cairnport Exchange support support"-style text in some contexts.
  - The URL pattern also takes a trailing period: `"See https://haveno.exchange. Then go."` → `"See Cairnport Exchange support Then go."` (the full stop is lost).
- **Fix:** add `brand.` overrides for the affected keys, or drop the whole sentence. Exclude trailing `.,;:` from the URL match.

### 7. Low: links that do nothing, and the update downloader still uses Haveno
- **Dead links:** with no operator links, these links stay visible but `openWebPage` silently returns: `AccountStatusTooltipLabel.java:109` "learn more", `TraditionalAccountsView.java:329` F2F "open URL" close button, `MobileNotificationsView.java:227`. Hide them when `brandUrl(...)` is empty, as `TradeStepView` and `HeroWindowComponents` now do.
- **Update downloader:** `HavenoInstaller.java:66,223,257` still downloads `https://haveno.exchange/downloads/Haveno-<ver>.*` and shows those file names in `DisplayUpdateDownloadWindow`. On a branded network, an update alert would fetch Haveno's installers and show "Haveno-…" on screen.

### 8. Low: data-dir default changed for every build
- **Where:** `HavenoExecutable.java:90`.
- **What goes wrong:** `DEFAULT_APP_NAME` "Haveno" → "Cairnport" applies with or without a brand, and to the daemon (`HavenoHeadlessAppMain`). Earlier installs that used the default folder will start empty: wallets aren't lost, but users will think they are. `scripts/install_tails/assets/exec.sh:55` still symlinks `~/.local/share/Haveno`, and the docs and `desktop/package/README.md` still name the Haveno folders.
- **Fix:** if this is intended, add a one-time notice or migration, and update the Tails script and the docs.

### 9. Low: some display text still shows the internal code
- **Where:** `core/.../trade/TradeUtil.java:194` (`getRole`, shown in the trade UI) still uses `Res.getBaseCurrencyCode()`, so on VEY_TESTNET it reads "XMR buyer/seller". This is cosmetic: it doesn't touch data.
- **Fix:** switch to the display code.

### 10. Low: Config URL check has no length or port limit
- **Where:** `Config.java:1126-1132`.
- **What goes wrong:** there is no length limit (a multi-kilobyte URL is accepted and shown in the About page and popups), ports up to 99999 are accepted, and hosts like `https://.` or `https://-` are accepted.
- **Not affected:** `javascript:`, `file:`, `http:`, userinfo (`user:pw@host`, `host:443@evil`), quotes and braces are all correctly rejected.
- **Fix:** cap the length (for example 200), and check with `new URI(url)` that the host is not empty and the port is at most 65535.

## Checked and fine
- **Internal code:** `Res.getBaseCurrencyCode()` is the internal code (`BaseCurrencyNetwork.getCurrencyCode()`, XMR), and `getBaseCurrencyDisplayCode()` falls back to it. Data users stay on the internal code: `CreateOfferService:201`, `OfferForJson`, `TradeStatisticsForJson`, `TradeStatisticsManager`, `WalletsManager`, `AboutView` `isXmr`.
- **Desktop callers switched to the display code:** each one in the diff is used only for labels or text, never as a key or comparison. That covers DepositView, LockedView, ReservedView, TransactionsView, OfferBookChartView, TradesChartsView, MutableOfferView and MutableOfferViewModel (`tradeFeeCurrencyCode` is never read as data), the Crypto/Fiat/Other OfferBookView `getTradeCurrencyCode()` (used only in the create-offer button text), the Closed/Failed/PendingTrades views, PendingTradesViewModel, DisplayUtils and FormBuilder.
- **`CurrencyUtil.getCurrencyPair` / `getPriceWithCurrencyCode`:** callers are display, sort or filter on display strings, mobile alert texts, and the MarketView clipboard export. None are API or persistence.
- **`Res.get(key, args)` arguments:** branding and currency substitution touch only the template, not the arguments (issue 2 is the Overlay pass on top of that).
- **MessageFormat:**
  - The brand-name regex excludes `{`, `}` and `'`. The URL regex excludes `'`, `{` and `}`.
  - Inserted text goes through `escapeQuotes` before `MessageFormat`.
  - The `brand.*` overrides have the same `{n}` placeholders as their base keys. The one exception is `brand.setting.about.priceNode`, which has no base key and is only called when a brand is set.
  - A formatting pass over every key raised only the expected number-format errors for dummy arguments.
- **Regex replacement escaping:** `appendReplacement` uses `quoteReplacement`, verified with a `$2` in the support URL. The HYPERLINK pattern and the leading-whitespace handling are fine.
- **No brand:** zero `Res.get` differences other than currency across the root bundle. `brandUrl`/`brandText` do nothing, `isEmptyLink` is false, and the About page is the old layout. Titles fall back to "Haveno". The `--brandName=Haveno` value maps to no brand.
- **Null handling:**
  - `brandText(null)` returns null.
  - `getBrandSupportUrl` returns null with no brand and "" with a brand but no URL; it has no callers.
  - `Res.get` before `Res.setup()` throws a null-pointer error, but that was already true before this change.
- **Branded root bundle:** no "haveno" in any `Res.get` output (the test passes). The credits text keeps the Haveno name through `getUnbranded`.
- **`ResBrandTest`:** 8 of 8 pass.
