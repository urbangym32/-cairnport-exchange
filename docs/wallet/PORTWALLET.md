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
  release build (`CAIRNPORT_BTC_CHECKPOINTS`, see `INSTALLERS.md`; a release build fails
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

## Open

- Explorer and help links open the normal browser, outside Tor (off by default).
- https nodes with certificate pinning (fingerprint field).
- Windows and macOS builds are not yet run on real machines (cross-checked and built
  here for Windows; the workflow builds all four). First run on each system is a manual check.
- Code signing: macOS (Apple Developer ID + notarization) and Windows (code-signing
  certificate) need Cairnport's own accounts; unsigned installers show system warnings.
- macOS: a crash (not a normal exit) leaves wallet-rpc running until the next start,
  which stops it (no parent-death signal on macOS).
- Bridges for censored networks: advanced users can add them to `torrc` in the Tor data
  folder; pluggable transports are not shipped yet.
- Upstream BTC send/history screens (#748) to port by hand (PR too stale).
- Electrum: Cairnport's own servers are ready to deploy (`deploy/electrum`); they need a
  server/hosting account, then their addresses go into the repository variable
  `CAIRNPORT_ELECTRUM_MAINNET`. They are added next to the public list, never instead of it
  (swap review H-3). Until then mainnet builds use upstream's public list.
- Outside audit before any mainnet release.
