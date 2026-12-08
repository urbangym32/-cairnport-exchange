# Review S7: re-review of the S6 fixes (Cairnport shared engine + XMR variant)

Trees reviewed (read-only; nothing was built or run):
- `/home/claude/swap/cps`, commit `8e83788` ("review S6 follow-ups (shared engine)").
- `/home/claude/swap/cps-xmr`, branch `cairnport-xmr`: `c3fca32`, `aa4e7fa` and `03f2e0a`.

`git range-diff afe6e25..ec0eb2e 8e83788..aa4e7fa` shows `c3fca32` and `aa4e7fa` are patch-identical to the S6-reviewed `677e48d` / `ec0eb2e`. They were only rebased. The new code is therefore `8e83788` plus `03f2e0a`. Line numbers refer to `cps-xmr` at `03f2e0a` unless noted.

Reference sources:
- monero-oxide `c8be5d3`: `/root/.cargo/git/checkouts/monero-oxide-b8bf0e0a48460d60/c8be5d3/monero-oxide`. "oxide" below means paths under this tree.
- Monero v0.18.4: `/home/claude/swap/xmr/monero-src`.
- VEY: `/home/claude/swap/vey-src`.

## Verdict: APPROVE WITH FIXES

The S6-1 fix is correct for what it targets.
- The prefix that carries `unlock_time` is bound to the requested txid by the hash, and the daemon-supplied prunable hash cannot weaken that.
- The fix works on pruned nodes and for pool transactions.
- Every error is retried, and the retry loop is bounded by the cancel timelock.
- It adds no new credential, TLS or proxy exposure.

S6-2, S6-4 and S6-5 are fixed.

**The same lying-daemon primitive still forges the amount, though (S7-1).** The fix re-checks only the time lock against the hash-checked copy. The amount, which is the other half of `verify_transfer`, still comes from wallet2's daemon-labelled view. A seller who wins the one `getblocks.bin` request can get a lock that pays the buyer nothing accepted as valid. The impact is at least as bad as S6-1. The fix is small: monero-oxide is already in use and upstream's `monero-wallet-ng::verify` already does it. It must land before mainnet use with the public-node pool.

---

## S6 findings: status

| S6 # | Sev. | Finding | Status | Evidence |
|---|---|---|---|---|
| S6-1 | MEDIUM | Wallet view does not bind `unlock_time` to the txid | **Fixed for unlock_time. The amount is still open (S7-1)** | `monero-wallet/src/wallets.rs:715-729`, `:749-756`. Analysis below. |
| S6-2 | LOW | No unit test for the `timelocked` rule | **Mostly fixed** | `received_outputs` is now a pure function (`wallets.rs:894-920`) with a test (`:993-1010`). Gaps are in S7-3. The daemon-copy helper has no test (S7-3). |
| S6-3 | INFO | Price load path does not bound `sequence` | Unchanged (optional) | none |
| S6-4 | LOW | macOS: `config.toml` trips the marker check | **Fixed, no bypass** | `swap-fs/src/lib.rs:27-32`. Analysis below. |
| S6-5 | INFO | Leftovers | **Fixed** | `swap/src/asb/rpc/server.rs:113-116`: the doc comments are now on the right constants and say "XMR". `swap-feed/src/rate.rs:15,193,231` now say XMR. No `VEY` text is left in `swap-feed/src` or `server.rs`. The shared engine `cps` still says "per VEY", which is correct for the VEY build. `.DS_Store` is still not ignored (nicety). |

---

## S6-1 analysis: `daemon_copy_timelocked`

### Hash binding: sound
`ProvidesTransactions::pruned_transaction` is the blanket impl over `ProvidesUnvalidatedTransactions` (oxide `interface/src/provides_transactions.rs:286-319`). It calls `validate_pruned_transactions` (`:198-245`), which compares the result of `verify_as_possible(requested_hash)` (`:47-59`) with the hash that was **requested**. The `tx_hash` the daemon returns is never trusted.

For V2, the hash is `keccak(prefix_hash(2) ‖ keccak(rct_base) ‖ prunable_hash)` (oxide `src/transaction.rs:565-585`).

**Can a daemon pair the real txid with a prefix that has a different `unlock_time`?** No.
- The daemon controls `prunable_hash` (`interface/daemon/src/lib.rs:557-559`), but that value is only the third 32-byte leaf.
- To match T's hash with a different prefix, the daemon needs a Keccak second preimage or collision on the outer hash, or on `prefix_hash`.
- A free `prunable_hash` only lets it lie about the CLSAG/BP data, which is never read here.

**Can the parsed value differ from the hashed bytes?** No.
- The prefix is re-serialized from the parsed struct before hashing.
- `Timelock::read` maps raw `0` to `None`, values below 500,000,000 to `Block`, and the rest to `Time`. `Timelock::write` writes the same raw varint back (`src/transaction.rs:165-199`), so the mapping is injective.
- A hash match therefore implies that the parsed `additional_timelock` is T's real `unlock_time`. `Timelock::None` holds exactly when `unlock_time == 0`. The check at `wallets.rs:728` is correct.

Edge cases:
- **The daemon claims the transaction is V1.** No prunable hash is verified, but `validate_pruned_transactions` then fetches the full V1 transaction through the hash-checked `transactions()` path and requires it to equal the pruned one (`:226-242`). This is safe.
- **A "proofs: None" V2 transaction** (the RctNull / miner form) forces `prunable_hash = [0;32]` (`:33-35`) and still hashes the prefix. This is safe.

### Pruned nodes and pool transactions: work
- The request is `get_transactions` with `"prune": true` (`interface/daemon/src/lib.rs:524-529`).
- monerod returns `pruned_as_hex` + `prunable_hash` both for chain transactions on pruned nodes and for pool transactions (`monero-src/src/rpc/core_rpc_server.cpp`, `on_get_transactions`: the pool fallback builds the pruned blob and the prunable hash, and `prune` selects the split form).
- One exception: a restricted RPC hides stem-phase (Dandelion++) pool transactions. That gives `missed_tx`, then `TransactionNotFound`, then `Err`, then a retry until the transaction is fluffed. This is liveness only.

### Error handling: errors are retried, never passed
- Any connection, timeout, parse, hash-mismatch or not-found error propagates as `Err` out of `verify_transfer` (`wallets.rs:753`, `?`).
- `verify_transfer` has a single caller, `State3::verify_xmr_lock_transaction` (`swap/src/protocol/bob/common.rs:298-305`, `?`). That is wrapped in `infallible_verify_xmr_lock_transaction` (`:332-358`), which retries transient errors without limit.
- The retry runs in a `select!` against the cancel timelock and the early refund (`swap/src/protocol/bob/swap.rs:707-745`). A daemon that keeps failing the fetch therefore leads to the refund path, not to acceptance.
- If the wallet view already says time-locked, the function returns `Ok(false)` before the fetch (`:744-747`). That is fail-closed.
- No other caller of `verify_transfer` exists. `wait_for_incoming_transfer` and the post-redeem path are unchanged, so N2 stays fixed.

### Daemon URL / client: no new exposure
- **URL.** The URL is `Daemon::to_url_string()` (`monero-sys/src/lib.rs:134-137`): `scheme://host:port`, rebuilt from the parsed `hostname` / `port` / `ssl`. The URL's userinfo and path are dropped (`:109-121`). No credentials ever reach `SimpleRequestTransport`, so its `@` digest-auth parser is never reached. It is the same endpoint that wallet-rpc and `VeyDaemonRpc` already use: by default the loopback `monero-rpc-pool` (`swap/src/cli/api.rs:721-735`).
- **Proxies.** `simple-request` (hyper + hyper-rustls) does not read `HTTP(S)_PROXY`. For the loopback pool that is the desired behaviour; `VeyDaemonRpc`'s reqwest does read them (S5/S6 optional `.no_proxy()` note, still open at `wallets.rs:54-61`). For a user-supplied `SingleNode` URL it behaves like wallet-rpc, which is also started with the proxy environment stripped (`monero-sys/src/lib.rs:504`). Tor goes through the pool, so there is no new IP-leak path.
- **TLS.** `simple-request` is built with `tls` and without `webpki-roots`, so it uses the platform roots. An `https` single node with a self-signed certificate would make every verify `Err`, which leads to retries and then refund. This fails closed (S7-4).
- **Timeouts and size limits.** Each request has a 30 s timeout (oxide `simple-request/src/lib.rs:21,303-310`). The response-size limits stay on by default.

### What remains: see S7-1
The fix proves `unlock_time` from the hash-checked copy but still takes **the amount** from the forgeable wallet view (`wallets.rs:757`).

---

## New findings

### S7-1. MEDIUM (blocking for mainnet with the public-node pool): the lock amount is still taken from the daemon-forgeable wallet view
- **Where:** `monero-wallet/src/wallets.rs:757` (`received.amounts.contains(...)`). The amounts come from `received_amounts` (`:684-711`), which reads wallet2's `get_transfers` after a refresh.
- **Root cause.** This is the same as S6-1. wallet2 labels each block transaction blob with the daemon-supplied `b.tx_hashes[idx]` and never re-hashes it (`monero-src/src/wallet/wallet2.cpp:3041-3046`, `:3549`). It decodes the amount from that blob's `ecdhInfo` and checks it only against that blob's own `outPk`.
- **Attack.** Same preconditions as S6-1: the seller's node answers the one `getblocks.bin` request covering the lock block, and she makes sure the lock is first seen mined.
  - She publishes a real transaction T with `unlock_time = 0` that pays the shared address **nothing**, or less than agreed.
  - For T's slot she serves a forged blob. Its output is built with the shared view key (which she has) and the buyer's public spend key, and it encodes exactly `expected_amount`. The outPk matches, so wallet2's commitment check passes.
  - The wallet view reports T paying the right amount with `unlock_time 0`.
  - `daemon_copy_timelocked` fetches the real T: its hash matches and it has no time lock, so it passes.
  - `verify_transfer` returns `true`. The buyer sends the encsig and the seller redeems the BTC. The buyer later finds no spendable output.
  - This is a full loss of the trade, so it is at least as severe as S6-1. The hash-checked `scan_tx` runs only when `tx_presence` says `InPool` (`:702`), so a mined-first lock never goes through it.
- **Fix (XMR build).**
  - Decide the amount from the same hash-checked copy. `monero_wallet_ng::verify::verify_transfer` (`monero-wallet-ng/src/verify.rs:38-69`) does exactly this. It calls `pruned_transaction(tx_id)`, scans with the view pair, applies `.not_additionally_locked()`, and the oxide scanner rebuilds and checks the commitment (oxide `wallet/src/scan.rs:222-232`). The `rct_base` it reads is hashed into the txid, so the amount is bound to T.
  - `swap` already depends on `monero-wallet-ng` (`swap/Cargo.toml:67`).
  - Require **both** checks: wallet view and oxide scan agree on amount and no time lock. Or replace `daemon_copy_timelocked` with this function, since it subsumes it.
  - Use `monero_wallet_ng::verify::largest_received_utxo` for the Hermes amount the same way. It is dormant on this backend today, but it is forgeable in the same way.
  - Correct the comment at `wallets.rs:749-752` / `:904-906`. It should say that neither the time lock **nor the amount** in the wallet view is proof.
- **VEY build (shared engine, outside this review's scope).** VEY wallet2 has the same pattern: `vey-src/src/wallet/wallet2.cpp:3302-3308` passes `b.tx_hashes[idx]` to `process_new_scanned_transaction`. VEY consensus rules out the time-lock variant but not this amount variant. Track it separately. Options are a hash-checked fetch plus a Carrot-aware decode, or requiring a trusted daemon for `verify_transfer`.
- **Test.** Add a unit test with a real XMR lock fixture: the right amount gives `true`, a wrong amount gives `false`, a time-locked transaction gives `false`, a wrong hash gives `Err`, and a reply with only `pruned_as_hex` + `prunable_hash` works.

### S7-2. LOW: `daemon_copy_timelocked` builds a new `MoneroDaemon` every call; untested through the pool
- **Where:** `wallets.rs:720-723`.
- **Problem.** `SimpleRequestTransport::new` calls `MoneroDaemon::new`, which first sends a JSON-RPC **batch** probe to `/json_rpc` (oxide `interface/daemon/src/lib.rs:143-179`).
  - Through `monero-rpc-pool`, monerod's `-32700` reply counts as a JSON-RPC error. The pool tries further node pairs and returns the third erroring reply (`monero-rpc-pool/src/proxy.rs:271-284`), so each verify spends up to roughly 3 hedged round-trips just on the probe.
  - Any upstream that answers with a different error code (for example a reverse proxy) makes the constructor fail with `InvalidInterface`, and the verify is retried.
  - This is liveness only, and it is bounded by the cancel timelock. However, the full scratch-wallet refresh is redone before the fetch on every retry. Over Tor that can repeatedly hit the 30 s per-request timeout.
- **Fix.**
  - Do the cheap hash-checked fetch **before** the scratch refresh.
  - Build the transport once (or cache it per daemon URL), using `with_custom_timeout` matched to the pool or Tor.
  - Make the N3 e2e run `verify_transfer` through `monero-rpc-pool`, not straight against monerod. The harness uses `SimpleRequestTransport` directly against monerod (`monero-harness/src/lib.rs:403`), so the pool path is untested.

### S7-3. LOW: test gaps
- **`received_outputs_flags_unlock_time`** (`wallets.rs:993-1010`) covers 0, non-zero in `pool`, missing, an unrelated txid and an empty reply. Still missing from the S6-2 list:
  - a non-integer `unlock_time` (`"0"`, `-1`, `1.0`; all must count as locked);
  - two entries for the same txid where only one is non-zero, one in `in` and one in `pool` (must be locked);
  - an `amounts: []` fallback to `amount`.
- **`daemon_copy_timelocked`** has no unit test. S6-1 asked for three: a time-locked blob plus its hash is refused, a wrong hash is an error, and a pruned-only reply works. A mock `ProvidesUnvalidatedTransactions` over fixed hex makes this cheap. Fold it into the S7-1 test.

### S7-4. INFO: `https` single node with a private CA or self-signed certificate
`simple-request` validates TLS against the platform roots, so such a node makes every `verify_transfer` fail. The result is retries, then the refund path. That fails closed and is not a security issue, but it is a support trap. Document it, or fail fast at startup with a test fetch.

### S7-5. INFO: one forged reply can still abort an honest swap
A lying daemon can hide T, or show it as time-locked, in the wallet view. `verify_transfer` then returns `Ok(false)` and the swap goes to `WaitingForCancelTimelockExpiration`, which leads to a refund. This is pre-existing griefing, not a funds risk, and it is unchanged by the fix. If wanted, count only refusals that the hash-checked copy confirms, and treat a disagreement between the wallet view and the oxide scan as `Err` (retry) instead of `Invalid`. Once S7-1 is fixed this is a cheap change.

---

## S6-4 bypass analysis (`config.toml` exemption)
`swap-fs/src/lib.rs:27-32` now ignores top-level entries named exactly `logs` and `config.toml` when it decides whether an unmarked directory is "not empty".

**No bypass.**
- Swap state lives in other names (`sqlite`, `seed.pem`, `identities/`, `wallets/`), and any of them still refuses.
- A directory holding only `logs` and `config.toml` contains no swaps, so adopting it, which writes the marker, loses nothing.
- Hiding state inside a *directory* named `config.toml` would need a deliberate act. It is not something another build produces.
- On case-insensitive macOS, a `Config.toml` is not exempt, which fails closed.
- Mismatched builds already keep apart: the XMR and VEY builds use different app folders (`APP_DIR = "cairnport-xmr-swap"`, `:9`).

The ASB order (`swap-asb/src/main.rs:138-160`) is: `initial_setup` writes `config.toml`, then logs, then `harden_data_dir` (chmod only), then `check_chain_marker`. With the exemption, a fresh macOS install now passes.

---

## Summary of required fixes
1. **S7-1 (MEDIUM, blocking for mainnet on the public pool):** decide the lock amount (and the time lock) from the hash-checked monero-oxide copy (`monero_wallet_ng::verify::verify_transfer` / `largest_received_utxo`) and require it to agree with the wallet view. Add a fixture test. Track the VEY equivalent.
2. S7-2 (LOW): fetch before the refresh, reuse the transport, and run the e2e through `monero-rpc-pool`.
3. S7-3 (LOW): close the remaining test gaps.
