# Phase 6 results (part 1): trading wallet checks, account lifecycle, wallet guide, UI preview

Isolated FCMP++ QA testnet on loopback only (same stack as Phase 5). Disposable wallets; no seed or password is
printed or stored in Git. Evidence rows: `evidence/phase6/results.jsonl` (failed rows kept).

## What was checked

| Area | Script | Result |
| --- | --- | --- |
| Balances: total, available, pending, reserved for offers, reserved in trades | `tests/phase6/wallet_checks.py` | PASS |
| Receive: a new subaddress per request | `wallet_checks.py` | PASS |
| Send: fee shown before relay, nothing in the pool before relay, FCMP++ on chain | `wallet_checks.py` | PASS |
| History in and out with amount, fee and destination; pending until confirmed and unlocked | `wallet_checks.py` | PASS |
| Account with a required password; old password refused after a change | `tests/phase6/account_checks.py` | PASS |
| Full account backup archive; restore brings back the same wallet and funds | `account_checks.py` | PASS |
| A backup opens with the password it was made with, not a later one | `account_checks.py` | PASS |
| Recovery phrase (25 words) restores the same wallet and funds, not trades | `account_checks.py` + `docs/WALLET-GUIDE.md` | PASS |
| The wallet keeps working after a backup or close/reopen, without a restart | `account_checks.py` | FAIL on Haveno 0043, PASS on 0044 |

## Bug found and fixed: Haveno 0044

A node started with a fixed monerod (`--xmrNode`, which is how Cairnport nodes run) lost its monerod connection
whenever the account was closed and reopened inside the running app. An account backup does that, and so do
gRPC CloseAccount + OpenAccount and a first login after Tor is ready. (A password change alone does not reopen the
account; the review corrected that.) The main wallet then stayed unavailable ("wallet is not yet available") until the app was restarted.
Cause: `XmrConnectionService.doInitializeConnections` set the fixed connection only on the first initialisation and
passed `null` on later ones. Patch `patches/haveno/0044-…` sets it on every initialisation. The FAIL row from the
first run is kept; the rerun on 0044 passes. Daemon jar sha256 a24ccc4fc03e529f…. Independent review 6 (`/mnt/project-files/phase6/reviews/REVIEW-6-0044.md`, copied to `evidence/phase6/REVIEW-6-0044.md`): approve; open Low items F3 (no pollers stopped on account close), F4 (fixed connection re-created rather than reused), F5 (fixed node not fail-closed when Tor is expected but not ready, same as at startup) go to the backlog.

## Plain-language guide

`docs/WALLET-GUIDE.md`: wallet versus escrow, what each balance means, sending and receiving, confirmations,
the password, and backups. It states that the recovery phrase restores the wallet but not trades, and that the
full account backup is needed for open trades.

## Interface preview

`docs/ui-preview/wallet-home.dc.html` is the first screen design in the Veylorah wallet app colours (navy #071321,
surface #101f30, teal #71dfd1, silver #e3eaf1, Roboto). Brand name, logo and colours are settings. Dave chose (7 Dec 2026)
"both": restyle the desktop app now, build a web UI on the Haveno API after the first release.

## Desktop restyle: Haveno 0045

The Haveno JavaFX desktop app in the Veylorah colours, with the Cairnport logo and VEY shown as the currency.
Screenshots on the VEY testnet: `evidence/phase6/desktop-screens/` (welcome, market, funds, history, portfolio).

- `--brandName` (default `Cairnport Exchange`) replaces "Haveno" in interface text. Not replaced: legal and about
  text (`tacWindow.legal*`, `setting.about*`) and text holding Haveno links, which must stay accurate.
- `--brandTheme` (default `veylorah`; `none` gives plain Haveno) loads `theme-brand-<name>.css` over the dark theme and
  takes logos from `images/brand/<name>/`. The light/dark switch is hidden while a brand theme is active. The name is
  checked (`none` or lowercase letters, digits and dashes, at most 32).
- `BaseCurrencyNetwork.displayCode`: VEY on `VEY_TESTNET`. Balances, labels, the market pair and buttons show VEY; the
  internal code (protocol, offers, lookups) stays XMR.
- Bug fixed on the way: the currency rename also rewrote web addresses in text (a link to `monero.social` became
  `veylorah.social`). Addresses are now left alone.
- Logos: `tools/brand/make_logos.py OUT_DIR [WORD] [TAG]` draws the cairn mark and the VEY coin at Haveno's sizes.
- Tests: `ResBrandTest` (new, 4), `CoinUtilTest` and `DisplayUtilsTest` updated to the display code; all pass.
  `EncryptionTest` (2) and `OpenOfferManagerTest` (4) fail on the base commit 4950c83 too, without these changes, and the
  Tor binary test needs Tor binaries not present here.
- Run the desktop with the start script (`desktop/build/app/bin/haveno-desktop`), not `java -jar` on the fat jar,
  which breaks JFoenix reflection on the Funds screen.

### Review 7 and Haveno 0046: no "Haveno" on screen

Review 7 (`evidence/phase6/REVIEW-7-0045.md`) rejected 0045: the display code reached every new offer (the offer's
base currency became "VEY", so offers counted as inverted and market-price offers had no price). 0046 fixes it:
`Res.getBaseCurrencyCode()` is the internal code (XMR) again and `getBaseCurrencyDisplayCode()` is used only for text.
`ResBrandTest` checks the internal code. The other findings (branding skipped in sentences ending "Haveno.", brand
applied before the currency, brand name not validated, order-dependent test) are fixed too.

Dave's decision (7 Dec 2026): no "Haveno" anywhere users see it. 0046 does this when a brand is set (the default):

- Every interface text names the brand. A test reads every string in the bundle and fails on any "Haveno".
- Links to Haveno's sites become the operator's: `--brandSupportUrl` (support chat or page; was Haveno's Matrix room,
  Keybase and GitHub issues) and `--brandWebUrl` (web page, downloads, guides). Without them the link is left out.
- Popup texts, error messages from the core included, name the brand; data in them (addresses, ids) is not touched.
- Support texts, the "blocked by the developers" warnings and the legal "Network roles" section have brand versions
  (the legal text no longer says the project runs no trading network). **The legal terms need the operator's lawyer.**
- About page: the operator's description, web and support links, and "Licence and credits".
- Default data folder `Cairnport`; installer name, icons, copyright line and default network (VEY_TESTNET) for
  Windows, macOS, Linux deb and AppImage (`brandAppName`, `brandMaintainer` Gradle properties). Not built here
  (needs each platform's tools). The Flatpak manifest still uses Haveno's ids.

What has to keep Haveno's name, and why: the AGPL v3 requires the copyright notices and, in an interactive program,
"Appropriate Legal Notices" (copyright notice, no warranty, how to read the licence; section 5(d)). That is the
About page's "Licence and credits" group and the installer's copyright line. The licence also requires offering the
source code of the build to everyone who gets the app (section 6), so `--brandSourceUrl` must be set before the app
is distributed. Haveno also stays in places users do not normally see: Java package and class names, file names inside
the data folder (`haveno_XMR` wallet, `haveno.log`; renaming would break existing wallets and the recovery tools),
log lines, and the HTTP user agent.

Screens: `evidence/phase6/desktop-screens/about.png`, `support.png`. Tests: `ResBrandTest` 8/8, `CoinUtilTest` 7/7,
`DisplayUtilsTest` 19/19.

Review 8 (`evidence/phase6/REVIEW-8-0046.md`) approved 0046 with fixes; Haveno 0047 makes them: operator links are
never rewritten (only Haveno's own hosts are mapped), popup texts change only the word "Haveno" (paths, file names,
addresses and plain links stay as they are), dropped links leave readable sentences, other languages keep their own
translations with the brand name, links without an operator target are hidden, update alerts never open Haveno's
downloader, brand URLs are length and host checked, and the installer ships the licence file and skips Flatpak (its
manifest is Haveno's). `ResBrandTest` 11/11. Not changed: the Tails install scripts and the Flatpak manifest still
use Haveno's names; "XMR buyer/seller" in the API's trade role text; the mobile-notifications download button.

Still to do: the wallet screen wording (balance parts, wallet versus escrow) to match the preview.

## Reproduce

```
cd tests/phase6
python3 wallet_checks.py
python3 account_checks.py     # starts a fourth node, carol, on API port 10001 with --passwordRequired=true
```
