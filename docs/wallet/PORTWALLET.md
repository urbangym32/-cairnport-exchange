# Portwallet: the Cairnport VEY desktop wallet

Portwallet is a self-custodial desktop wallet for VEY and Bitcoin with built-in
BTC → VEY atomic swaps. It is the eigenwallet desktop app (Tauri + React, GPL-3.0)
running on Cairnport's VEY swap engine. The name, colours and links are set at
build time (see [BRANDING.md](BRANDING.md)); "Portwallet" is the working name.

Testnet only so far. Nothing here has touched a live VEY server.

## What it does

- Create, restore (25-word seed) and open password-protected VEY wallets.
- Receive and send VEY, with live balance and history.
- A Bitcoin wallet (receive, send, refund address).
- Buy VEY with BTC from Cairnport sellers via atomic swap (find sellers through a
  rendezvous point you set, see the price and network fee, confirm, wait, get VEY).
- First run asks for **your own VEY node**. There is no public node list and no
  node pool: the swap relies on the node to confirm the seller really locked VEY
  (review S7-1).

## What was removed

- All outside calls from the app window: price feeds, alerts, update checks,
  feedback/chat, developer donation tip (and the tip split in swaps).
- The auto-updater (plugin, config, permission, signing keys).
- Every eigenwallet / UnstoppableSwap / Monero name users can see. The only
  mention is the GPL notice in Help → Licence and credits, which the licence requires.
- Upstream default rendezvous points and eigenwallet's Electrum server.

## Patches

On top of the swap engine series (`swap/patches/eigenwallet` 0001-0012) and the Tor patch
0013 (PR 17). Apply: `git am swap/patches/eigenwallet/*.patch` on eigenwallet `93839a2`.

| Patch | What |
|---|---|
| 0014 | Portwallet: GUI rebrand + theme, phone-home removal, first-run VEY node setup, own-node only, VEY address checks, wallet event poller for the wallet-rpc backend, bundled `veylorah-wallet-rpc` lookup + SHA-256 pin, new icons |
| 0015 | Fixes from security review P1 |
| 0016 | Upstream eigenwallet PR #1313: seller quote cache TTL (default 30 s) |
| 0017 | Upstream eigenwallet PR #977, ported (child pays for unconfirmed parents) |
| 0018 | Fixes from security review P2 |
| 0019 | Tor by default in the app (uses 0013's Tor mode) |
| 0020 | Fixes from Tor review P3 |
| 0021 | Windows and macOS: wallet-rpc stop over authenticated RPC, port ownership and orphan checks (netstat2/sysinfo), Windows job object |
| 0022 | Built-in Tor (Tor Expert Bundle in the installer), installer config `tauri.release.conf.json`, build-time Cairnport Electrum servers |
| 0023 | Fixes from review P4 |
| 0024 | Dependency security updates (Rust advisories) |
| 0025 | Swap review C-1/C-2: Bitcoin headers checked for proof of work (most-work chain), confirmations only with Merkle proofs |
| 0026 | Swap review C-1: the buyer keeps refunding until the punish transaction is proven; cancel re-published; every TxRedeem copy tried |
| 0027 | Swap review H-3: Electrum servers of independent operators for swaps; Cairnport's servers next to the public ones |
| 0028 | Swap review M-10: a swap's VEY node must be on this computer or `.onion` |
| 0029 | Swap review L-3/M-16: buyer p2p identity new per app session while no swap runs |
| 0030 | Portwallet review M-11/L-18: your own Tor must belong to your OS user or the Tor service account; no node checks before the Tor check |
| 0031 | Portwallet review M-12: the built-in Tor is started again when it stops (port held meanwhile) |
| 0032 | Portwallet review L-16: copied seed or private descriptor wiped from the clipboard after 60 s |
| 0033 | Portwallet review M-15: Yarn pinned by hash; native packages without a yarn.lock checksum checked against `native-packages.json` |
| 0034 | Portwallet review L-19/H-3: Cairnport's Electrum servers plus a fixed list of independent servers by default |
| 0035 | Swap review R-1/R-2/R-9/R-12: only header chains that connect to ours (fork point, more work), checkpoints, header times; no lock across network calls, deadlines, slow servers skipped; old transactions proven with headers fetched back; retarget bound 4x |
| 0036 | Swap review R-3/R-4: seller tries every refund copy, publishes TxCancel until it is proven; early refund only ends on a proven TxCancel; buyer needs a proof for TxWithhold |
| 0037 | Swap review R-2: one Electrum request at a time per server |
| 0038 | Swap review R-7: operator check counts only servers that answer with our chain; LAN node only outside Tor mode; `CAIRNPORT_OPERATOR_ELECTRUM`; seller checks at swap start |
| 0039 | Swap review R-10: one p2p identity per swap, a fresh one per app session |
| 0040 | Swap review R-5: owner of the Tor SOCKS port checked on every connection and every second; builtin Tor port only from this user; root only if it is tor |
| 0041 | Swap review R-6: native package check finds every pin at its path and fails on another version; install with `--mode=skip-build`, check, `yarn rebuild` |
| 0042 | Swap review R-8: an onion VEY node counts as the user's own only after "This onion node is my own" is ticked |
| 0043 | Swap review R-11: recovery View/Spend Key copies wiped too; only if the clipboard still holds the secret; also at quit |
| 0044 | Re-review N-2/N-4/N-6: Electrum pool waits for every server up to a deadline, reconnects through the checked SOCKS factory |
| 0045 | Re-review N-1/N-3/N-5/N-7: header chain kept on disk, checkpoint as a build input (`CAIRNPORT_BTC_CHECKPOINTS`, required for releases), no restart from scratch on far tip claims, network-adjusted time |
| 0046 | Re-review N-6: the swap CLI and seller program check who owns the local Tor SOCKS port |
| 0047 | Second sweep N-2/N-9: the VEY lock depth the buyer waits for grows with the swap amount (floor 25), swaps that do not fit before cancel (72 blocks) or while VEY blocks are far too slow are refused; offers capped |
| 0048 | Second sweep TOR-2: wallet addresses spread over independent Electrum servers, Cairnport's own servers last |
| 0049 | Second sweep TOR-14: buyers send no version number to sellers |
| 0050 | Review L-2: a stored header chain is used only if it started at the build's checkpoint (or still holds it) |
| 0051 | Second sweep N-10: rendezvous node admits 20 new peers a minute, 2 h registrations; buyers take at most 24 unknown sellers in random order; deposit offers hidden by default |
| 0052 | Second sweep P-3: the seller's price moves at most 5 % per hour unless set by hand; exchange feeds never price VEY |
| 0053 | Second sweep TOR-1/TOR-9/TOR-10: bridges (built-in Snowflake/obfs4/WebTunnel, or checked pasted lines) for the built-in Tor, no hand-made torrc read, alert when Tor cannot connect, Whonix gateway mode |
| 0054 | Second sweep TOR-1: signed cancel and refund transactions exported for sending another way |
| 0055 | Second sweep EP-8: swap states encrypted in the swap database with a key from the wallet seed |
| 0056 | Second sweep EP-2: no wallet without a password (at least 12 characters); swaps refused from a passwordless wallet |
| 0057 | Second sweep EP-9/P-12: copied addresses watched for clipboard clippers, address ends shown; signed release notice (display only); seed and support warnings |
| 0058 | Review R4 M-4: swap-state migration never loses a row (unreadable rows kept, encrypted as stored text); plain rows refused once none are left |
| 0059 | Review R4 M-1: rendezvous node limits registrations per namespace, per source network and per hour (renewals and verified sellers always pass); buyers drop sellers no longer listed |
| 0060 | Review R4 M-5: quotes carry the seller's VEY locked in swaps in flight; seller and buyer count it against the lock-depth cap |
| 0061 | Review R4 L-1: each Electrum group always goes to the same server (rendezvous hashing), moved on only after 15 minutes of failures |
| 0062 | Review R4 L-3: release notice with sequence, issue and expiry times, replay refused, stale warning; release builds need notice key, URL and verified sellers |
| 0063 | Review R4 L-5: seller price limits over sliding windows (5 % per hour, 15 % per day); a manual price needs its own credential |
| 0064 | Review R4 L-7/L-8: pasted bridges must have public addresses, a warning in Settings; dropped built-in bridge lines logged and checked in CI |
| 0065 | Review R4 M-2: no new swaps or quotes while the VEY node reports a refused deep reorganization (2 hours) |
| 0066 | Review R4 L-4: a cancel-signature mismatch at setup says the other side probably runs another release |

## Build

Installers for Linux (deb, AppImage), Windows (NSIS) and macOS (Intel and Apple Silicon
dmg) come from the workflow `.github/workflows/portwallet-installers.yml`; see
[INSTALLERS.md](INSTALLERS.md). By hand:

```
swap/portwallet/prepare-tree.sh /tmp/pw        # eigenwallet 93839a2 + patches + arti + monero-oxide
cd /tmp/pw/core/src-gui && yarn install --immutable --mode=skip-build \
  && node scripts/verify-native-packages.mjs && yarn rebuild && yarn build
cargo build -p portwallet --release --features tauri/custom-protocol
```

Put `veylorah-wallet-rpc` next to the `portwallet` binary and Tor in a `tor/` folder
(or set `PORTWALLET_TOR_DIR`). Set `PORTWALLET_VEY_WALLET_RPC_SHA256` at build time; on
mainnet the engine refuses an unpinned wallet-rpc.

## Security choices

- **Your node only.** A node on this computer or your node's `.onion` address. With Tor
  on, a clearnet node elsewhere is refused; with Tor off it shows a warning and needs a
  tick to accept it.
  A node reached through its own `.onion` must be started with
  `--rpc-access-control-origins http://<your node's onion>.onion:18089` (its onion and RPC port):
  since Veylorah 56207ef a node whose RPC listens on 127.0.0.1 refuses (HTTP 403) requests
  addressed to any other name, and over Tor the wallet addresses it by the onion name
  (`docs/TOR.md`, gap G-HOST).
  `https://` nodes are refused for now: wallet-rpc can only check host names against
  system CAs, which would make TLS look safe without being authenticated. Use an SSH
  tunnel to reach a remote node.
- **Tor by default.** Everything (sellers, Electrum, the VEY node) goes through a Tor
  program on this computer (127.0.0.1:9050, or 9150 for Tor Browser). There is no Tor
  inside the app. If Tor is not running, a "Connect to Tor" screen asks for the address;
  turning Tor off needs a ticked acknowledgement. Nothing falls back to a direct
  connection. With Tor on, the VEY node and `tcp://` Electrum servers must be on this
  computer or `.onion`. Settings shows the mode actually in use. An outside
  `CAIRNPORT_NETWORK` can only make it stricter.
- **Bitcoin data is checked, not trusted** (swap patches 0025-0027, 0035-0038, 0044-0045). The
  engine follows a Bitcoin header chain only if it connects to the one it already has and has
  more proof of work from the fork point on (headers must link and meet their target, retargets
  stay within 4x, times above the median-time-past and at most 2 hours ahead of the network's
  time; on mainnet at least difficulty 2^45, and the tip height is checked against the
  coinbase). The first chain must start at a mainnet checkpoint, a block about 100 or more
  blocks below the tip that Cairnport confirms on three independent sources and passes to each
  release build (`swap/portwallet/release-inputs/btc-checkpoints.txt`, see `INSTALLERS.md`; a release build fails
  without one). Development builds have none and take the first chain on trust: the 144-block
  window with the most work among the servers. The chain is kept on disk (newest 2016 headers,
  `header-chain-<network>.bin` in the wallet folder) and a restart resumes from it; a server
  that claims a tip far above it cannot make the wallet start over, the headers in between are
  fetched and must connect. A transaction counts as confirmed only with a Merkle proof into that
  chain; older transactions are proven with headers fetched back on demand. A slow server cannot
  stall the wallet: no lock is held across network calls, every request has a deadline, and a
  server that sends bad data or does not answer in time is skipped for a while. Every server
  gets until the deadline to answer: one that answers at once cannot cut off the others.
  A buyer keeps trying to refund until the seller's punish transaction is proven 3 blocks deep;
  the seller tries every copy of the refund and keeps publishing its cancel until it is proven.
  A swap refuses an Electrum list unless servers of two operators answer with our chain, or
  one of them is the user's own node (on this computer, or on the local network with Tor off);
  Cairnport's servers count as one operator and come next to public ones.
  A swap's VEY node must be on this computer or `.onion` (patch 0028), also with Tor off,
  unless `CAIRNPORT_I_TRUST_A_REMOTE_CLEARNET_VEY_NODE=1` is set. An onion node only counts
  once the user ticks "This onion node is my own" in Settings (patch 0042): onion protects the
  connection, it does not say who runs the node. Each swap has its own p2p identity, and each
  app session starts with a new one (patches 0029, 0039).
- **Your own Tor must really be yours.** With "Which Tor" set to your own Tor, the program on
  its port must belong to your OS user or the Tor service account; another account on the
  same computer could otherwise take the port while Tor is closed and pose as Tor. Checked
  before the wallet starts, before node status checks, before every connection through Tor
  (also when an Electrum connection is made again after it dropped, patch 0044), and every
  second (a take-over closes the app; patch 0040). The swap CLI and the seller program (asb)
  check a SOCKS port on the same computer the same way before each connection (patch 0046).
  While the built-in Tor is used, only a listener of your own OS user is accepted, also while
  it restarts. A listener of root counts only if it is a tor program (not a port forwarder such
  as docker-proxy). A Tor address on another computer is refused before anything uses it.
- **Built-in Tor comes back.** If the built-in Tor stops, the app holds its port (nothing goes
  out) and starts Tor again on the same port, a few times with growing pauses; swaps carry on
  once Tor is back. Only if that fails does the app close.
- **An old built-in Tor is flagged.** The app reads the built-in Tor's version, and the Tor
  network's list of recommended client versions from the consensus Tor has checked. Settings >
  Tor shows both. A Tor older than 0.4.8.23 (0.4.8 series) or 0.4.9.6 (0.4.9 series), or any
  older series, has known remote-crash bugs: new swaps are refused at once. If the network calls
  the version unrecommended or obsolete, a warning shows at once. Unrecommended stays a warning
  (Tor marks versions unrecommended with routine point releases); new swaps stop only once this
  computer has seen the version obsolete for 30 days. The first-seen date is
  kept on disk, so a restart does not reset it. Running swaps always carry on. Install an
  updated Portwallet to clear it. Your own Tor ("Which Tor") is not checked: keep it updated.
- **Bridges where Tor is blocked** (patch 0053). Settings > Tor > Bridges: the Tor Project's
  built-in Snowflake, obfs4 or WebTunnel bridges (lyrebird, which also runs Snowflake from Tor Browser 16, and
  `pt_config.json` come from the same signed Tor Expert Bundle, `fetch-tor.sh`), or bridge
  lines pasted from bridges.torproject.org. Pasted lines must match a strict grammar (known
  transport, IP:port, fingerprint, only that transport's arguments). The app writes Tor's whole
  configuration itself; a `torrc` in the Tor data folder is not read (Settings warns if one is
  there: someone may have told you to put it there). Bridges that cannot be used stop Tor;
  there is no silent direct connection. If Tor has not connected for 3 minutes, a red alert
  names the nearest swap deadline. As a last resort, History > a swap > "Emergency refund" shows
  the signed cancel and refund transactions to broadcast from anywhere (both pay only back to
  this wallet; patch 0054). On a Whonix Workstation, "Which Tor" > "Whonix gateway" uses the
  gateway's Tor (10.152.152.10:9050) instead of Tor over Tor.
- **Lock depth grows with the amount** (patch 0047). Before sending the signature that lets the
  seller take the Bitcoin, the buyer waits until the seller's VEY lock is deep enough that
  rewriting it with rented hash costs at least twice the swap: at least 31 blocks (past the node's deep-reorganisation limit, review R7-4), more for
  larger swaps. Swaps that would not fit before the cancel timelock with margin (slow VEY
  blocks, fast BTC blocks) are refused before any Bitcoin is locked; the approval screen says
  how many confirmations and roughly how long.
- **A wallet password is required** (patch 0056), at least 12 characters, for every new
  wallet and every password change. An older wallet without one can be opened, but a red banner
  stays until a password is set and no swap starts from it. Swap states are stored encrypted with
  a key from the wallet seed (patch 0055), so a copy of the swap database alone does not reveal
  the swap keys. Each swap's own VEY wallet file also has a password, derived from the swap's
  key. Protect the computer too: full-disk encryption (FileVault, BitLocker, LUKS), no cloud
  sync of the data folder.
- **A swap is done only at depth.** The VEY redeem counts as done at 10 confirmations, not at
  the first. Until then the app publishes it again if the node loses it. If a reorganization
  makes it invalid (it replaced the redeem's FCMP++ reference block), the app builds and signs a
  new redeem to the same address. The seller software does the same with its refunds.
- **Copied addresses are watched** (patch 0057). After you copy a deposit or receive address,
  the app checks the clipboard for a few seconds; if another address replaces it (clipboard
  stealing malware), a red warning tells you not to paste. The first and last 6 characters are
  shown to compare by eye, and a QR code is offered.
- **Release notice, never an updater** (patches 0057, 0062). A release build with
  `CAIRNPORT_RELEASE_NOTICE_KEY` (ed25519 public key, hex) and `CAIRNPORT_RELEASE_NOTICE_URL`
  fetches a short notice through Tor, checks its signature against the pinned key and shows the
  new version and the official page. Nothing is downloaded or installed. Cairnport never asks
  for your seed, wallet files or watch key; there is no mobile app or app-store listing.
  The signed notice carries a `sequence` number, an `issued` and an `expires` time (at most 90
  days apart). The app keeps the highest sequence it has accepted
  (`release-notice-state.json` in the app data folder) and refuses an older or expired notice,
  so a mirror or a network attacker cannot replay an old notice to hide a security release. If
  no current notice could be checked for 30 days, Settings shows "could not check for a current
  notice": check the official page by hand. A release build (`CAIRNPORT_RELEASE=1`) refuses to
  compile without the notice key, the notice URL and the verified-seller list
  (`CAIRNPORT_VERIFIED_SELLERS`); see `INSTALLERS.md`.
- **Electrum servers see a fixed share of the wallet** (patch 0061). The wallet's addresses
  are split into groups, and each group always goes to the same independent server: the server
  is picked by hashing the wallet, the group and the server's address (rendezvous hashing), so
  it stays the same across syncs and restarts. If that server fails, the group waits for it and
  moves on only after it has failed for 15 minutes; Cairnport's own servers come last. Adding
  or removing a server moves only the groups that hashed to it.
- **Swap size counts the seller's open swaps** (patch 0060). Quotes carry the VEY the seller
  already has locked in swaps in flight (`open_lock_amount`), and the buyer lowers the largest
  swap it accepts by that amount, so a seller cannot spread one rented-hash rewrite over many
  small swaps that each look safe. A quote without the figure is not offered. This is the
  seller's own figure, and Portwallet cannot check it: the seller's other locks cannot be linked
  to it on the VEY chain. An honest seller also limits its own quotes, but a dishonest seller can
  report 0. Against such a seller the only bound beyond the lock depth is the VEY node's
  deep-reorg limit and the signed checkpoints (`../VEY-CHECKPOINTS.md`). The swap screen says
  so while the swap is agreed.
- **Swaps pause on a refused chain rewrite** (patch 0065). While the VEY node reports that it
  refused a deep reorganization in the last two hours, Portwallet starts no new swap and the
  seller software quotes nothing (`../VEY-CHECKPOINTS.md`, "Pausing on a refused
  reorganization"). Swaps already running carry on; their lock depth and timelocks still apply.
- **Secrets leave the clipboard.** A copied seed phrase, private descriptor or recovery
  View/Spend Key is wiped from the clipboard after 60 s and when the app quits, but only if the
  clipboard still holds it (patch 0043). Clipboard history tools (Windows clipboard history,
  Klipper and similar) may still keep a copy.
- **Strict CSP**, no remote content, links only `https://`.
- **CPFP** only counts unconfirmed parents we signed, and stays inside the usual
  fee caps (20% of amount, 100 000 sat).

## Reviews

- [P1](reviews/REVIEW-P1.md): 1 high (false Tor claims), 1 medium (unwarned remote
  node, https downgrade), 4 low. Fixed in 0015, except the items left for the Tor
  work and later (below).
- [P2](reviews/REVIEW-P2.md): re-review of 0015-0017. 3 medium (https fix broke https
  nodes, set_daemon could downgrade, CPFP counted strangers' payments), 5 low. Fixed
  in 0018.
- [P3](reviews/REVIEW-P3-TOR.md): Tor wiring. 1 high (in-app restart kept the old
  network mode), 3 medium (mode shown vs used, Tor on another computer, refused node
  gave a generic error), lows. Fixed in 0020. No leak path found in the engine routing.
- [P4](reviews/REVIEW-P4-FINISH.md): built-in Tor, Windows/macOS, installer workflow,
  Electrum servers. 2 high (a second launch stopped the first app's Tor; nothing noticed
  Tor dying later), 4 medium, lows. Fixed in 0023 and the build/deploy files.

## Test record (private test chains)

VEY: private FCMP++ testnet (veylorahd 806e8a8 + veylorah-fcmp 0001-0010; 0011 adds a test only). BTC: regtest + electrs.
Seller: `cairnport-swap-seller` at 0.0001 BTC/VEY.

| Test | Result |
|---|---|
| First run: VEY node setup, restart | PASS |
| Create wallet (password, 25-word seed) | PASS |
| Receive 50 + 5 VEY, live balance/history | PASS |
| Reopen with password | PASS |
| BTC wallet funded 0.05 BTC | PASS |
| Seller found via rendezvous, swap 0.01 BTC → 100 VEY | PASS (99.9625 VEY received) |
| Send 0.0003 VEY from the app | PASS |
| After P1/P2 fixes: reopen, sync, `--daemon-ssl disabled`, node status green | PASS |
| CLI swap whose BTC lock spends an unconfirmed deposit (0017) | PASS (lock relayed next to its parent, VEY redeemed) |
| Unit tests bitcoin-wallet (incl. CPFP caps) | 11/11 PASS |
| **Private Tor network** (3 authorities, 3 relays; seller, VEY node and Electrum as onion services) | |
| "Connect to Tor" screen when Tor is missing; save new address, restart | PASS |
| Wallet syncs VEY and BTC through the onion nodes | PASS |
| Swap 0.01 BTC → 100 VEY with the onion seller, all over Tor | PASS (VEY redeemed) |
| BTC refund over Tor (first attempt cut by a test-machine restart) | PASS |
| All app connections during the swap went to the Tor SOCKS port (strace of the app: 64/64) | PASS |
| In-app restart applies a changed Tor setting; outside clearnet value can't override Tor | PASS |
| Tor address on another computer refused; refused VEY node reopens node setup | PASS |
| **Built-in Tor and Windows/macOS work (0021-0023)** | |
| Built-in Tor starts with the app (port chosen by Tor), wallet opens through it, Settings shows "built-in Tor" | PASS |
| App killed, started again at once: the old Tor is stopped, new one starts | PASS |
| Second launch while the app runs: running app's Tor untouched | PASS |
| Built-in Tor killed while the app runs: wallet saved, app closes | PASS |
| Built-in Tor fails to start: setup screen with the reason, no SOCKS address set; "Use my own Tor" restarts with own Tor | PASS |
| CLI swap 0.0012 BTC → VEY over Tor with the 0023 engine | PASS (VEY redeemed) |
| macOS/Windows process code run on Linux against a real wallet-rpc (port owner, wildcard listener, stop_wallet, orphan cleanup) | 4/4 PASS |
| Full Windows build (x86_64-pc-windows-gnu) links; needs only Windows system DLLs + WebView2Loader | PASS |
| Tor bundle check (good, wrong key, changed bundle, changed list, inline signature, bad version) | 6/6 PASS |
| Electrum server stack on regtest: cookie permissions, electrs indexes and answers; onion `torrc` valid | PASS |

![First run](img/first-run-node.png)
![Wallet](img/wallet-home.png)
![Swap offer](img/swap-confirm.png)
![Settings](img/settings.png)
![Connect to Tor](img/connect-to-tor.png)
![Built-in Tor](img/settings-builtin-tor.png)
![Built-in Tor failed](img/builtin-tor-failed.png)
![Swap over Tor](img/swap-done-tor.png)

## Upgrading (read before a release that changes swap settings)

- **Sellers and buyers upgrade together.** Mainnet `bitcoin_cancel_timelock` went from 30 to 72
  blocks. Each side builds the cancel transaction from its own settings, so an old app with a
  new seller (or the reverse) fails at swap setup, before any Bitcoin is locked. The error now
  says that the other side probably runs a different release. Announce the release date to
  sellers first; sellers switch, then apps.
- **Swaps in flight at the upgrade** keep the timelock they were set up with (30), but the new
  release waits for the new lock depth (at least 31 VEY confirmations, more for large swaps).
  A large swap that no longer fits before its cancel time ends in cancel and refund instead of
  completing. Funds are safe. Finish or refund running swaps before upgrading.
- **No downgrade.** From patch 0055 swap states are stored encrypted. An older build cannot read
  them and older builds skip such rows. Patch 0058 also refuses unencrypted rows once a database
  has none left, so an old build's plain rows are not silently mixed in.
- **Quote format.** `open_lock_amount` in quotes is optional: an older seller's quotes are read
  as 0 open swaps, and older apps ignore the field.

## Open

- Explorer and help links open the normal browser, outside Tor (off by default).
- DNS prefetch of link hosts: the `--dns-prefetch-disable` window argument reaches only
  WebView2 (Windows). On Linux (WebKitGTK) and macOS (WKWebView) only the
  `x-dns-prefetch-control` meta tag in `index.html` turns it off; no app link carries an
  `href` that the webview could resolve by itself.
- A swap payout's parent and child are published one at a time: Electrum's package broadcast
  (`blockchain.transaction.broadcast_package`, protocol 1.6) needs a list parameter that the
  electrum-client crate cannot send. A redeem or refund is therefore published only while its
  own fee rate meets the mempool minimum (and its fee plus the child cap reaches the package
  estimate); a parent purged later by a rising mempool minimum comes back only once the
  minimum falls.
- https nodes with certificate pinning (fingerprint field).
- Windows and macOS builds are not yet run on real machines (cross-checked and built
  here for Windows; the workflow builds all four). First run on each system is a manual check.
- Code signing: macOS (Apple Developer ID + notarization) and Windows (code-signing
  certificate) need Cairnport's own accounts; unsigned installers show system warnings.
- macOS: a crash (not a normal exit) leaves wallet-rpc running until the next start,
  which stops it (no parent-death signal on macOS).
- Release notice: the signing key (kept offline), the notice address and the verified-seller
  list need Cairnport's release team. They go into `swap/portwallet/release-inputs/release-notice.txt`
  and `verified-sellers.txt` (reviewed files; the repository variables must match). Until
  they are filled, tag and release builds fail on purpose.
- The emergency refund export needs the app to start with the wallet open; when Tor is blocked
  already at start, use bridges first (or Tor off as a last resort).
- Upstream BTC send/history screens (#748) to port by hand (PR too stale).
- Electrum: Cairnport's own servers are ready to deploy (`deploy/electrum`); they need a
  server/hosting account, then their addresses go into the reviewed file
  `swap/portwallet/release-inputs/electrum-mainnet.txt` (second sweep EP-5). They are added next to the public list, never instead of it
  (swap review H-3). Until then mainnet builds use upstream's public list.
- Outside security review before any mainnet release.
