# REVIEW-P1: Portwallet desktop wallet commit (0b64602, HEAD on f291bc6)

Reviewer: independent security review (read-only). Scope: `git show HEAD`, code files only (Rust, TS/TSX, JSON, TOML, HTML), plus the engine code these files call where it was needed to check a claim.

## Summary verdict

**Not ready to ship as is. One high-severity issue, no critical ones.**

What the commit does well (checked in the code):
- The developer tip is gone. No hard-coded payout address is left in the GUI. `buyXmr` sends 100% to the user's address, and the engine still checks the address network (`assert_network`).
- The frontend no longer calls api.unstoppableswap.net, CoinGecko or Kraken. The built bundle in src-gui/dist contains no third-party hosts apart from library doc strings. The updater plugin is removed from Cargo, lib.rs, the capabilities and tauri.conf.json.
- The CSP is tight: `script-src 'self'`, no `unsafe-eval`, `connect-src` limited to IPC, and frames, objects and forms blocked. The built index.html has no inline scripts. Because of `script-src 'self'`, a `javascript:` href cannot run.
- Both `initialize_context` and `change_monero_node` refuse `MoneroNodeConfig::Pool` on the Rust side, so the webview cannot quietly switch VEY to the public pool.
- The wallet-rpc pin fails closed on mainnet: if no hash is set, or the binary path is not absolute, `check_wallet_rpc_binary` bails.

The high finding is a privacy problem: the UI promises Tor protection the code does not give, while the wallet contacts about ten third-party Electrum servers on clearnet.

## Findings

### 1. HIGH: Tor claims in Settings are false; BTC Electrum and VEY node traffic goes over clearnet
- **Where:**
  - src-gui/src/renderer/components/pages/help/SettingsBox.tsx:762 (Use Tor tooltip)
  - SettingsBox.tsx:794 (Route VEY traffic through Tor)
  - src-gui/src/store/features/settingsSlice.ts:140, which sets `enableMoneroTor: true` with the comment "VEY wallet traffic goes through Tor by default"
- **What's wrong:**
  - The tooltip says Tor "Routes all of the wallet's network traffic through Tor so sellers, Electrum servers and nodes do not see your IP address." Only libp2p (seller) traffic uses the Tor client.
  - **Electrum:** `init_bitcoin_wallet` (swap/src/cli/api.rs:1009) and `CheckElectrumNodeArgs::request` (swap/src/cli/api/request.rs:1886) build `bitcoin_wallet::Client` with no proxy. Neither bitcoin-wallet nor electrum-pool has any SOCKS or Tor code. `updateAllNodeStatuses` (src-gui/src/renderer/rpc.ts:243, every 2 min from background.ts:96) connects directly to every default mainnet Electrum server (src-gui/src/store/defaults.ts: Blockstream, Stackwallet, Cakewallet, ACINQ, Mullvad and others, 10 in total). Wallet sync then sends the user's script hashes to them, also directly.
  - **VEY:** `enable_monero_tor` only applies to the monero-rpc-pool (swap/src/cli/api.rs:654), and the pool is never used now because only `SingleNode` is allowed. `veylorah-wallet-rpc` is started with `--daemon-address` and no `--proxy` (monero-sys/src/lib.rs:532-573). `daemon_call` uses a `.no_proxy()` client. A remote VEY node therefore sees the user's IP, and the new 5-second event poller hits it constantly.
  - The commit message also says "No calls to ... third parties", which is not true for Electrum.
- **Fix:**
  - Rewrite the tooltips so they say only what is routed: peer-to-peer and seller connections use Tor; Electrum and the VEY node do not.
  - Remove the VEY Tor toggle, or wire it up: start wallet-rpc with `--proxy 127.0.0.1:<socks port>` and send `daemon_call` through the same SOCKS proxy (needs a SOCKS port from arti or a system Tor).
  - Either route Electrum through Tor, or ship an empty default Electrum list and ask the user on first run, the same way the VEY node is set up.
  - At minimum, stop the 2-minute status ping of every default server.

### 2. MEDIUM: First-run node setup accepts any remote plain-http node with no warning, though swap safety depends on that node
- **Where:**
  - src-gui/src/renderer/components/modal/context-error/VeyNodeSetup.tsx:14 (`NODE_URL = /^https?:\/\/[^\s/]+:\d{1,5}\/?$/`)
  - the SettingsBox.tsx MoneroNodeUrlSetting field
  - monero-sys/src/lib.rs:139 (`host_port` drops the scheme)
- **What's wrong:**
  - swap/src/cli/command.rs:95-97 says the buyer checks the seller's VEY lock only against this node: "wallet2 takes block transaction hashes from the daemon unchecked".
  - The GUI accepts `http://any.host:port`. A remote node reached over clearnet HTTP can be impersonated or tampered with by anyone on the network path (ISP, Wi-Fi, a malicious exit if it is later routed through Tor). Such an attacker could report a fake VEY lock. The buyer would then send the encrypted signature and lose the BTC.
  - The user is not put on a pool silently: the Rust guard and the frontend both force `SingleNode`. But the text only says "a node you run or trust" and does not flag plaintext or remote nodes.
  - `Daemon.ssl` is parsed, but `--daemon-ssl enabled` is never passed to wallet-rpc. Upstream wallet2 defaults to `autodetect`, which falls back to plaintext, so `https://` gives no downgrade protection. This is uncertain: I did not check Veylorah's default for `--daemon-ssl`.
  - The node URL regex allows `user:pass@host`, and that URL is logged in `logger.info({ tauriSettings })` (rpc.ts:230). Low impact.
- **Fix:**
  - Accept loopback (127.0.0.0/8, ::1, localhost) without friction. For any other host, show a blocking warning that a dishonest or intercepted node can make the user lose BTC in a swap, and require an explicit confirmation.
  - Refuse `http://` for non-loopback hosts, or allow it only for `.onion` once Tor routing exists.
  - When the URL is https, pass `--daemon-ssl enabled`, plus `--daemon-ssl-allowed-fingerprints` or a CA option if possible.
  - Remove credentials from node URLs before logging them.

### 3. LOW: Wallet-rpc pinning is skipped when the bundled binary is missing, and the bundle does not ship it
- **Where:** src-tauri/src/main.rs:16-41; src-tauri/tauri.conf.json (no `externalBin`)
- **What's wrong:**
  - The pin is only set when `veylorah-wallet-rpc` exists beside the executable. `tauri.conf.json` and `tauri.windows.conf.json` declare no `externalBin` or resource for it, so a standard `tauri build` bundle does not contain it.
  - **Mainnet** then falls back to `veylorah-wallet-rpc` on PATH and fails closed: no hash, so `check_wallet_rpc_binary` bails. This is safe, but the release is unusable unless packaging is fixed.
  - **Testnet** runs whatever `veylorah-wallet-rpc` is first on PATH, with no hash check, and hands it the wallet password and seed.
  - A user- or launcher-set `CAIRNPORT_VEY_WALLET_RPC` or `CAIRNPORT_VEY_WALLET_RPC_SHA256` overrides the compiled pin (main.rs:19, 36). This needs control of the environment, which already means code execution, so it is informational.
  - Not fixed by this commit: the hash is checked on a file read and the binary is spawned later by path (TOCTOU). That is safe only while the install directory is not user-writable.
  - Nothing breaks the build when `PORTWALLET_VEY_WALLET_RPC_SHA256` is unset.
- **Fix:**
  - Add the binary as a Tauri `externalBin` sidecar.
  - Make release builds fail at compile time when `PORTWALLET_VEY_WALLET_RPC_SHA256` is unset (`build.rs` check or `env!` behind a release cfg).
  - When the compiled pin is present, always export it, even if the binary is not beside the exe, so a PATH fallback is also checked.
  - Consider ignoring user overrides in release builds, or hashing and spawning from an fd or a copy in a private directory.

### 4. LOW: macOS and Windows bundles are built but cannot work
- **Where:** monero-sys/src/lib.rs:385 (`bin.starts_with('/')`), lib.rs:456 (`port_owned_by` returns `false` off Linux); tauri.conf.json `targets` includes `dmg`, `nsis` and `app`
- **What's wrong:** On Windows, a pinned absolute path such as `C:\...` is rejected. On every non-Linux OS, every wallet RPC call fails at the port-ownership check. Users who install the dmg or nsis build get a wallet that cannot open. This is fail-safe, not a funds risk.
- **Fix:** Limit `targets` to `appimage` and `deb` until the macOS and Windows checks exist. Use `Path::is_absolute()` instead of `starts_with('/')`.

### 5. LOW: Event poller holds a listener mutex while calling callbacks, does wasteful polling, and stops all updates when the node is down
- **Where:** monero-sys/src/lib.rs:862-906; monero-wallet/src/wallets.rs:224
- **What's wrong:**
  - **No deadlock or panic risk found.** The TauriWalletListener callbacks only call `Throttle::call` and spawn tasks. `for_each_listener` holds a `std::sync::Mutex` while calling listener code and `expect`s it is not poisoned, so a listener that panics or re-enters `add_listener` would deadlock or panic the poller later. This is fragile, not broken today.
  - **Load:** every 5 s the poller makes about 4 RPCs: wallet `get_height`, daemon `get_height`, and `get_balance` twice. The second `get_balance` is redundant: the same call is made twice. Each wallet-rpc call is two HTTP round trips (digest probe) plus a /proc scan. `on_refreshed` is forced every 30 s, which triggers a full `history()` (get_transfers) every 30 s. With large histories that adds steady CPU and IO; it is not dangerous.
  - **Node down:** the poller requires `sync_progress` (a daemon call), `total_balance` and `unlocked_balance` to all succeed. While the node is unreachable, balance and history updates stop entirely, even though the wallet could report its cached balance.
  - The upgraded strong handle is held across up to three calls with a 600 s client timeout, so wallet close can be delayed by up to about 10 minutes when the node hangs. Minor.
- **Fix:**
  - Clone the listener list out of the lock, or make listeners `Arc` and copy them, before calling the callbacks.
  - Use one `get_balance` call.
  - Fire `on_refreshed` only when the balance or the wallet height changes (or use `get_transfers` with a `min_height` filter).
  - Treat the daemon-height failure separately from the balance query.

### 6. LOW: Explorer URL templates are not validated like the other brand links
- **Where:** src-gui/src/utils/conversionUtils.ts:41-58; src-gui/src/brand.ts:44-46
- **What's wrong:**
  - `link()` only accepts `https://` brand URLs. `VITE_BRAND_*_EXPLORER_TX_URL` is used raw: `template.replace("{txid}", txid)`, with no scheme check and the testnet flag ignored, so testnet transactions would open the mainnet explorer.
  - The value is set at build time only, the txid is checked to be 64 hex digits, CSP blocks `javascript:`, and the opener default scope covers only http(s), mailto and tel. The risk is low (for example a build that ends up with an `http://` explorer).
- **Fix:** Pass the template through the same https-only check as `link()`. Add separate testnet templates, or hide explorer links on testnet.

### 7. INFO: Settings leftovers and inconsistencies
- SettingsBox.tsx:346/355 still disables the VEY node URL field when the persisted `useMoneroRpcPool` is true, and the toggle that would clear it has been removed. A fresh install defaults to false, and the new app identifier means no upstream store is migrated, so the risk is only for imported or old state. **Fix:** drop the `disabled` binding and force `useMoneroRpcPool` to false in a migration.
- `updateAllNodeStatuses` (rpc.ts:250) still branches on `useMoneroRpcPool`.
- The placeholder port differs between Settings (`http://127.0.0.1:48081`) and first-run setup (`http://127.0.0.1:18081`). Pick the real VEY RPC port.
- `@tauri-apps/plugin-updater` is still in src-gui/package.json:35 but unused. Remove it.
- swap-env/src/defaults.rs:57 still lists `tcp://electrum.eigenwallet.org:22293` (ASB config default, not the GUI). Remove it for consistency with the commit's claim.
- brand.ts refers to docs/wallet/BRANDING.md, which is not in this commit.
- The seed-entry text says "25-word VEY seed phrase". **Unverified:** whether Veylorah's Carrot wallets use 25-word seeds. Check against veylorah-wallet-rpc.

### 8. INFO: Things checked and found OK
- **Capabilities** (src-tauri/capabilities/default.json, desktop.json) only removed the updater permission. `opener:default` (http, https, mailto, tel and reveal-item-in-dir) is unchanged from upstream.
- **No remaining outbound hosts:** no `fetch(`, `XMLHttpRequest` or `WebSocket` in src-gui/src. Every `openUrl` target comes from brand settings or the fixed GitHub credit URLs. Default rendezvous points are empty.
- **Address check:** `isXmrAddressValid` accepts only M/N, 95 or 106 base58 characters, which matches 1-byte prefixes 121-126. The network is enforced in Rust (`MoneroAddressPool::assert_network`, request.rs:1079).
- **Secrets:** no new logging of passwords or seeds. The RPC login stays in a 0600 file, unchanged.
- **main.rs** `set_var` runs before any thread is started; correct use of the unsafe API.
