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

## Build

```
cd src-gui && yarn install && yarn build      # frontend
cargo build -p portwallet --release --features tauri/custom-protocol
```

Put `veylorah-wallet-rpc` next to the `portwallet` binary. Set
`PORTWALLET_VEY_WALLET_RPC_SHA256` at build time; on mainnet the engine refuses an
unpinned wallet-rpc.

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

## Test record (private test chains)

VEY: private FCMP++ testnet (veylorahd 806e8a8 + veylorah-fcmp 0001-0010). BTC: regtest + electrs.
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

![First run](img/first-run-node.png)
![Wallet](img/wallet-home.png)
![Swap offer](img/swap-confirm.png)
![Settings](img/settings.png)
![Connect to Tor](img/connect-to-tor.png)
![Swap over Tor](img/swap-done-tor.png)

## Open

- Ship Tor with the installer (now the user installs Tor or uses Tor Browser).
- Explorer and help links open the normal browser, outside Tor (off by default).
- https nodes with certificate pinning (fingerprint field).
- Linux only for now: macOS/Windows bundles need the wallet-rpc path and
  port-ownership checks ported (review P1-4).
- `veylorah-wallet-rpc` is not yet bundled by the installer (`externalBin`).
- Upstream BTC send/history screens (#748) to port by hand (PR too stale).
- Electrum: the mainnet default list is upstream's public servers; `tcp://` ones are
  refused in Tor mode. Replace with Cairnport's own (onion) servers before release.
- Outside audit before any mainnet release.
