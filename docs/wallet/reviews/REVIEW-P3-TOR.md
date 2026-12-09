# Review P3: Portwallet Tor by default (commit ee51ff8)

Reviewer: independent security review (read-only). Repo `/home/claude/pw/cps`, branch `portwallet-tor`, HEAD `ee51ff8`
("Portwallet Tor by default (app side of patch 0013)"). Engine side: `ed6347a` (`cairnport-net`).
Nothing was built or run. Library behaviour was checked in the vendored sources under `~/.cargo/registry`
(tauri 2.12.7, tauri-plugin-store 2.5.1, tauri-plugin-process 2.4.0, dirs 6/7, electrum-client 0.24.1).

## Verdict

**Do not ship as is: one high finding must be fixed first (F1). The rest can follow.**

The engine routing holds up. I found no code path in the app or the engine it starts that connects directly or
looks up a remote name on this machine in Tor mode. In-process arti is off, and libp2p dials go only to loopback
or the Tor SOCKS port. Electrum, mempool.space, the node probes, the wallet-rpc `--proxy` and the daemon calls
all go through `cairnport-net`. The CSP blocks webview fetches, there is no updater, and an invalid mode
fails closed.

The weak point is how the app passes the user's choice to the engine. The app sets the choice as environment
variables, and the env-wins rule cannot tell an operator override apart from a value inherited from the app's
previous run. On Linux and Windows, Tauri's `relaunch()` passes the old process's environment to the new one.
So the in-app restart paths ("Restart GUI", "Save and restart", and both buttons on the new Connect to Tor
screen) never apply a changed Tor setting. In one direction this is a real leak: the user turns Tor on in
Settings, presses Restart GUI, and the app keeps running on clearnet while Settings says Tor is on. Nothing in
the UI shows the mode the engine actually uses.

## Findings

### F1. HIGH: an in-app restart keeps the old network mode (Linux and Windows). Turning Tor on and restarting stays on clearnet
- `src-tauri/src/main.rs:75-91` (`apply_network_setting`). If `CAIRNPORT_NETWORK` is already in the
  environment, the function returns early (line 76). Otherwise it calls `set_var` on the process's own
  environment (lines 83-88).
- `tauri-2.12.7/src/process.rs:83`. `restart()` runs `Command::new(path).args(..).spawn()`, so the child
  inherits the full environment, including the `CAIRNPORT_NETWORK` and `CAIRNPORT_TOR_SOCKS` values set at
  lines 83-88. `request_restart` (`app.rs:633-641`), which `tauri-plugin-process` `restart` calls, ends up there.
- In-app relaunch callers: `TorSetup.tsx:41`, `VeyNodeSetup.tsx:76`, `ContextErrorDialog.tsx:83`, and
  `DaemonControlBox.tsx:101` ("Restart GUI", shown right under Settings on `SettingsPage.tsx:28-29`).
- What goes wrong:
  - **Leak direction.** The app runs on clearnet. The user switches "Use Tor" on; the tooltip says "Restart the
    app to apply". The user presses "Restart GUI". The child inherits `CAIRNPORT_NETWORK=clearnet`, returns at
    line 76, and runs on clearnet. Settings shows Tor on, and nothing shows the real mode (see F2). The same
    happens if the user starts the app with a remote node and later fixes things through VeyNodeSetup.
  - **Connect to Tor screen does nothing.** With Tor missing at 9050, "Save and retry with Tor" with
    127.0.0.1:9150 (Tor Browser) restarts with the inherited `CAIRNPORT_TOR_SOCKS=127.0.0.1:9050`, and the same
    screen comes back. "Turn Tor off and restart" restarts with the inherited `CAIRNPORT_NETWORK=tor`, and the
    same screen comes back. This fails closed, but the main onboarding fix never works until the user quits and
    starts the app again by hand.
- macOS bundled `.app`: `restart_macos_app` (`process.rs:111-123`) relaunches through `/usr/bin/open -n`
  (LaunchServices), which should not pass on the parent's environment. So macOS is probably not affected.
  **Unverified.** Unbundled or dev macOS runs fall through to the plain `Command::spawn` and are affected.
- Fix (preferred): stop using the environment as the channel inside the app. Add a setter to `cairnport-net`
  (for example `pub fn init(mode: Result<Mode,String>)` that fills `MODE`, failing if it is already set) and
  call it from `main` with the mode from the saved settings. Then `set_var` and its `unsafe` go away too.
  Keep the operator override as an explicit, separately named variable. Alternative: set a marker
  (`PORTWALLET_NETWORK_FROM_SETTINGS=1`) together with the two variables, and when the marker is present, ignore
  the inherited values and read the settings again. Either way, add a test: change the setting, call
  `relaunch()`, and assert the new mode.

### F2. MEDIUM: the UI shows the saved setting, not the mode the engine actually uses
- `SettingsBox.tsx:290, 407-418, 771-822`, `VeyNodeSetup.tsx:60-64` and `rpc.ts:182` all use `settings.enableTor`.
  The engine mode is fixed at process start (`cairnport-net/src/lib.rs:23,60`) and can differ from that value
  for three reasons: (a) the user changed the switch and has not restarted yet; (b) F1; (c) a `CAIRNPORT_NETWORK`
  in the user's environment wins (`main.rs:76`). For example, a `CAIRNPORT_NETWORK=clearnet` left over from CLI
  use runs the whole wallet on clearnet while Settings shows "Use Tor" on and no warning.
- The env-wins rule also works in the unsafe direction: the environment can make the app less private than the
  user chose, without telling them.
- The node rules in the UI (`refusedInTor`, the Settings caption) are therefore judged against the wrong mode
  while a restart is pending.
- Fix: add a Tauri command `get_network_mode` that returns `cairnport_net::mode()`. Show the effective mode
  permanently (for example a status chip "Tor 127.0.0.1:9050" or a red "Clearnet"). In Settings, show "pending
  restart" when the stored setting differs from the effective mode. Base the node checks on the effective mode,
  or on both. Let an environment override only make things stricter (`tor`), or at least show a visible banner
  when it forces clearnet against the user's setting.

### F3. MEDIUM: a SOCKS port on another computer is accepted without warning, and the link to it is plaintext
- `cairnport-net/src/lib.rs:39-49` accepts any RFC1918 or ULA address for `CAIRNPORT_TOR_SOCKS`. The UI pattern
  `TorSetup.tsx:21-23` accepts any host. The UI text says "on this computer" (`TorSetup.tsx:47-50`,
  `SettingsBox.tsx:800`), but nothing enforces it or warns.
- Effect with a LAN Tor (for example 192.168.1.5:9050): the hop from the app to Tor is plain TCP on the LAN. It
  carries in cleartext:
  - every destination name (onion addresses of sellers and nodes, Electrum host names);
  - the isolation login `cairnport-<host>` (`lib.rs:146-164`);
  - the plain-HTTP VEY daemon RPC and `tcp://` Electrum traffic "protected" by `.onion`.

  Anyone on the LAN (or an ARP or DHCP spoofer pretending to be the SOCKS server) can read the destinations, fake
  daemon replies (the swap-lock check that P2 protects), or just connect everything directly and see the
  traffic. The UI meanwhile drops the remote-node warning for `.onion` nodes (`VeyNodeSetup.tsx:41-42`) because
  it treats Tor as an end-to-end secure channel.
- Fix: in the app, accept only loopback for the SOCKS address (127.0.0.0/8, ::1), both in the UI pattern and by
  having `main` or the new `init` refuse anything else. If LAN Tor must be supported, put it behind an explicit,
  acknowledged "Tor on another computer" option with a warning, and treat `.onion` plain-HTTP nodes as remote
  (needing acknowledgement) in that mode.

### F4. MEDIUM: upgraded users with a remote clearnet VEY node, or a refused node saved in Settings, get stuck in a dead-end dialog
- Tor is now on by default. Before this commit, a user could save a remote `http://` node after acknowledging
  a warning (P1 and P2 builds). After upgrading, `initialize_context` passes the Tor check (`commands.rs:190-208`),
  then the wallet start refuses the node (`monero-sys/src/lib.rs:559-560`, `cairnport-net/src/lib.rs:117-124`).
  The error does not contain either setup marker, so `ContextErrorDialog.tsx:55-90` shows the generic "Failed to
  start" modal. Its only button is Restart, and the dialog cannot be closed, so Settings is out of reach. The
  message tells the user to "set CAIRNPORT_NETWORK=clearnet", which a GUI user cannot act on. Settings can also
  still save a refused node with only a caption (`SettingsBox.tsx:300-311, 407-412`), which leads to the same
  dead end.
- Fix: in `initialize_context`, run `cairnport_net::node_route(host)` on `settings.monero_node_config`'s host
  next to the Tor check, and on refusal return a marker that opens VeyNodeSetup. VeyNodeSetup should offer to
  replace the node and, behind the same acknowledgement as TorSetup, to turn Tor off. Optionally make the Settings
  field refuse (not only caption) a node the effective mode would refuse.

### F5. LOW: SOCKS address checks differ between UI and engine, and the engine's errors name environment variables
- The UI accepts host names and ports up to 99999 (`TorSetup.tsx:21-23`, used in `SettingsBox.tsx:808-815`).
  The engine requires an IP literal and a valid port (`lib.rs:35-38`) and rejects 0.0.0.0 or public IPs
  (`lib.rs:46-50`). `localhost:9050` passes the UI and fails at start with "CAIRNPORT_TOR_SOCKS must be
  ip:port". This fails closed and lands back on the Tor screen, but only after F1 is fixed. Otherwise it loops.
- The reachability check (`commands.rs:193-199`) only checks that something accepts TCP. A non-Tor service on
  9050 passes it and then every connection fails with SOCKS errors (fails closed).
- Fix: use one shared rule: an IPv4 or bracketed IPv6 literal, loopback only (see F3), port 1-65535. Optionally
  run a SOCKS5 greeting (`05 01 00` should be answered with `05 00` or `05 02`) instead of a bare TCP connect.
  Turn engine errors into GUI wording, or map them in `initialize_context`.

### F6. LOW: an onion node is accepted with no warning when Tor is off, and the engine refuses it with a CLI hint
- `VeyNodeSetup.tsx:41-42`. `.onion` never "needs a remote-node warning", whatever the mode, and with Tor off
  `remote` is false, so the form saves it straight away. In clearnet mode the engine refuses onions
  (`cairnport-net/src/lib.rs:106-108`: "it needs CAIRNPORT_NETWORK=tor"). Start then fails in the generic dialog
  (F4).
- A smaller mismatch: the UI checks `host.endsWith(".onion")` and so rejects `x.onion.` (trailing dot), which
  the engine accepts (`lib.rs:89-91`). This errs on the safe side.
- Fix: with Tor off, refuse `.onion` in the UI with "an onion node needs Tor on". Share one host
  classification (loopback / onion / remote) between UI and engine wording.

### F7. LOW: the default Electrum list includes servers that Tor mode refuses, and the Electrum field text is outdated
- `src-gui/src/store/defaults.ts:58-69`. Mainnet defaults include `tcp://bitcoin.lu.ke:50001`,
  `tcp://bitcoin.aranguren.org:50001` and `tcp://electrs.cakewallet.com:50001`. Testnet includes
  `tcp://testnet.aranguren.org:51001`, and the engine fallback for testnet is `tcp://electrum.blockstream.info:60001`
  (`swap/src/cli/command.rs:23`). `electrum_route` refuses all of these in Tor mode (`lib.rs:130-145`, which is
  correct and fails closed). They then show as "unavailable" with no reason, and the testnet fallback alone can
  never work in Tor mode. The Electrum tooltip (`SettingsBox.tsx:229`) still says the GUI "will choose from a
  list of known servers at random".
- Fix: in Tor mode, drop or mark refused `tcp://` entries in the UI ("refused in Tor mode"). Use an `ssl://`
  testnet fallback. Correct the tooltip.

### F8. LOW: "View on Explorer" and the help links open the system browser outside Tor, with no warning
- `TransactionItem.tsx:195-205`, `SendSuccessContent.tsx:100-112`, `HistoryRowExpanded.tsx:103-106`,
  `ContactInfoBox.tsx:22`, `LicenceBox.tsx:28-38`, `ExternalLink.tsx:12`, `LinkIconButton.tsx:13`
  (`opener:default` in `capabilities/default.json:17`).
- Explorer templates are empty by default (`brand.ts:18-53`), so a default build shows no explorer button.
  A branded build that sets `VITE_BRAND_*_EXPLORER_TX_URL` would open a txid in the user's normal browser,
  linking the user's IP to the transaction, while the wallet claims everything goes through Tor. The GitHub and
  support links leak less, but they are also outside Tor.
- Fix: in Tor mode, offer only "copy link" (or show a confirmation that the link opens outside Tor) for
  explorer and other external links. Optionally narrow the opener scope to the known URLs.

### F9. LOW: misleading or stale text
- `SettingsBox.tsx:754` "Connect to onion services": the switch has no effect in Tor mode (`swarm.rs:180-181`
  always allows onion dials when the SOCKS transport is in use), and "maker wormholes" do not exist on the
  SOCKS transport (`swarm.rs:78-85` wormholes = None). Hide it, or say "always on in Tor mode".
- `SettingsBox.tsx:782` "Restart the app to apply": not true for the in-app "Restart GUI" until F1 is fixed.
- `SettingsBox.tsx:782` "none of them see your IP address": true for the remote hosts; add that a Tor exit
  sees `ssl://` Electrum metadata (not contents) and that loopback services are reached directly. Optional.
- `settingsSlice.ts:38` ("Whether to enable Tor for p2p connections") and `:144`
  (`enableMoneroTor` "not used yet; the VEY node connection is direct until the Tor work lands"): both are
  stale now that one switch covers everything. `TauriSettings.use_tor` and `enable_monero_tor` (`rpc.ts:224-226`)
  are ignored or have no effect in Tor mode. Remove them or mark them as ignored.
- Engine errors shown in the GUI mention `CAIRNPORT_NETWORK` and `CAIRNPORT_TOR_SOCKS` (`lib.rs:31-33, 38, 107, 121`;
  shown via `commands.rs:191` and in the generic dialog). Reword them for the app (see F4/F5).

### F10. INFO: `apply_network_setting`: reading the settings file, defaults, timing, paths. Correct apart from F1/F2
- **File format.** The JS store `LazyStore("settings.bin")` (`storeRenderer.ts:24`) writes through
  tauri-plugin-store's default serializer `serde_json::to_vec_pretty` (`tauri-plugin-store-2.5.1/src/lib.rs:339-342`).
  redux-persist key `persist:settings`. Each field is a JSON string, because the adapter's `JSON.parse(value)` at
  `storeRenderer.ts:35` parses only the outer object. `main.rs:52-69` reads exactly that shape:
  `"enableTor": "true"` and `"torSocksAddress": "\"127.0.0.1:9050\""`. The reasoning is checked against the
  source, but I did not run it against a real file.
- **Missing, corrupt or odd files.** No file, a parse failure, a missing key, a non-string field or a non-bool
  value all give Tor on 127.0.0.1:9050 (`main.rs:63-68`). This is the correct fail-safe default. A file that is
  unreadable because of permissions also gives Tor. An old state without `torSocksAddress` gives the default
  (and redux-persist level-1 merge does the same in the UI).
- **Flush before relaunch.** `persistor.flush()` reaches the nested `settings` persistoid through FLUSH, and the
  adapter awaits `tauriStore.save()` (`storeRenderer.ts:33-37`), so the file is written before `relaunch()`. This
  is the same pattern as VeyNodeSetup, checked by reasoning about redux-persist v6, **not run**.
- **Path.** `dirs::data_dir()/com.cairnport.portwallet/settings.bin` matches Tauri's `app_data_dir()`
  (`tauri-2.12.7/src/path/desktop.rs:251-256`: `dirs::data_dir().join(identifier)`, no
  `appDirectoriesOverride` in `tauri.conf.json`). Store path base is `BaseDirectory::AppData`
  (`tauri-plugin-store-2.5.1/src/store.rs:40-44`). The app uses dirs 6, Tauri uses dirs 7, and both give the same
  results: Linux `$XDG_DATA_HOME` or `~/.local/share`, macOS `~/Library/Application Support`, Windows
  `FOLDERID_RoamingAppData`. The identifier matches `tauri.conf.json:4`. A future `appDirectoriesOverride` would
  silently break this. A comment or a test tying the two together would help.
- **`set_var` timing.** It is the first call in `main` (`main.rs:94`), before `use_bundled_wallet_rpc` and
  before `run()` builds the Tokio runtime (`lib.rs:91-97`). No Rust std threads exist yet, and nothing links C++
  with static constructors (monero-sys now starts `wallet-rpc` as a separate process and has no FFI). So no
  thread is running and the `unsafe` is sound. F1's preferred fix removes it anyway.
- **Environment precedence.** If the environment holds `CAIRNPORT_NETWORK`, it wins over the setting. With Tor
  chosen, an environment `CAIRNPORT_TOR_SOCKS` wins over the saved address, and the Connect to Tor screen then
  shows the saved address in the field while the error names the other one. See F1 and F2 for why this rule is a
  problem.

### F11. INFO: leak sweep in Tor mode. No direct connection or local DNS lookup of remote names found
Checked with `grep` over the workspace (target/ excluded) and by reading the code:
- **In-process arti off.** `commands.rs:225` `.with_tor(false)`, and `api.rs:642-646` does not create a Tor
  client when `is_tor()`. No RPC pool in Tor mode (`api.rs:660`), and `initialize_context` refuses Pool anyway
  (`commands.rs:172-182`).
- **libp2p.**
  - With a SOCKS port, `swarm::cli` uses `cairnport_socks::transport` only (`swarm.rs:163-173`): loopback TCP,
    or SOCKS5 with ATYP 3 (domain), so no DNS transport and no websockets. `tor_target` covers onion3, dns* and
    non-loopback ip4/ip6.
  - Rendezvous and seller addresses that are not onions go through Tor exits. That is acceptable: noise plus
    the PeerId authenticate the peer.
  - Relay circuits ride on the same transport.
  - An invalid mode bails out (`swarm.rs:164-166`).
- **Electrum.** `electrum-pool/src/lib.rs:556-569` uses `electrum_route`. electrum-client 0.24.1 `new_proxy` and
  `new_proxy_ssl` hand the target to SOCKS unresolved (`raw_client.rs:481-532`), and TLS checks the domain. The
  old bdk 0.28 / electrum-client 0.12 is only used for migration types (`wallet.rs:3609-3612`), with no
  connections.
- **mempool.space.** `bitcoin-wallet/src/wallet.rs:3552` uses `reqwest_builder` (socks5h). Adding a proxy turns
  off reqwest's system proxy.
- **Node probes.** `CheckMoneroNodeArgs` (`request.rs:1844-1857`) checks the route first and then uses the
  socks5h client. `CheckElectrumNodeArgs` (`request.rs:1891-1910`) goes through `bitcoin_wallet::Client` →
  electrum-pool factory.
- **VEY wallet-rpc.** `--proxy` from `wallet_rpc_proxy_args` (`monero-sys/src/lib.rs:559-562`). Daemon calls and
  the regtest probe use `node_route` and `reqwest_builder_no_system_proxy` (`lib.rs:369-372, 823-824`).
  `set_daemon` refuses a change of route (`lib.rs:964-969`). The loopback wallet-rpc client uses `no_proxy` and
  127.0.0.1 only (`lib.rs:619-628`). Send addresses are parsed in Rust before they reach wallet-rpc
  (`request.rs:842-843`), so there are no OpenAlias DNS lookups. **Unverified:** that the VEY wallet-rpc fork
  passes `--proxy` host names to SOCKS unresolved (upstream Monero uses socks4a for names) and makes no other
  outside connections (DNS checkpoints or update checks).
- **Update check.** `swap/src/common/mod.rs:18-28` is off unless `CAIRNPORT_UPSTREAM_VERSION_CHECK` is set, and
  even then uses `reqwest_builder`. No tauri updater or http plugin (`package.json:28-34`, `lib.rs:105-107`).
- **Webview.** The CSP `connect-src 'self' ipc: http://ipc.localhost`, `img-src 'self' data: blob:`,
  `font-src 'self' data:` (`tauri.conf.json:24`) blocks outside fetches. `api.ts` stubs all upstream calls (fiat
  prices, alerts, feedback). **Unverified:** background traffic of the system webview itself (WebView2 SmartScreen
  or component updates on Windows), which is outside the app's control. Worth a line in the docs.
- **Remaining `reqwest::Client::new()`.** Only in swap-feed binaries, the ASB, the harness, and tests
  (`swap/src/monero/wallet_rpc.rs:100-170` are mockito tests). None of these runs in the app.
- **Loopback.** `localhost` on the direct route (Electrum and reqwest) is resolved by the OS resolver (normally
  the hosts file, not the network). `cairnport_net::connect` avoids this, but those clients do not. Negligible.

### F12. INFO: the Connect to Tor flow cannot switch to clearnet silently
Clearnet in the app takes the TorSetup checkbox together with the "Turn Tor off and restart" button
(`TorSetup.tsx:72-93`), or the Settings switch with its warning caption (`SettingsBox.tsx:785-792`). Nothing else
writes `enableTor=false`: `resetSettings` restores `true`. The dialog cannot be dismissed (`disableEscapeKeyDown`,
no onClose), and while it is shown no context exists, so nothing connects. One gap remains: the clearnet path
through the environment (F1/F2).
