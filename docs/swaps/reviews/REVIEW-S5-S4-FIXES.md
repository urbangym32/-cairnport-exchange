# Review S5: re-review of the S4 fixes (Cairnport XMR variant)

Trees reviewed: `/home/claude/swap/cps` (branch `cairnport-vey`, commit 26569f5, "fixes from review S4 (shared engine)") and `/home/claude/swap/cps-xmr` (branch `cairnport-xmr`, commit ddb1f1c, "XMR variant", rebased on 26569f5). Line numbers refer to `cps-xmr` at ddb1f1c unless noted. Monero reference source: `/home/claude/swap/xmr/monero-src` (v0.18.4.x). monero-oxide reference: the c8be5d3 checkout in `~/.cargo/git/checkouts`.

What was run, all in `cps-xmr` with a separate target dir that has since been deleted: `cargo test --lib` for monero-wallet (4 passed, including the new `unlock_time_is_read_from_the_prefix`), swap-feed (49 passed) and swap-fs (0 tests). `cargo check -p swap-asb -p swap-fs -p swap-feed` passed, and so did `cargo check -p swap-asb --features cairnport-attack-tests`. Both were dev profile and offline, against the working-tree `Cargo.lock` (see N4).

## Verdict: APPROVE WITH FIXES

The critical S4 hole is closed against an honest daemon. On the normal path the buyer now refuses a lock with `unlock_time != 0` before he can reach `XmrLocked` / encsig. The data folders, the regtest gate and the seed-RPC switch are fixed. Before the XMR build is used with real funds, fix these three:
- **N1:** the unlock check trusts one unauthenticated daemon reply. With the default RPC pool, one fast malicious node can answer it.
- **N2:** pruned nodes make the check fail permanently. This can hang a funds-recovery path.
- **N3:** the new `time_lock` attack mode cannot work with the pinned official wallet-rpc, so the fix has no end-to-end test.

N4 matters too: the committed `Cargo.lock` still pins the unreviewed monero-oxide revision. The other findings are low or info.

---

## S4 findings: status

| S4 # | Sev. | Finding | Status | Evidence |
|---|---|---|---|---|
| 1 | CRITICAL | Buyer accepts a time-locked Monero lock | **Fixed against an honest daemon; partly fixed overall** | `monero-wallet/src/wallets.rs:124-140` (`tx_unlock_time`: `get_transactions` with `prune:false`, takes `as_hex`), `:926-930` (`parse_unlock_time`: varint version, then varint unlock_time, which is correct for the Monero prefix), `:760` (`verify_transfer` refuses first), `:772-782` (`lock_has_no_unlock_time`: an unknown tx is an error, never a pass), `:855-864` (`wait_for_incoming_transfer` skips such candidates). Every buyer path to `XmrLocked` goes through `verify_transfer`: `swap/src/protocol/bob/swap.rs` (`XmrLockTransactionCandidate` at ~:708), which is reached from the transfer proof and from the scan, both via `common.rs:299`. A re-check before the encsig is not needed, because the txid commits to the prefix, so `unlock_time` cannot change for the same txid. Still open: the reply is not bound to the txid (N1), pruned nodes (N2), the attack test (N3). |
| 2 | HIGH | Shared data / config folders | **Fixed** | `swap-fs/src/lib.rs:7-9` (`CHAIN="XMR"`, `APP_DIR="cairnport-xmr-swap"`), `:42-68` (config, data and `…-wallet[-testnet]`), `:12-40` (`check_chain_marker`), called at `swap-asb/src/main.rs:157` and `swap/src/cli/api.rs:584`. There are no remaining references to `xmr-btc-swap` or `eigenwallet` paths. Gaps: L1, I1. |
| 3 | MEDIUM | Debug regtest shortcuts gated only on an environment variable | **Fixed** | `monero-sys/src/lib.rs:346-375`: the shortcut needs debug + `CAIRNPORT_SWAP_REGTEST=1` + network Mainnet + daemon `get_info.nettype == "fakechain"`, otherwise it bails. Both the unpinned binary (`:377-383`) and `--allow-mismatched-daemon-version` (`:555-558`) now hang on `regtest_verified`. A real mainnet node reports `mainnet`, so this fails closed. Release builds are unaffected (`cfg!(debug_assertions)`). |
| 4 | MEDIUM | monero-oxide moved to an unreviewed revision | **Partly fixed** | `Cargo.toml:42-47` now pins `rev = c8be5d3…`. The **committed** `Cargo.lock` in ddb1f1c still names `a6b46701…` (16 entries, 0 for c8be5d3). The re-lock to c8be5d3 exists only as an uncommitted change in the working tree. See N4. |
| 5 | LOW | `RPC_LOGIN` visible in `/proc/<pid>/environ` | **Partly fixed (accepted residual)** | `monero-sys/src/lib.rs:542-544`: `env_clear()` + PATH/HOME + RPC_LOGIN. The module doc is updated (`:13-15`). `PR_SET_DUMPABLE=0` was not added. That is correct: the dumpable flag is reset to 1 on `execve` of a normal binary, so the S4 suggestion would have had no effect. The exposure is inherent to the official binary and accepted. Leftovers: `private_runtime_dir` is still created and unused (`:528`, `:619`), and `write_private_file` is dead (`:329`). See I3 for env_clear side effects. |
| 6 | LOW | Price file: durability, validation, sequence | **Partly fixed** | Directory fsync after rename: done (`swap-feed/src/rate.rs:66-71`). Validation on load: done (`rate.rs:33-41`, same bounds as `MAX_FIXED_PRICE_SAT`). Config/file mismatch warning: done (`swap-asb/src/main.rs:237-239`). The **sequence cap is ineffective** (L2). The "signed admin policy" doc text is unchanged (`swap-asb/src/main.rs:232`). The quote-cache race is unchanged (optional). |
| 7 | LOW | `CAIRNPORT_ALLOW_SEED_RPC` accepts any value | **Fixed** | `swap/src/asb/rpc/server.rs:144,186`: `std::env::var(..).as_deref() != Ok("1")`. |
| 8 | LOW | Event file follows symlinks and keeps the old mode | **Partly fixed** | `swap/src/cli/api/tauri_bindings.rs:1491` adds `O_NOFOLLOW` (last path component only). A pre-existing file with a wider mode is still reused (no `fchmod` or owner check), and the write is still blocking on the async thread. Remaining severity is low. |
| 9 | INFO | Stale VEY / Carrot text | **Not fixed** | `monero-sys/src/lib.rs:1-11` (says the default binary is `veylorah-wallet-rpc`, but the code uses `monero-wallet-rpc`; "Carrot wallet fixes"), `:248`, `:696`, `:701` (start-up errors say "veylorah-wallet-rpc"), `:1346`, `:1367`; `swap-asb/src/main.rs:244` (`price_btc_per_vey`); `swap/src/asb/rpc/server.rs:113` ("per VEY"); `tauri_bindings.rs:12,16,827` (`buy-vey`). |
| 10 | INFO | Other commits | No change needed | — |

---

## New findings

### N1. MEDIUM: the unlock_time check trusts a single unauthenticated daemon reply, and with the default RPC pool one malicious node can answer it
- **Where:** `monero-wallet/src/wallets.rs:124-140` (`tx_unlock_time`) and `:772-782`.
- **Problem:** the blob from `get_transactions` is parsed without checking that it hashes to the requested txid. The response's `tx_hash` field is not checked either. By default the buyer's daemon is the local `monero-rpc-pool` (`swap/src/cli/api.rs:721-731`). The pool sends each request to one of the top 20 public nodes and races a second ("hedged", `monero-rpc-pool/src/proxy.rs:211,356`), so the first non-error reply wins. That makes the unlock check the weakest link. To forge a whole lock, a malicious node has to lie consistently in the block scan and in every confirmation poll. Here a seller who also runs a fast public node only has to win **one** request: the real time-locked transaction is in the chain, so every other check passes honestly.
  - Through `wait_for_incoming_transfer` the time-locked candidate is re-queried every 10 s (`:855-864`). The attacker gets many tries there, and then needs one more win in `verify_transfer`.
  - If the attack fails, the seller only ties up her own XMR until the unlock time she chose, so she can keep retrying across swaps.
  - `VeyDaemonRpc::new` (`:54-61`) also uses a reqwest client that honours `HTTP(S)_PROXY`, unlike every other client here (`.no_proxy()`). A plaintext proxy could rewrite the reply too.
  - Compared with before the fix this is strictly better (before, nothing was checked). It is still weaker than upstream eigenwallet, whose `monero-wallet-ng/src/verify.rs:38-71` fetches through monero-oxide, which checks the hash, and drops time-locked outputs with `not_additionally_locked()`.
- **Fix:** fetch the transaction with monero-oxide, which is already a dependency of `monero-wallet` (`monero-daemon-rpc`, `monero-simple-request-rpc`, `monero-interface`). Use `MoneroDaemon<SimpleRequestTransport>::pruned_transaction(hash)`. The `ProvidesTransactions` impl rejects a blob whose hash, including the prunable hash, does not match (`interface/src/provides_transactions.rs:286-319`). Then require `tx.prefix().additional_timelock == Timelock::None`. Better still, call `monero_wallet_ng::verify::verify_transfer` as an independent second check: it checks the timelock and the exact amount on the hash-bound transaction, and does not depend on wallet-rpc. Also refuse `get_transfers` entries whose `unlock_time` field is non-zero (`received_amounts` `:700-735`, `wait_for_incoming_transfer` `:845-866`). That value comes from wallet2's own scan, usually through other pool requests. Add `.no_proxy()` to the `VeyDaemonRpc` client when the URL is loopback, as `regtest_mainnet_verified` already does.

### N2. MEDIUM: pruned nodes make the check fail permanently, and a post-redeem recovery path can hang
- **Where:** `wallets.rs:134-137` (requires a non-empty `as_hex`); callers at `:859-862` (`Err` → `continue`, logged at debug level only) and `swap/src/protocol/bob/swap.rs:58-84` (`check_for_tx_redeem_and_xmr_lock`, used at `:637`, `:1226`, `:1267`, `:1337`).
- **Problem:** monerod fills `as_hex` only when it holds the prunable data. Otherwise it leaves `as_hex` empty and returns `pruned_as_hex` (`monero-src/src/rpc/core_rpc_server.cpp:1097-1102`). A pruned node (`--prune-blockchain`, common among public nodes) drops the prunable part of about 7/8 of transactions older than 5,500 blocks (about 7.6 days). The `unlock_time` is in the prefix, which is always present.
  - The normal buyer path is unaffected: the lock is fresh, and the cancel timelock branch still runs.
  - The Apollo / lost-state recovery path is affected. After Alice has redeemed the BTC, Bob must find the lock by scanning. The scan path now calls `lock_has_no_unlock_time`, and on a pruned single node it errors forever. Bob never moves to `BtcRedeemed`, and nothing at info/warn level says why. `CancelTimelockExpired` (`swap.rs:1226`) waits inside this call too. The money is not lost (switching to an unpruned node unblocks it), but the hang is silent in a path that exists to recover funds.
  - Also, in this post-redeem path, refusing a time-locked lock is the wrong policy: the BTC is already gone, so Bob should take the output and sweep it once it unlocks rather than wait forever.
- **Fix:** use N1's monero-oxide `pruned_transaction` (it handles `pruned_as_hex` + `prunable_hash`). At a minimum, fall back to `pruned_as_hex` when `as_hex` is empty, the same way monero-oxide does (`interface/daemon/src/lib.rs:480`). Give `wait_for_incoming_transfer` a `require_no_unlock_time: bool`, and pass `false` from `check_for_tx_redeem_and_xmr_lock`. Log refusals and fetch errors for a candidate at `warn`, once per txid (today a refused candidate logs a warning every 10 s for hours).

### N3. MEDIUM (test gap): the `time_lock` attack mode cannot produce a time-locked lock with the pinned official wallet-rpc
- **Where:** `monero-sys/src/lib.rs:1117-1131`; `swap/src/attack_tests.rs:6`.
- **Problem:** monero-wallet-rpc 0.18.4.x refuses `transfer` with a non-zero `unlock_time` (`WALLET_RPC_ERROR_CODE_NONZERO_UNLOCK_TIME`, `monero-src/src/wallet/wallet_rpc_server.cpp:1245-1250`; the same applies to `transfer_split` at `:1305` and `:1750`). In this mode the seller's lock call simply fails, the swap ends by timeout or refund, and the buyer's refusal code never runs. A "pass" in this mode proves nothing. The attack itself remains real: consensus still accepts `unlock_time`, and a seller can build the transaction with an older wallet or her own code. (Correction to S4 #1: the claim that "`monero-wallet-rpc transfer` even exposes `unlock_time`" is wrong for 0.18.4.)
- **Fix:**
  - (a) Add a unit test for the N1 check: a real mainnet transaction blob that carries an `unlock_time`, plus its hash, served by a mock daemon, must be refused; the same blob with a wrong hash must be an error; a `pruned_as_hex`-only reply must be read.
  - (b) For the end-to-end attack, give the attacking seller only a wallet-rpc that still accepts `unlock_time`, through `CAIRNPORT_XMR_WALLET_RPC` (for example a 0.18.2.x build, or a one-line patch of 0.18.4.6 that removes the check). Alternatively, build the lock with monero-oxide in `attack_tests.rs`.
  - (c) In the e2e test, assert that the buyer log contains "Lock transaction carries an unlock_time; refusing it", not merely that the swap ended in a refund.

### N4. MEDIUM (supply chain / reproducibility): the committed `Cargo.lock` does not match the pinned monero-oxide revision
- **Where:** `Cargo.lock` at ddb1f1c (`git show HEAD:Cargo.lock` has 16 entries for `a6b46701…`, none for `c8be5d3`); `Cargo.toml:42-47`.
- **Problem:** the re-lock to c8be5d3 is only an uncommitted working-tree change. It also moves `simple-request` 0.3.2 → 0.2.0 and the monero-oxide crate versions back to 0.1.x. Anyone who builds from the commit gets a lock that disagrees with the manifest: `--locked` fails, and without it cargo re-resolves silently. Release reproducibility and the "reviewed revision" claim depend on the lock being in the commit.
- **Fix:** commit the re-locked `Cargo.lock` (check that every `monero-*` entry is `?rev=c8be5d3…`) and build release binaries with `--locked`.

### L1. LOW: the chain marker heuristic misses GUI-mode buyer data and does not record the network
- **Where:** `swap-fs/src/lib.rs:26`.
- **Problem:** "has swap data" means only `<dir>/sqlite` or `<dir>/seed.pem`. Buyer GUI swap databases live at `<base>/identities/<address>/sqlite` (`swap/src/cli/api.rs:752-754`), so a GUI-only upstream or VEY base directory passed with `--data-base-dir` is adopted and marked "XMR". The risk is small because identities are keyed by wallet address, and the wallet directory is now product-specific.
  - The marker records only the chain, not mainnet/testnet. That is fine today because the buyer uses `mainnet`/`testnet` subfolders and wallet2 refuses a wallet with the wrong nettype.
  - On the seller side, `harden_data_dir` and log initialisation run before the marker check (`swap-asb/src/main.rs:151-157`), so a foreign directory is chmod'ed and gets XMR logs before the refusal. This is harmless.
  - **Upgrades and funds:** no deployed directories exist (test builds only), so moving the default folders does not strand live swaps. When a directory is refused, the error says exactly how to adopt it, and nothing is deleted. A refused buyer with a live swap has to act before the punish timelock, so the message must stay clear.
  - There is no unit test for `check_chain_marker` (swap-fs has 0 tests).
- **Fix:** treat any entry other than `logs`, `CAIRNPORT_CHAIN` and the empty dir as "not empty" (in particular `identities/`). Optionally write `chain=XMR network=<mainnet|testnet>`. Run the marker check before `harden_data_dir` and log initialisation. Add tests: new dir, own marker, foreign marker, unmarked dir with data.

### L2. LOW: the price sequence cap is ineffective
- **Where:** `swap/src/asb/rpc/server.rs:500-508`.
- **Problem:** only `sequence == u64::MAX` is refused. A single call with `u64::MAX - 1` locks the price in the same way: the next change would have to be `u64::MAX`, which is refused, so every later change fails until someone edits the file by hand.
- **Fix:** require `sequence == current.sequence + 1`, or `current.sequence < sequence && sequence <= current.sequence + 1_000_000`, using `checked_add`.

### I1. INFO: env_clear side effects for the wallet-rpc child (functional risk is low on Linux)
- **Where:** `monero-sys/src/lib.rs:540-544`.
- **Assessment:**
  - Proxy variables (`HTTP(S)_PROXY`, `ALL_PROXY`) were never used: epee's HTTP client ignores them and only knows `--proxy`. Remote daemons are reached directly, as before, and the buyer's default is the local pool, which handles Tor.
  - `TZ`, `LANG`, `LC_*`: only affect log timestamps and locale. The "C" locale is safer, because an invalid `LANG` is a known wallet start-up crash.
  - `HOME` is kept, which wallet2 needs for `~/.shared-ringdb`.
  - What is lost:
    - (a) `SSL_CERT_FILE`/`SSL_CERT_DIR`. This matters only for an `https` daemon on systems that rely on those variables (NixOS, custom OpenSSL), and wallet-rpc's SSL autodetect then quietly falls back to plaintext. The daemon is untrusted anyway; separately, `Daemon.ssl` is never passed as `--daemon-ssl enabled` (pre-existing).
    - (b) `LD_LIBRARY_PATH` for a dynamically linked self-built wallet-rpc. Start-up then fails with an error, which is fail-closed.
    - (c) `MONERO_LOGS`/`MONERO_LOG_FORMAT`, used for debugging.
    - (d) On Windows, `SystemRoot` is required for Winsock and the CSPRNG, so `env_clear` would break wallet-rpc there. Non-Linux platforms are already refused (`port_owned_by` returns false, `:456-460`), so this is a porting trap, not a current bug.
- **Fix (optional):** also pass `SSL_CERT_FILE`, `SSL_CERT_DIR`, `LD_LIBRARY_PATH`, `MONERO_LOGS` and `MONERO_LOG_FORMAT`, and on Windows `SystemRoot`/`windir`/`TEMP`, when they are set. Pass `--daemon-ssl enabled` when `Daemon.ssl` is true.

### I2. INFO: debug/feature gates cannot leak into a release build
- **Assessment:**
  - `cairnport_regtest()` (`swap-env/src/env.rs:94-96`), `test_regtest()` (`monero-sys/src/lib.rs:346-348`) and the `time_lock` code (`:1122`) all depend on `cfg!(debug_assertions)`, which is false in `--release`. The release workflow (`.github/workflows/build-release-binaries.yml:78-81`) uses `--release`, and `[profile.release]` does not turn on `debug-assertions`.
  - Enabling `cairnport-attack-tests` through swap or swap-asb in release hits `compile_error!` (`swap/src/attack_tests.rs:8-9`). Enabled on monero-sys alone, the code is inert in release but has no guard of its own.
  - Even in a debug build, the `time_lock` code also needs `CAIRNPORT_SWAP_REGTEST=1` and `CAIRNPORT_ATTACK=time_lock`, and (N3) has no effect with the official binary.
- **Fix (hardening):** add `#[cfg(all(feature = "cairnport-attack-tests", not(debug_assertions)))] compile_error!(...)` to monero-sys. Consider gating the regtest shortcuts on an explicit `cairnport-regtest` cargo feature instead of `debug_assertions`, so a release built with `-C debug-assertions` cannot enable them.

### I3. INFO: small leftovers
- `parse_unlock_time` / `read_varint` (`wallets.rs:912-930`) accept a non-canonical 10-byte varint and silently drop bits above 64. For example, nine `0x80` bytes followed by `0x02` parse as `0`. Monero consensus rejects such a varint (overflow), so only a lying daemon could send one, which N1's hash binding removes.
- `private_runtime_dir` is created and unused (`monero-sys/src/lib.rs:528`, `:619`), and `write_private_file` is dead (`:329`). Remove them.
- `verify_wallet_password` never tries Mainnet without a pin, so the password check always fails in debug regtest (`monero-sys/src/lib.rs:~1461`). This was noted in S4 and only affects tests.
