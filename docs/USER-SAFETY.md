# Staying safe: official channels, fake apps and fake support

Second sweep P-12. This page is written for users, to be published as one page on the website
and linked from both apps (the exchange app's support link and Portwallet's help screen). Fill in
the placeholders before launch, and change it only in a signed commit.

---

## Where Cairnport really is

| | Official |
|---|---|
| Website | `https://<domain>` (only this domain; check the spelling) |
| Website over Tor | `http://u34en5uenxl4jfsyx635mmoywituuc2a62uakbgffyofszbfw7qrpsid.onion/` |
| Downloads | only the website's download page, which links to the releases at `https://github.com/<owner>/<repository>/releases` |
| Release signing key | minisign key `RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by` (`docs/wallet/RELEASE-KEY.md`) |
| Support | `<support address or onion>` — the only one |
| Announcements | signed release notes on the download page, and the in-app notice |

The same fingerprint is published in at least two places that do not share an account (the
website and the signed release notes in the repository). If they ever differ, do not install
anything, and tell support.

**There is no Cairnport mobile app** and no listing in any app store (Apple, Google or other).
Any "Cairnport" or "Portwallet" app in an app store is fake. There is no browser extension.
Portwallet has no built-in updater: you update by downloading the new version from the download
page above, never from a search-engine ad, a link in a chat, or an email.

## Check every download

1. Download the installer and `SHA256SUMS.txt` with its signature (`SHA256SUMS.txt.asc` or
   `.minisig`) from the official download page.
2. Check the signature with the official key above, then check the installer's SHA-256 against
   `SHA256SUMS.txt` (`docs/wallet/INSTALLERS.md`, "Signing: what Cairnport must provide").
3. If anything does not match, do not run it.

## Nobody from Cairnport will ever ask you for

- your **seed words** (recovery phrase), at any time, for any reason;
- your **wallet files**, your **watch key** (view key), or your password;
- to "verify", "sync", "validate" or "unlock" your wallet on a website;
- to install another program, a "fix", a "recovery tool" or a browser extension;
- to send coins to "release" a trade, "unfreeze" an account or pay a "fee" outside the app.

Anyone who asks for one of these is stealing. This includes people who write first in a chat,
in a forum, in a review, or in a direct message, and who say they are support, an admin, an
arbitrator or a developer. Real support never writes to you first.

**Stuck trades:** the recovery steps are in the app and in `TRAPPED-RECOVERY.md`. The only
recovery tool is the one in the official release. A "recovery service" that asks for your seed or
wallet files is a scam.

## In a trade

- Pay only to the address the app shows **for this trade**, never to an address from a chat, an
  old trade or your clipboard history. Before sending, compare the first 6 and last 6 characters
  of the address in your wallet with the app. Some malware swaps a copied address for its own.
- Arbitrators talk to you only inside the trade's dispute chat in the app.
- Your app co-signs an arbitrator's ruling no earlier than 12 hours after it first saw the dispute, also when the
  dispute reaches it only together with the ruling (it then shows you the dispute and starts the 12 hours). Use that
  time to answer in the dispute chat. It refuses a ruling that contradicts its own payment check (the buyer's full
  payment confirmed, or, for a seller, no payment seen by the end of the trade period) and tells you so.
- "Sellers" who ask you to trade outside the app, or to send first outside the app, are not
  protected by escrow.
- Text from your trade peer stays the peer's text. An error reply from the peer is shown as
  "Reply from the trade peer (their own words ...)", and the app's popups never turn links in
  such text into buttons. If a peer's message tells you to contact "support", visit a page or
  install something, it is a scam.
- Files the peer attaches in the chat are saved with ".bin" added unless they are a plain
  document or picture (PDF, PNG, JPEG, GIF, WebP, BMP, text, CSV). A real payment receipt is one of
  those. Do not rename a ".bin" file to open it.

## In Portwallet

- Portwallet asks for your wallet password again before it shows your seed words or your Bitcoin
  private key, and before it changes the password. If someone at your computer cannot give it,
  they cannot copy your keys.
- Before Bitcoin leaves the wallet, Portwallet shows the exact amount, the network fee and the
  whole address. Before a swap locks your Bitcoin, it shows the whole VEY address the coins go to,
  and says whether that is this wallet or an external address from Settings. If it says
  "External address" and you did not set one, press Deny.

## How finality works on VEY (why deposits wait)

VEY is a small network, and mining power can be rented. Cairnport's VEY nodes follow checkpoints
signed by two of three Cairnport key holders, and refuse very deep chain rewrites on their own
(`VEY-CHECKPOINTS.md`). This protects trades, but it also means Cairnport's key holders, not only
miners, decide which VEY blocks are final. We say this openly; the protections around those keys
are in `KEY-CEREMONY.md`.

The rewrite limit has limits of its own (`VEY-CHECKPOINTS.md`, "When the limit steps aside"):
- A node that was offline for a while, or that was shown a much weaker chain, follows the
  network's chain again on its own and says so in its log.
- An attacker with a lot of hash for a short time can still leave nodes on two different chains
  until Cairnport publishes a signed checkpoint. While a node reports such a refused rewrite,
  Portwallet does not start new swaps. If your app says swaps are paused for this reason, wait;
  do not switch to a node or app that someone sends you to "get around" it.

## If something looks wrong

- Stop. Do not enter seeds or passwords anywhere.
- Check the official channels above (on a different device if you can).
- Report fake apps, fake sites and fake support accounts to `<support address>`. Cairnport
  reports fake listings to the app stores and registers look-alike domains.

---

## For the operator

- Fill the placeholders, publish the page, and link it from: the exchange app's support URL
  (`Config.java` brand support URL), Portwallet's help screen and seed-warning screen, the
  download page, and each signed release note.
- Announce every release through the signed in-app notice (after the privilege-key work, P-1),
  pointing to this page.
- Register the obvious look-alike domains (spelling mistakes, other top-level domains, "-app",
  "-wallet", "-support") and point them to the real site.
- Search app stores and search-engine ads for "Cairnport" and "Portwallet" every month; report
  fakes to the store and the ad network.
- App text to add (a change in each app, tracked with P-12): "Cairnport never asks for your
  seed, wallet files or watch key" on the seed screen, the support screen and the watch-key screen;
  addresses shown in groups with a "check the first and last 6 characters" hint; a BIP21 QR code
  for Bitcoin payments.
