# Review S3: re-review of the fixes for S1/S2 (commit 78268d8)

Scope: `git -C /home/claude/swap/cps show 78268d8`, read against the full port (`git diff 93839a2 HEAD`), upstream `/home/claude/swap/eigen-src`, and the Veylorah sources (`wallet_rpc_server.cpp`, `rpc_args.cpp`, `wallet2.cpp`, `tx_builder.cpp`, `contrib/epee/src/http_auth.cpp`). The reqwest 0.12.28 and hyper-util 0.1.20 sources were checked for proxy behaviour. The running e2e test was inspected read-only (`ps`, `/proc/<pid>/cmdline`, `ls`, logs). Nothing was signalled, built or called.

## Verdict

**Much better, but still not ready for real funds.** The fixes close the worst problems from S1 and S2:
- The sweep now spends exactly the agreed lock output (S1 F1).
- Every wallet-rpc requires digest login, and the credentials are passed in a 0600 file. This closes the local-process and browser drain paths (S2 F1).
- The port is checked to belong to the child before any secret is sent (S2 F2).
- Children die with the program. This is confirmed live: the killed Bob CLI (pid 12294) took its wallet-rpc (12310) with it (S2 F3).
- Data directories are private (S2 F4).
- The scripted buyer now enforces a price limit and a refund-deposit limit (S1 F3).

Three issues remain before mainnet:
1. **S2 F5 is not actually fixed.** Dropping `--trusted-daemon` changes nothing. Veylorah's wallet2 *assumes* that any local daemon is trusted unless `--untrusted-daemon` is passed. `set_daemon` also still sends `trusted=true` for 127.0.0.1. The default daemon is the local RPC pool, which proxies to public nodes.
2. **New N1.** The wallet-rpc HTTP client honours `HTTP_PROXY`/`http_proxy`/`ALL_PROXY`. The joint spend key and the wallet passwords are then sent to the proxy, and the new port-ownership check does not cover this.
3. **S1 F9** (stored FCMP++ transactions die after a deep reorg) is untouched.

The other new findings are Low or Info.

## Prior findings

### S1 (protocol)

| # | Finding | Status | Reason (file:line) |
|---|---|---|---|
| F1 | Sweep breaks on extra outputs at the shared address | **Fixed** | `sweep_single` on the key image of the lock-tx output whose amount equals the agreed amount. The result is checked to spend exactly that one key image (`monero-wallet/src/wallets.rs:604-633`). Veylorah's `on_sweep_single` returns `tx_hash`/`tx_blob` (`single_transfer_response`, `wallet_rpc_server_commands_defs.h:581-593`) and refuses more than one tx or input (`wallet_rpc_server.cpp:1994-2008`). Two outputs of exactly the agreed amount: the first is swept, which is still the full agreed amount, so this is fine. A locked or immature output: the Carrot `create_transactions_single` path has no unlock check (`wallet2.cpp:12089-12102`), but building fails without an FCMP path and the caller retries. Both callers only sweep after the confirmations or timelocks anyway. The `parse_key_images` check is enough: the blob comes from our own authenticated child, and the destination is our own request. The new `extra_deposit` attack test covers this. |
| F2 | Wallet RPCs without login, orphans | **Fixed** (residuals N1, N2, N7) | Digest login via `--rpc-login-file` (`monero-sys/src/lib.rs:493-506`), PR_SET_PDEATHSIG (`:515-532`), scratch cleanup (`wallets.rs:280-300`). |
| F3 | `buy-vey` accepts any price or deposit | **Fixed** | `--max-price` is required and `--max-refund-deposit` defaults to 0 (`swap/src/cli/command.rs:309-315`). Both are enforced in `request_maker_selection` (`tauri_bindings.rs:825-841`). The deposit is binding: Bob's swap setup rejects a deposit that differs from the accepted quote's ratio (`swap-p2p/src/protocols/swap_setup/bob.rs:967-990`). The ratio is not range-checked (Info). |
| F4 | `scan_tx` before sync | **Fixed** for the sweep and verify paths; **partly** elsewhere | The sweep now runs `refresh` only (`wallets.rs:596`). `received_amounts` runs refresh, then `scan_tx` (`:697-698`). `swap_wallet_spendable` (manual recovery) still calls `scan_transaction` before `refresh_blocking` (`wallets.rs:409-410`). Note the interaction with the S2 F5 fix (below). |
| F5 | Lock search matches per-tx totals, first hit, includes the pool | **Partly fixed** | It now matches a single entry of `amounts` (`wallets.rs:801-809`). It still scans `pool`, returns the first hit, and the post-redeem path (`swap/src/protocol/bob/swap.rs:71`) does not verify the result. Confirmed `in` entries come first, so the practical risk is low. |
| F6 | Split receive pool rejected only at redeem | **Fixed** | Refused in `buy_xmr` before BTC is locked (`swap/src/cli/api/request.rs:1081-1085`). |
| F7 | Joint spend keys on disk with an empty password, left on cancel | **Partly fixed** | Scratch spend wallets get a random password (`wallets.rs:364`), plus a `Drop` guard (`:264-276`) and startup cleanup. The persistent `swap_{id}_spendable` wallet (joint spend key) is still created with password `None` (`wallets.rs:399`). |
| F8 | Multi-destination `transfer` fails after relay | **Fixed** | The check now runs before any RPC (`lib.rs:1021-1026`). |
| F9 | Stored FCMP++ txs invalid after a deep reorg | **Not fixed** | No rebuild path was added. |
| F10 | Info items | **Fixed** where actionable | Hermes is forced off (`swap-machine/src/bob/mod.rs:1260-1263`). `CAIRNPORT_SWAP_REGTEST` is debug-only (`swap-env/src/env.rs:94-96`). The misleading `check_tx_key` doc was removed. |

### S2 (implementation)

| # | Finding | Status | Reason (file:line) |
|---|---|---|---|
| F1 | `--disable-rpc-login` | **Fixed** (residual N1) | Random 256-bit password in a 0600 file inside a 0700 dir (`lib.rs:308-340, 493-506`). Veylorah checks owner and mode (`rpc_args.cpp:96-99`). The file is deleted after start-up (`lib.rs:564`). Digest auth is correct against epee: the first challenge is MD5 with `qop=auth`, the nonce and counter are reset on each 401 so `nc=1` matches, and the URI is `/json_rpc` (`http_auth.cpp:707-776`). A browser cannot authenticate. |
| F2 | Port race / impostor gets the keys | **Fixed at launch** (residual N2) | `port_owned_by(child_pid, port)` runs after `get_version` and before `open_wallet`/`generate_from_keys` (`lib.rs:565-570`). The logic is sound: IPv4 LISTEN entry `0100007F:PPPP` → inode → `/proc/<child>/fd`. The child is never reaped while the handle lives, so its pid cannot be reused. An impostor that binds first makes the child fail to bind, so the check fails. There is no re-check after launch (N2), and proxies bypass it (N1). |
| F3 | Children outlive crashes, scratch left behind | **Fixed** (residuals N6, N7, N8) | The spawner thread lives forever (`lib.rs:368-395`). The `pre_exec` closure calls only `prctl`/`getppid`/`_exit` (async-signal-safe) and closes the parent-died-before-prctl race. Verified live (Bob pid 12294 killed → its wallet-rpc 12310 gone). |
| F4 | Seed/DB world-readable | **Fixed** | `umask(077)` plus a chmod walk (`lib.rs:1556-1590`), called in the ASB before the seed is created (`swap-asb/src/main.rs:156`) and in the CLI/GUI `build()` (`swap/src/cli/api.rs:584-585`). Live e2e files are 0600 and dirs 0700. See N11 for edge cases. |
| F5 | Pool daemon treated as trusted | **Not fixed** | Without `--trusted-daemon` or `--untrusted-daemon`, wallet2 does `if is_local_address(daemon) → "Daemon is local, assuming trusted"` (`vey-src/src/wallet/wallet2.cpp:786-800`). The pool listens on 127.0.0.1, so it is still trusted. `set_daemon` still sends `"trusted": daemon.hostname == "127.0.0.1"` (`lib.rs:798`). **Fix:** pass `--untrusted-daemon` unless the config says the daemon is trusted, and take `set_daemon`'s trust from config. **Caveat:** with an untrusted daemon, `scan_tx` after `refresh` throws `wont_reprocess_txs_via_untrusted_daemon` whenever the wallet already holds another tx at or above the lock height (`wallet2.cpp:2480-2487`). This is exactly the extra-deposit case. `received_amounts` (`wallets.rs:697-698`) must then skip `scan_tx` for mined transactions: `refresh` already found them, and it also scans the pool. |
| F6 | Unpinned wallet-rpc binary | **Partly fixed** | An optional SHA-256 pin from env, required on mainnet (`lib.rs:343-365`). Still env-based rather than config-based. No capability probe for the patched build: an unpatched build fails anyway on `--rpc-login-file`, which helps. See N4 (bypass) and N5 (TOCTOU/cost). |
| F7 | Reaper kills a live owner's wallet-rpc | **Fixed** | The pid file records the owner. The reaper skips the process if the owner is alive and is its parent; otherwise it sends SIGTERM via `libc::kill`, then SIGKILL after 10 s, with no `PATH` lookups (`lib.rs:1480-1544`). The argv checks (binary, `--wallet-dir`, log name) still prevent killing an unrelated process. A tiny pid-reuse window between the check and `kill` remains (acceptable). PID-namespace sharing (e.g. a sandboxed GUI and a host CLI on the same data dir) can confuse it (Info). |
| F8 | `CAIRNPORT_SWAP_REGTEST` not network-gated | **Fixed for release** | Debug builds only (`swap-env/src/env.rs:95`). In debug builds it still skips Tor on any network, without a banner (Info). |
| F9 | Attack code could ship | **Fixed** | `compile_error!` without `debug_assertions` (`swap/src/attack_tests.rs:7-8`). `mode()` panics unless regtest mode, which is itself debug-only (`:12-18`). The release profile does not turn on debug-assertions (`Cargo.toml:128-130`). |
| F10 | Resource/stall issues | **Partly fixed** | Calls are now serialised per handle (`lib.rs:650`) and `Drop` no longer blocks (`stop_child`, `:281-296`). Unchanged: the 600 s timeout, reserve proofs blocking the wallet, a new process per sweep retry, and unbounded daemon bodies. A SHA-256 of the whole binary is now added on every launch (N5). |
| F11 | `buy-vey` with no price limit, Tor forced off | **Partly fixed** | The price limit was added. Tor is now opt-in (`--enable-tor`, default off), not on by default as recommended (`command.rs:104`). |
| F12 | Info | **Partly fixed** | `verify_wallet_password` no longer creates a wallet (`lib.rs:1362`), but see N4. The pid and restore-height files are now 0600 via the umask. Passwords are still never zeroized. |

## New findings

### N1. Medium: the wallet-rpc client uses environment proxies, so secrets go to the proxy and the port check is bypassed
`monero-sys/src/lib.rs:546-550` (`reqwest::Client::builder().timeout(..).build()`). `rpc()` is at `:649-707`.

**Problem.** reqwest 0.12 adds `ProxyMatcher::system()` by default (`reqwest-0.12.28/src/async_impl/client.rs:419-421`). That matcher reads `HTTP_PROXY`, `http_proxy` and `ALL_PROXY` and has no implicit loopback exception; only `NO_PROXY` exempts hosts (`hyper-util-0.1.20/src/client/proxy/matcher.rs:228-232`). The e2e works only because this environment sets `NO_PROXY=localhost,127.0.0.1,...`.

**Attack/failure.** A user or service runs with `http_proxy=http://proxy:3128` (corporate, CI, some privacy setups) and no loopback entry in `NO_PROXY`. Every wallet-rpc request then goes to the proxy in plaintext, including:
- `generate_from_keys` with the **joint spend key** (redeem/refund sweep);
- `open_wallet`/`create_wallet` passwords;
- the digest exchange.

`rpc()` always sends the body once *unauthenticated*, so the proxy gets the full body even if it cannot reach the port. `port_owned_by` is checked against the child, but the bytes never went to the child. The same applies to `daemon_call`.

**Fix.** Build the wallet-rpc client with `.no_proxy()` and `.redirect(reqwest::redirect::Policy::none())`. Keep proxying for the daemon client only if it is ever remote.

### N2. Low: the client never authenticates the server, and ownership is checked only once
`monero-sys/src/lib.rs:565-570` (single check), `:667-697` (`rpc()`).

**Problem.** epee's digest has no `rspauth`/`Authentication-Info`, so the client cannot verify the server. `rpc()` accepts any 2xx reply to its *unauthenticated* first request; the real wallet-rpc always answers that with 401. After launch, nothing re-checks that the port is still held by the child.

**Attack/failure.** If a wallet-rpc child dies mid-session (crash or OOM), another local user can bind the freed port and then:
- answer all later calls without authenticating, for example a fake `get_transfers` for Bob's lock check while the scratch view wallet is alive;
- receive `change_wallet_password` bodies (`set_password`, `lib.rs:1180-1189`).

The window is narrow, because the child must die while the handle is still used.

**Fix.**
1. Treat any non-401 reply to an unauthenticated request as fatal.
2. After each response, and before using it, check that `child.try_wait()` is `None` and that `port_owned_by(child_pid, port)` holds. The child is unreaped, so the pid cannot be reused; if it holds the listener after the reply, it held it throughout.
3. Optionally, keep the nonce and increment `nc` (epee accepts `nc == counter`, `http_auth.cpp:374-375`), so a body carrying secrets is never sent without credentials.

### N3. Medium: daemon trust is unchanged
This is S2 F5; see the table. It is listed here because the commit message ("never --trusted-daemon") reads as if it were fixed, but wallet2 auto-trusts any local daemon (`wallet2.cpp:786-800`) and `set_daemon` still marks 127.0.0.1 as trusted (`lib.rs:798`). Fixing it without also changing `received_amounts` will break lock verification when the shared address holds a second tx (`wallet2.cpp:2480-2487`).

### N4. Low: `verify_wallet_password` bypasses the mainnet binary pin
`monero-sys/src/lib.rs:1358-1385`.

**Problem.** It tries Mainnet first and then Testnet. On mainnet without `CAIRNPORT_VEY_WALLET_RPC_SHA256`, the Mainnet attempt fails at `check_wallet_rpc_binary`, and the Testnet attempt then starts the unpinned binary (`CAIRNPORT_VEY_WALLET_RPC` or `PATH`).

**Failure.** The GUI's password check (`swap/src/cli/api/wallet_setup.rs:161`) sends the user's main-wallet password in `open_wallet` to an unverified binary, before the main launch fails closed.

**Fix.** Pass the real network in. Do not fall back to another network. If no pin is set, refuse whenever the wallet might be mainnet.

### N5. Low: the binary pin has a check-then-exec gap and costs a full read on every launch
`monero-sys/src/lib.rs:343-365`, called from `launch` (`:492`).

**Problem.**
- The file is hashed, then executed by path later, so it can be swapped in between.
- `bin.contains('/')` accepts relative paths, despite the "absolute" message.
- The whole binary is read synchronously inside an async fn on every launch, including each scratch wallet and each sweep retry.

**Fix.**
- Hash once at startup.
- Require an absolute path whose file and parent dirs are not writable by group or other.
- Ideally, exec the verified file descriptor (`/proc/self/fd/N`).

### N6. Low: PR_SET_PDEATHSIG=SIGKILL drops unsaved wallet state on every exit
`monero-sys/src/lib.rs:522`.

**Problem.** Wallet-rpcs now get SIGKILL whenever the program exits, including normal exit and Ctrl-C. Nothing stores the main wallet first, because the stores in `Drop` are not reached at process exit.

**Failure.** The main wallet cache rolls back to its last store, causing a rescan on the next start. If the kill lands mid-store, the cache may be corrupted; the keys file is not affected.

**Fix.** Use `SIGTERM` as the death signal (wallet-rpc stores and exits on SIGTERM), and/or call `store` after transfers and on shutdown.

### N7. Low: cleanup depends only on pid files; a wallet-rpc without one is never stopped, but its folder is deleted
`monero-wallet/src/wallets.rs:280-300`, `monero-sys/src/lib.rs:540-543` (the pid-file write error is ignored).

**Evidence.**
- At 22:54:35, `clean_scratch_root` deleted `/root/.local/share/eigenwallet-testnet/cairnport-scratch/3bf9ff12-…` (Bob log `bob/data/testnet/logs/swap-all.2026-12-07.log:913`), with no "Stopping wallet-rpc" line.
- Its process, **pid 28255** (old build: `--disable-rpc-login --trusted-daemon`, view wallet, PPID 1, port 33565), is still running.

Pre-fix orphans are stopped only if their pid file survived and their wallet dir is ever scanned again. A new child whose pid file write fails is untracked too, although PDEATHSIG covers it.

**Fix.**
- Fail `launch` if the pid file cannot be written.
- In cleanup, also scan `/proc/*/cmdline` for `*wallet-rpc` processes with `--wallet-dir` under `cairnport-scratch/`, and apply the same owner checks.
- Operators: kill 28255 by hand. It is outside the e2e run; I did not touch it.

### N8. Info: login files are left behind on crashes during start-up
`monero-sys/src/lib.rs:493-496, 535-536, 564`.

**Problem.** If spawning fails (an early `?` return), or the program dies within the up-to-20 s start-up window, the login file stays.

**Evidence.** `e2e/alice/data/monero/wallets/.cairnport-rpc/asb-wallet.571816fb….login` (22:56:18) is not the file the running wallet-rpc 11969 uses (`…1384b2f8….login`).

**Impact.** Harmless: the file is 0600, and its process died through PDEATHSIG. **Fix:** use a guard that deletes the file on every path, and clear `.cairnport-rpc/` at startup.

### N9. Low: `clean_scratch_root` can delete a scratch folder that another live instance is using
`monero-wallet/src/wallets.rs:280-300`.

**Problem.** A scratch dir with no pid file is deleted. `launch` creates the dir (`lib.rs:490`), then reaps, hashes the binary, spawns, and only then writes the pid file (`:540`). A second instance on the same wallet dir (GUI and CLI, or two CLIs) that starts in that window deletes the folder. The same happens when the pid file names a pid that is not visible in this PID namespace (sandboxed GUI): `reap_orphan_by_pid_file` deletes the pid file (`lib.rs:1491-1493`).

**Failure.** That instance's verify or sweep fails and is retried, so this is liveness only. Within one process it cannot happen: `Wallets::new` runs before any scratch wallet exists, and live scratch dirs have a pid file whose owner is alive.

**Fix.** Hold an `flock` on a lock file created together with each scratch dir for its lifetime, and skip dirs whose lock is held.

### N10. Info: ScratchWallet `Drop` timing is correct
`wallets.rs:264-276`.

**Checked.**
- The folder is removed 16 s after the drop, which is after `stop_child`'s 15 s SIGTERM→SIGKILL window. So the process is gone before its files are deleted, and deletion cannot happen while the wallet is still in use: the struct is only dropped after `finish()` or on cancellation.
- `finish()` removes the dir itself, and the following `Drop` then sees no dir.
- Scratch dirs are fresh UUIDs, so a delayed delete cannot hit a newer wallet.

**Gaps.** If the program exits within 16 s, the dir remains; startup cleanup removes it. A future cancelled *inside* `launch` (before `ScratchWallet` exists) leaves the dir to startup cleanup. Acceptable.

### N11. Info: `harden_data_dir` edge cases
`monero-sys/src/lib.rs:1556-1590`.

**Problem.**
- `set_permissions` follows symlinks, so a file swapped for a link between `symlink_metadata` and `chmod` redirects the chmod. This only tightens permissions, and the attacker would need write access to the data dir.
- The ASB `data.dir` is user-configured; set to `$HOME`, it would recursively strip group/other bits to depth 8.
- `umask(077)` is process-wide, so files the GUI exports become 0600 too.

**Fix.** Use `fchmodat(..., AT_SYMLINK_NOFOLLOW)` or `open(O_NOFOLLOW)` plus `fchmod`. Refuse to walk `$HOME` or `/`; only tighten known paths, or warn.

### N12. Info: other platforms, and the attack-test extra
- `port_owned_by` returns `false` on non-Linux (`lib.rs:422-426`), so every wallet launch fails on macOS and Windows. This fails closed, but the GUI is unusable there until it is implemented. PDEATHSIG and the reaper are also Linux-only.
- The `/proc/net/tcp` address match assumes a little-endian host (Info).
- The ASB lock fails permanently if the operator config enables a developer tip or Hermes funding: these produce two destinations, and `build_transfer` refuses them (`swap/src/protocol/alice/swap.rs:1436-1446`, `lib.rs:1021-1026`). Alice aborts or refunds early, so this is liveness only. Reject these settings in `validate_config` for VEY.

## Priority
Before mainnet: N1 (one-line fix), S2 F5/N3 together with the `received_amounts` change, S1 F9. Next: N2, N4, N5, N6, S1 F5 (drop pool matches and verify the result on the post-redeem path), S1 F7 (`swap_{id}_spendable` password). The rest is hardening.
