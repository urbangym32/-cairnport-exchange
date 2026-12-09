# Review P4-FINISH: patches 0021/0022, installer pipeline, Electrum deployment

Reviewer: independent adversarial review (read-only; no builds run in /tmp/pt).
Scope: `swap/patches/eigenwallet/0021-*.patch`, `0022-*.patch` (read against the patched tree in
`/tmp/pt/core`), `.github/workflows/portwallet-installers.yml`, `swap/portwallet/fetch-tor.sh`,
`swap/portwallet/prepare-tree.sh`, `deploy/electrum/*`.

## Verdict: approve with fixes

The overall design is implemented carefully. Tor's own `127.0.0.1:auto` port avoids the port race.
The wallet-rpc digest probe and the per-call ownership check are kept on the new OSes. The
Tor Expert Bundle check is pinned to the Tor Browser key's primary fingerprint through `VALIDSIG`.
Upstream sources are pinned by commit. The deployment publishes no RPC port.

Two issues need fixing before release:
- **F1:** a second launch of the app kills the running instance's built-in Tor.
- **F2:** nothing watches the built-in Tor after it has bootstrapped. If Tor dies, its SOCKS port
  is free for any local process to take.

F3 (a route fallback while the built-in Tor is broken) and F4/F5 (macOS/Windows build and runtime
correctness) should be fixed in the same round.

---

## Findings

### F1 — HIGH — A second app launch kills the first instance's built-in Tor
`src-tauri/src/main.rs:147-150` → `apply_network_setting()` → `builtin_tor::start()` →
`stop_leftover()` (`src-tauri/src/builtin_tor.rs:142-199`); single-instance check at
`src-tauri/src/lib.rs:109`.

**What is wrong.** `main()` starts the built-in Tor before `tauri_plugin_single_instance` runs. When
the user opens Portwallet a second time while it is already running, this happens:
1. The second process reads `portwallet-tor.pid`, which holds the first instance's Tor.
2. It confirms the command line (`tor` + `--DataDirectory <ours>`) and SIGKILLs that Tor.
3. It starts its own Tor and overwrites the pid file.
4. The single-instance plugin then calls `process::exit(0)` in the second process. Its Tor is
   left orphaned until `__OwningControllerProcess` notices.

`stop_leftover` only checks that the process is "our Tor with our data folder". It never checks
whether the app instance that owns that Tor is still alive.

**Why it matters.**
- The first instance silently loses all network access: swaps in progress, Electrum, the VEY
  daemon proxy and libp2p.
- Nothing in the first instance notices (see F2), so the user is never told.
- The first instance's old SOCKS port becomes free. Any local process can bind it and receive all
  later SOCKS traffic (see F2 for impact).

A swap that cannot reach the network around its timelocks can lose money.

**Fix.**
- Take a single-instance lock before starting Tor. For example, hold an exclusive OS file lock
  (`fs2`/`fd-lock`) on `<app data>/portwallet.lock` for the whole process lifetime, taken as the
  first thing in `main()`. If it is held, exit at once (or let the plugin forward the activation)
  without touching Tor.
- Also make `stop_leftover` skip a Tor whose `--__OwningControllerProcess` argument (it is on the
  command line) names a process that is still alive and is a Portwallet executable.

### F2 — HIGH — No liveness or ownership check on the built-in Tor's SOCKS port after bootstrap
`src-tauri/src/builtin_tor.rs:316-333` (`check_alive` is only called from `wait_for_builtin_tor`,
`src-tauri/src/commands.rs:522-560`); `cairnport-net/src/lib.rs:170-240` (`connect` /
`socks5_connect`).

**What is wrong.** After `initialize_context` sees 100 %, nothing checks the Tor child again:
- The log thread records `exited`, but nothing reads that field.
- `cairnport-net` connects to whatever listens on `127.0.0.1:<port>`.

If Tor exits for any reason (crash, OOM, F1, or a user killing it), the ephemeral port is released.
Any local process, including one run by another user on a shared machine, can then bind it. That
process becomes the SOCKS proxy for every later connection. It receives:
- every destination (onion addresses of sellers and servers);
- the plaintext `tcp://…onion:50001` Electrum traffic (wallet addresses), which it can also answer
  with false data;
- the VEY daemon traffic from wallet-rpc `--proxy`.

The onion guarantees (authenticity and confidentiality of the endpoint) are lost without any sign.
This is a fail-open in Tor mode: traffic leaves through a route that is not Tor.

The wallet-rpc already has the right pattern (`port_owned_by` before every call). The SOCKS port
has nothing comparable.

**Fix.**
- Record the Tor child's pid and port in a global that `cairnport-net` can read, for example a
  `OnceLock<(u32, SocketAddr)>` set by the app before the runtime starts.
- Before each SOCKS connect in built-in mode, require `port_owned_by(tor_pid, port)`. This reuses
  the monero-sys check; move it into a small shared crate.
- In addition, have the log thread set a global `TOR_DEAD` flag when stdout closes. Make
  `cairnport-net::connect` refuse every connection once it is set, and show the Tor setup screen.

### F3 — MEDIUM — When the built-in Tor fails to start, traffic falls back to `127.0.0.1:9050`
`src-tauri/src/main.rs:124-129`; consumers: `check_electrum_node` / `check_monero_node`
(`src-tauri/src/commands.rs:336-349`, `swap/src/cli/api/request.rs:1844-1911`), polled from startup
by `updateAllNodeStatuses` (`src-gui/src/renderer/background.ts:96`).

**What is wrong.** On a start error, `CAIRNPORT_TOR_SOCKS` is set to the saved "own Tor" address
(by default `127.0.0.1:9050`). `initialize_context` then refuses to start, which is correct.
However, the node-status poller runs every interval regardless of the context. It connects to
every configured Electrum server and the VEY node through 9050.

That is a different route from the one the user chose. It might be a system Tor the user never
picked, or any local process that listens on 9050. The design says there must be no fallback to a
different route.

**Fix.** When the built-in Tor is wanted but failed, keep `CAIRNPORT_NETWORK=tor` and *remove*
`CAIRNPORT_TOR_SOCKS`, or set a sentinel that `cairnport-net::read_env` rejects. Every connector
then fails closed. In `initialize_context`, check `builtin.wanted && start_error` *before*
`check_mode()` so the user still sees the specific message.

### F4 — MEDIUM — macOS ownership check is flaky; IPv6 sockets are not considered
`monero-sys/src/lib.rs:656-679` (`portable::port_owned_by`).

**What is wrong.**
1. On macOS, `netstat2::get_sockets_info` collects `Result`s. Any socket fd that closes between
   `proc_pidinfo(PROC_PIDLISTFDS)` and `proc_pidfdinfo` (verified in
   `netstat2-0.11.2/src/integrations/osx/netstat.rs:464-471`) makes the whole call return `Err`.
   `port_owned_by` then returns `false`, so a wallet RPC fails with "port is no longer held". On a
   desktop with a browser open this race is frequent, so wallet calls will fail intermittently on
   macOS.
2. The scan walks every fd of every process on every RPC call. That costs measurable CPU during
   wallet sync.
3. Only `AddressFamilyFlags::IPV4` is queried. A dual-stack `[::]:port` listener (IPv6 table)
   is invisible, on Windows in particular. The specific `127.0.0.1` bind still wins while
   wallet-rpc is alive, so this only matters in the window where wallet-rpc has died. That makes it
   low on its own.

**Fix.**
- Use `iterate_sockets_info` and skip `Err` items, or retry the whole scan 3 times before failing.
  Skipping is safe because an exact duplicate `127.0.0.1:port` bind is refused without
  `SO_REUSEPORT`.
- Query `IPV4 | IPV6` and treat `::` and `::1` listeners on the port that belong to another pid
  as failures.
- On macOS, consider confirming our listener through the child's own fds only (`proc_pidfdinfo` on
  `pid`) instead of a scan of every process.

### F5 — MEDIUM — The pinned wallet-rpc hash may not match the bundled file (AppImage, future signing)
`.github/workflows/portwallet-installers.yml:213-219` (hash of the downloaded artifact),
`src-tauri/tauri.release.conf.json` (`externalBin`).

**What is wrong.** The pin is computed from the artifact *before* bundling, while the app hashes the
file *as installed*.
- **AppImage:** linuxdeploy processes ELF files under `AppDir/usr/bin`. It may set RPATH or strip
  them, which changes the sidecar's bytes.
- **Future signing:** once signing is configured, Tauri re-signs `externalBin` sidecars on macOS
  (and Windows when a sign command is set). That changes the bytes too.

On mainnet a mismatch means the wallet refuses to start. The check fails closed, but it breaks
releases. Nothing in the workflow verifies that the installed sidecar matches the pin.

**Fix.**
- Add a post-bundle CI step for each format: extract the `.deb` (`dpkg-deb -x`), the AppImage
  (`--appimage-extract`), the `.app` inside the dmg, and the NSIS payload (`7z x`). Hash the
  installed `veylorah-wallet-rpc[.exe]` and fail if it differs from `PORTWALLET_VEY_WALLET_RPC_SHA256`.
- When signing is added, sign the sidecar first, then compute the pin from the signed file, and
  exclude it from Tauri's re-signing.

### F6 — MEDIUM — Third-party action pinned to a mutable branch; other actions not SHA-pinned
`.github/workflows/portwallet-installers.yml:192` (`dtolnay/rust-toolchain@master`), lines 98, 111,
124, 134, 141, 176, 189, 198, 202, 258 (`actions/*@v4`), container images `ubuntu:22.04` /
`ubuntu:24.04` (line 57-70).

**What is wrong.** This workflow produces wallet installers. Code from `dtolnay/rust-toolchain@master`
runs with access to the build tree and to the artifacts that get shipped. Anyone who can push to
that branch, or who takes over that account, can backdoor the wallet. The `@v4` tags are
first-party but still mutable.

**Fix.**
- Pin every `uses:` to a full commit SHA (with the version in a comment). Let Dependabot or
  Renovate bump them.
- Replace `dtolnay/rust-toolchain@master` with the pinned `rustup-init` + sha256 method already
  used in the `wallet-rpc` job.
- Pin the container images by digest.

### F7 — LOW — `cargo` is not run with `--locked` during `tauri build`
`.github/workflows/portwallet-installers.yml:236-237`.

**What is wrong.** `yarn install --immutable` locks the JS side. `yarn tauri build` runs
`cargo build` without `--locked`. If `Cargo.lock` is stale for any patched manifest, cargo
re-resolves silently and ships unreviewed crate versions.

**Fix.** `yarn tauri build … -- --locked`. Tauri passes arguments after `--` to cargo.

### F8 — LOW — fetch-tor.sh: an opaque (non-detached) signature is accepted
`swap/portwallet/fetch-tor.sh:38-41`.

**What is wrong.** `gpg --verify SIG DATA` does not require a detached signature. If `SIG` is an
opaque or inline signed message, gpg verifies the *embedded* data, prints only a warning, and still
emits `VALIDSIG` for the key. The data file is never checked.

Attack: a mirror (`TOR_DIST`, which the script says is allowed because "the signature still
decides") or anyone who controls the download serves two files:
- its own `sha256sums-signed-build.txt` listing a malicious tarball;
- any inline-signed message that the Tor Browser key ever made.

Today this needs such a message to exist, so it is low. It is still a real way around the check.

**Fix.**
- Fail if the status output contains `PLAINTEXT` (opaque signature) or if the `.asc` has anything
  other than one signature packet (`gpg --list-packets`).
- Alternatively use `gpgv --status-fd`, which has the same issue, together with the `PLAINTEXT`
  check.
- Also validate `VERSION` against `^[0-9]+(\.[0-9]+){1,3}$` before building URLs.
- Fall back to `https://archive.torproject.org/tor-package-archive/torbrowser` when
  dist.torproject.org has removed an older release. dist only keeps current releases, so pinned
  builds will start failing.

### F9 — LOW — Windows: wallet-rpc is killed without storing on normal exit
`monero-sys/src/lib.rs:598-645` (job object, `KILL_ON_JOB_CLOSE`), `src-tauri/src/lib.rs:131-151`
(`cleanup()` does not close wallets).

**What is wrong.** On Linux, `PR_SET_PDEATHSIG(SIGTERM)` makes wallet-rpc store the wallet on exit.
On Windows the job closes when the app exits and terminates wallet-rpc at once. The `stop_wallet`
thread started from `Drop` does not finish, because process exit kills it, and `Drop` may not run
at all at `RunEvent::Exit`.

The backend stores after state-changing calls, so this mostly loses refresh progress rather than
funds. It is still a behaviour difference from Linux.

**Fix.** In `RunEvent::ExitRequested`:
1. Call `api.prevent_exit()`.
2. Run `WalletHandle::close()` on each open wallet (`stop_wallet` on Windows), bounded to a few
   seconds.
3. Call `app.exit(0)`.

### F10 — LOW — windows-sys feature `Win32_System_Threading` missing
`monero-sys/Cargo.toml:42`.

**What is wrong.** In windows-sys 0.61.2, `JOBOBJECT_EXTENDED_LIMIT_INFORMATION` is
`#[cfg(feature = "Win32_System_Threading")]` (verified in the registry source). The crate only
compiles today because socket2 0.6.3 enables that feature through feature unification. Building
`monero-sys` alone for Windows (for example `cargo test -p monero-sys --target x86_64-pc-windows-gnu`)
will fail, and a dependency bump could break the app build.

**Fix.** Add `"Win32_System_Threading"` to the feature list.

### F11 — LOW — Environment written after another thread exists (comment out of date)
`src-tauri/src/main.rs:17` and `:131-145`; `use_bundled_wallet_rpc()` at `:149`.

**What I verified.** The log-reader thread (`builtin_tor.rs:250-273`) only reads the pipe, locks a
`Mutex`, and parses strings. It does not call libc `getenv`, and a panic in it would read
`RUST_BACKTRACE` through std's env lock. The race is therefore not reachable today.

**What is wrong.** Two things still need tidying:
- `use_bundled_wallet_rpc()` runs *after* the thread exists, yet its SAFETY comment
  ("Runs before any other thread exists") is no longer true.
- Threads from earlier failed start attempts can also still be alive.

**Fix.** Do the safe ordering instead of relying on the claim: call `use_bundled_wallet_rpc()`
before `apply_network_setting()`, and set the Tor variables last. Update both SAFETY comments.

### F12 — LOW — Built-in Tor start: small logic errors
`src-tauri/src/builtin_tor.rs:268-272, 289-299`.

**What is wrong.**
- The log thread of an earlier, killed attempt can set `exited = "Tor stopped"` *after* the
  successful attempt cleared it. The Settings page then shows a running Tor as stopped.
- `l.contains("lock")` also matches "Clock skew …" lines, causing pointless retries.
- `main()` can block for up to 10 × 30 s before any window appears.

**Fix.**
- Tag status updates with an attempt id and ignore updates from old attempts.
- Match the exact Tor messages (`"It looks like another Tor process is running"`,
  `"Couldn't lock"`).
- Cap the total wait at about 30 s.

### F13 — LOW — `DYLD_LIBRARY_PATH` is not needed on macOS
`src-tauri/src/builtin_tor.rs:222-223`.

**What is wrong.** The macOS Expert Bundle's `tor` loads `libevent` through `@executable_path`.
`DYLD_LIBRARY_PATH` only widens the lookup by leaf name, for every library including system ones,
to the bundle folder. Today this is the same trust level as the app. However, once the app is
signed with hardened runtime, the variable is stripped anyway.

**Fix.** Drop it on macOS. On Linux, `LD_LIBRARY_PATH=<tor dir>` is required and fine. The folder
is root-owned for the deb and read-only for the AppImage.

### F14 — LOW — Electrum compose: RPC allow-list and network addressing
`deploy/electrum/compose.yml:18-19, 76-80`; `deploy/electrum/torrc:7`.

**What is wrong.**
- `-rpcallowip=172.16.0.0/12` assumes Docker gives the network a 172.16/12 subnet. On hosts with
  many networks Docker uses 192.168.x pools. electrs is then refused, so the setup breaks. On the
  other side, every container on any 172.16/12 bridge is inside the allow-list; the cookie is the
  only protection.
- `HiddenServicePort 50001 electrs:50001` is resolved once when Tor starts. If electrs is recreated
  with a new IP, the onion points at a stale address until Tor restarts.

**Fix.**
- Give `electrum` a fixed `ipam` subnet (for example `10.77.0.0/24`) and static `ipv4_address`
  values for `bitcoind` and `electrs`.
- Set `-rpcallowip` to electrs's /32 address.
- Use the static IP in `HiddenServicePort`.
- Optionally use `depends_on: {electrs: {condition: service_started, restart: true}}` for tor.
- Require Docker ≥ 28 in the README. Older Docker lets hosts on the same L2 segment reach the
  unpublished ports of a container directly.

### F15 — LOW — Electrum deployment: unpinned image, onion key handling, connection limits
`deploy/electrum/compose.yml:67`, `README.md:41-44`, `nginx-tls.conf`.

**What is wrong.**
- `nginx:1.27-alpine` is not pinned by digest, unlike bitcoind.
- The README tells the operator to `docker compose cp` the onion secret key into `./onion-backup`
  *inside the git checkout*. It can easily be committed by accident or left readable by everyone.
- The public TLS port has no `limit_conn`.

**Fix.**
- Pin nginx by digest.
- Copy the key to a path outside the repository (`umask 077; docker compose cp tor:/var/lib/tor/electrum ~/onion-backup`),
  or add `onion-backup/` to `.gitignore`.
- Add `limit_conn_zone $binary_remote_addr zone=c:10m; limit_conn c 20;` to the nginx stream
  block.

### F16 — INFO — Electrum list for build defaults and existing users
`src-gui/src/store/defaults.ts:48-60`, `src-gui/src/store/features/settingsSlice.ts:292-345`.

- The regex accepts clearnet `tcp://` entries. In Tor mode those cross an exit relay in plaintext,
  where the exit can read and alter Electrum answers. Restrict `tcp://` to `.onion` hosts.
- Fresh installs with *Tor off* get only onion servers and cannot reach any Bitcoin server. Include
  the optional `ssl://` endpoints in the variable, or document this.
- `applyDefaultNodes` only *adds* the Cairnport servers for existing installs. Public servers stay
  in the list, so the README claim ("Cairnport's server is then the only one that sees those
  requests") is true for fresh installs only.
- Multiple entries are `unshift`ed one at a time, which reverses their order.

### F17 — INFO — Other observations (no action required)
- The server's bitcoind relays users' broadcast transactions over clearnet P2P. First-seen
  analysis can tie swap transactions to Cairnport's server IP. Consider `-onlynet=onion` with a
  Tor proxy for bitcoind, or a private broadcast path.
- In the Veylorah build, `patch --forward --batch` allows fuzz. Use `git apply` or `--fuzz=0`. The
  depends cache key does not include a hash of `patches/veylorah-fcmp`.
- `bitcoin/bitcoin` image: the digest pin is good. Record who publishes the image in the README.
- The workflow uses no secrets. Fork pull requests get a read-only token. `TOR_VERSION` and
  `vars.*` reach `run:` steps only through `env:`, so I found no script injection.

---

## Verified as correct
- **Tor command line.** `127.0.0.1:auto` + `IsolateSOCKSAuth`, `ControlPort 0`, `ClientOnly 1`,
  `SafeLogging 1`, `__OwningControllerProcess`. These command-line values override the
  user-editable `torrc` (Tor replaces list options given on the command line). The SOCKS address
  parser accepts loopback only.
- **Start-up gate.** `initialize_context` refuses to start when `start_error` is set and waits for
  100 % bootstrap before anything else connects. The default with no settings is Tor + built-in.
- **fetch-tor.sh.**
  - The fingerprint pin (`EF6E286D…93298290`) is the Tor Browser Developers key.
  - `VALIDSIG` is checked against the *primary* fingerprint (last field).
  - The file name carries the version, which prevents a downgrade to another release's checksum
    list.
  - The tarball's sha256 is compared before extraction, and pluggable transports are excluded.
  - Only F8 is open.
- **Deployment keys.** Tor deb repository key fingerprint `A3C4F0F9…886DDD89` is correct. The LLVM
  key and `rustup-init` sha are pinned. `prepare-tree.sh` checks `HEAD` against each pinned commit.
- **Wallet-rpc on Windows (0021).**
  - `stop_wallet_blocking` sends only a harmless `get_version` before it has a digest challenge,
    refuses a server that does not require auth, and runs only after `port_owned_by`.
  - The job handle is not inheritable, so the child cannot keep the job alive.
  - `CREATE_NO_WINDOW` is set.
- **Orphan reaper.** It matches wallet-rpc + `--wallet-dir` + `--log-file` and the owner/parent
  pid, which protects against pid reuse. A small check-to-kill gap remains, which is acceptable.
- **Mainnet pin.** Mainnet without a pinned hash fails closed (`check_wallet_rpc_binary`). The pin
  path check now uses `Path::is_absolute`.
- **Electrum deployment exposure.** No RPC or electrs port is published. The bitcoind cookie is
  group-readable only by electrs. `SocksPort 0` on the server Tor. Onion DoS defences are on.
  electrs logs at INFO.

---

## Fixes (patch 0023 and the build/deploy files), 9 Dec 2026

| Finding | Fix | Checked by |
|---|---|---|
| F1 | Instance lock file in the Tor data folder taken before Tor starts; a second launch gets `OtherInstance`, never stops a Tor whose owning app is alive. | Second launch while the app ran: first Tor kept running. |
| F2 | Tor output closing while Tor is in use: wallets store and stop (`monero_sys::stop_all_blocking`), app exits at once. | Killed the built-in Tor during a session: app closed within a second; wallet-rpc log "Saving wallet... Successfully saved". |
| F3 | Built-in Tor failed: no `CAIRNPORT_TOR_SOCKS` at all; start-up shows the reason first. | Fake failing Tor: setup screen with reason; `get_network_mode` reports the missing SOCKS error. |
| F4 | Socket list read retried 3 times. IPv6 not added: wallet-rpc binds and the app connects on 127.0.0.1 only. | Unit tests. |
| F5 | Workflow unpacks each installer (deb, AppImage, app, NSIS via 7z) and compares the bundled wallet-rpc with the pin; Tor present. | Runs in the workflow. |
| F6 | All actions pinned to commit SHAs, build containers to digests. | |
| F7 | `tauri build ... -- --locked`. | |
| F8 | Detached signature required (packet check); version string validated; archive.torproject.org fallback. | `swap/portwallet/test-fetch-tor.sh` (6 cases). |
| F9 | `stop_all_blocking` at app exit (all systems). | As F2. |
| F10 | Feature added. | Windows target check. |
| F11 | `use_bundled_wallet_rpc` runs before the Tor log thread starts. | |
| F12 | Per-attempt status, exact "another Tor process" match, 60 s cap. | |
| F13 | `DYLD_LIBRARY_PATH` removed. | |
| F14 | Fixed compose subnet 172.31.250.0/24 for the RPC allow-list; electrs at a fixed IP (Tor's `HiddenServicePort` needs an IP: the first version used a host name and Tor refused it, found while testing). | `tor --verify-config`, regtest run. |
| F15 | nginx and base images pinned by digest; per-client connection limit; backup outside the checkout. | `docker compose config`. |
| F16 | `tcp://` accepted only for `.onion`; README says to add an `ssl://` entry for Tor-off users; wording on existing installs fixed. | |
