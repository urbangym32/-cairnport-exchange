# Review S6: re-review of the S5 fixes (Cairnport shared engine + XMR variant)

Trees reviewed (read-only, nothing built or run):
- `/home/claude/swap/cps`, commit `afe6e25` ("fixes from review S5 (shared engine)"); previous fix `26569f5` for context.
- `/home/claude/swap/cps-xmr`, branch `cairnport-xmr`: `677e48d` (XMR variant, rebased on afe6e25) and `ec0eb2e` (cleanup).

`git range-diff 26569f5..ddb1f1c afe6e25..677e48d` shows that `677e48d` is patch-identical to the S5-reviewed `ddb1f1c`. The only new code is therefore `afe6e25` plus `ec0eb2e`. Line numbers refer to `cps-xmr` at `ec0eb2e` unless noted.

Reference sources:
- Monero wallet2 / wallet-rpc v0.18.4.x: `/home/claude/swap/xmr/monero-src`.
- VEY wallet-rpc: `/home/claude/swap/vey-src`.

## Verdict: APPROVE WITH FIXES

N2, L1, L2, N4 and the INFO items are fixed, and the fixes add no regression in funds safety. On every buyer path that gives up something, the lock is now judged by `verify_transfer` (amount + `unlock_time`). The post-redeem recovery path no longer hangs on pruned nodes.

**N1 is not fixed, though.** The fix rests on the claim that "the wallet computes the txid itself, so a lying daemon can't swap the unlock_time". For transactions the wallet learns from a block refresh, and for pool transactions delivered with `getblocks.bin`, that claim is false in monero wallet2. The wallet labels the parsed blob with the **daemon-supplied** hash and never checks that the blob hashes to it. So one forged daemon reply can still make a time-locked lock look unlocked (S6-1). Before the XMR build is used on mainnet with the default public-node pool, add a hash-bound daemon check. The fix is small, and it also needs no full blob, so it keeps N2 fixed.

---

## S5 findings: status

| S5 # | Sev. | Finding | Status | Evidence |
|---|---|---|---|---|
| N1 | MEDIUM | Unlock check trusts one unauthenticated daemon reply | **Not fixed (premise wrong); see S6-1** | `monero-wallet/src/wallets.rs:714-721`. The value comes from wallet2's own records, which a single forged `getblocks.bin` reply can poison (`monero-src/src/wallet/wallet2.cpp:3045`, `:3549`, `:3155-3157`). This is narrower than before: one attempt per verify, not one every 10 s. |
| N2 | MEDIUM | Pruned nodes make the check fail forever; post-redeem path can hang | **Fixed** | `getblocks.bin` always carries the prefix, so `unlock_time` is present on pruned nodes too. `tx_block_height` / `tx_presence` do not need `as_hex` (`wallets.rs:100-134`). `wait_for_incoming_transfer` no longer checks unlock_time (`:828-832`), so `check_for_tx_redeem_and_xmr_lock` (`swap/src/protocol/bob/swap.rs:58-84`) takes the lock after Alice has redeemed and never refuses it. That is the right policy, because the BTC is already gone. |
| N3 | MEDIUM (test gap) | `time_lock` attack mode cannot work with official wallet-rpc | **Open, handled in testing (accepted)** | See "Attack-mode reachability" below. The e2e must assert the refusal log line `Lock transaction carries a non-zero unlock_time; refusing it` (the text changed from S5's suggestion). Add a unit test that covers S6-1 (see Fix). |
| N4 | MEDIUM | Committed `Cargo.lock` not on monero-oxide c8be5d3 | **Fixed** | `Cargo.lock` at `ec0eb2e`: all 16 `kayabaNerve/monero-oxide` sources are `?rev=c8be5d3…#c8be5d3…`, with 0 left for `a6b4670`. This matches `Cargo.toml:42-47`. Release builds should still use `--locked`. |
| L1 | LOW | Chain marker misses GUI data / ordering | **Fixed (one porting note, S6-4)** | `swap-fs/src/lib.rs:24-33`: any entry other than `logs` refuses. CLI: the check runs before hardening and log init (`swap/src/cli/api.rs:584-587`). ASB: log init (`logs/` only) and `harden_data_dir` (chmod only, creates nothing) still run first (`swap-asb/src/main.rs:151-157`). On Linux neither writes anything that trips the check. |
| L2 | LOW | Price sequence cap ineffective | **Fixed** | `swap/src/asb/rpc/server.rs:502-518`. `sequence <= current.sequence` is rejected first, so `sequence - current.sequence` cannot underflow, and the step is bounded at 1,000,000. Reaching `u64::MAX` now takes about 1.8e13 accepted calls. See S6-3 for the load path. |
| I2 | INFO | Debug/feature gates | **Unchanged, still safe** | See below. The suggested `compile_error!` in monero-sys was not added (optional). |
| I3 / S4-9 | INFO | Dead login-file code; stale VEY text | **Mostly fixed** | `ec0eb2e` removes `private_runtime_dir` / `write_private_file` and fixes the monero-sys module doc and the start-up errors. Some VEY text is left (S6-5). |

---

## Caller audit: wait_for_incoming_transfer / verify_transfer / largest_received_utxo

Every caller in `swap/` (no others exist outside the wallet crate):

1. **`BtcLocked`** (`bob/swap.rs:550-683`). Three branches lead toward the lock:
   - a buffered transfer proof (`:573-584`);
   - a live transfer proof (`:654-662`);
   - the scan via `wait_for_incoming_xmr_lock_transaction` → `wait_for_incoming_transfer` (`common.rs:241-266`, `bob/swap.rs:664-675`).

   All three go **only** to `XmrLockTransactionCandidate`. The scan result is a candidate, not an acceptance.
2. **`XmrLockTransactionCandidate`** (`:685-743`) → `infallible_verify_xmr_lock_transaction` → `verify_transfer` (`common.rs:290-317`). If `timelocked` is set or the amount is wrong, the result is `Invalid` and the swap goes to `WaitingForCancelTimelockExpiration` (refund path). An `Err` is retried, never passed.
3. **`XmrLockTransactionSeen` → `XmrLocked` → `EncSigReadyToBeSent`** (`:745-830`). These are reachable only after `Valid`, and the encrypted signature is sent only from `XmrLocked`.
4. **Resume after a crash.** A persisted `XmrLockTransactionCandidate` re-verifies. A persisted `XmrLockTransactionSeen` / `XmrLocked` / `EncSig*` was verified before it was written. The txid commits to the prefix, so `unlock_time` cannot change for the same txid, and no re-check is needed (with an honest daemon, see S6-1).
5. **Post-redeem recovery** (`check_for_tx_redeem_and_xmr_lock`, used at `:637`, `:1226`, `:1267`, `:1337`). It uses `wait_for_incoming_transfer` with no verify. This is correct: Alice already holds the BTC, so Bob must take whatever is there. A time-locked output then makes "Redeeming Monero" retry until it unlocks, which costs time, not funds.
6. `largest_received_utxo` is used only for the Hermes keys after `verify_transfer` passed (`common.rs:312-314`). It ignores `timelocked`, which is fine: Hermes never resolves on this backend.

Result: with a truthful wallet view, no buyer path sends the encrypted signature or redeems before a time-locked or wrong-amount lock is refused. The behaviour change, where the scan returns a time-locked candidate and the swap aborts instead of skipping it, can only be triggered by Alice, who can abort anyway. It fails closed.

`unlock_time` presence: both official `monero-wallet-rpc` (`wallet_rpc_server.cpp:485,504,538,568`; `wallet2.cpp:2929,3012`) and `vey-src` (`wallet_rpc_server.cpp:528,547,582,612`) always serialize `unlock_time` from `tx.unlock_time`. "Missing = time-locked" therefore never fires on an honest wallet, and the VEY build is unaffected.

---

## New findings

### S6-1. MEDIUM: the "wallet computes the txid itself" premise is false, so N1 is still open
- **Where:** `monero-wallet/src/wallets.rs:714-721`, which carries the comment that makes the claim. The source of the value is in Monero v0.18.4 `src/wallet/wallet2.cpp`:
  - `:3549`: block transactions are parsed with `parse_and_validate_tx_base_from_blob` only. No hash is computed or compared.
  - `:3045`: `process_new_transaction(b.tx_hashes[idx], parsed_block.txes[idx], …)`. The txid is the hash list inside the block the daemon served. It is never checked against the blob.
  - `:3155-3157`: pool transactions that arrive in the `getblocks.bin` pool extent take `pool_tx.tx_hash` from the daemon, also unchecked.
  - Only `get_pruned_tx` (`:964-995`, used by `get_transactions`-based pool queries and `scan_tx`) checks the hash.
- **Attack:** the seller publishes a real lock with the agreed amount and a far-future `unlock_time`, and makes sure it is first seen mined. She can submit it privately to a miner, or simply wait if the buyer's scan does not catch it while it is in the pool. She also runs a public node that the buyer's `monero-rpc-pool` selects, or wins the hedged race (`swap/src/cli/api.rs:721-731`).
  - When `verify_transfer` refreshes its fresh scratch wallet (`received_amounts`, `wallets.rs:684-736`), her node answers the one `getblocks.bin` request that covers the lock block. It serves the genuine block, whose `tx_hashes` still contain T, together with a copy of T's blob with `unlock_time` set to 0. Signatures are not checked, so the outputs stay the same and decode to the right amount.
  - wallet-rpc then reports T with `unlock_time: 0`.
  - Every other check is answered honestly, because T really exists and is confirmed. The buyer reaches `XmrLocked`, sends the encsig, and the seller redeems the BTC. The buyer's XMR stays locked until the chosen height.
- **Compared with S5:** the threat is the same, and so is the "win one request" requirement. It is narrower in one respect: before, the candidate was re-queried every 10 s, and now there is one attempt per verify. If the pool contents reach the wallet through a hash-checked `get_transactions` / `scan_tx`, the honest `unlock_time` appears too, and the `any`-match refuses. It does not help against a mined-first lock. A buyer who uses his own trusted `monerod` is not exposed.
- **Fix:**
  - Keep the wallet check, and **also** require a hash-bound daemon check in `verify_transfer` only (not in `wait_for_incoming_transfer`, so the post-redeem path keeps the N2 behaviour).
  - Fetch T with monero-oxide (`MoneroDaemon<SimpleRequestTransport>::pruned_transaction(hash)`, already a dependency). It recomputes the hash from `pruned_as_hex` + `prunable_hash` and rejects a mismatch (`interface/src/provides_transactions.rs:286-319`), so it works on pruned nodes.
  - Require `tx.prefix().additional_timelock == Timelock::None`. A fetch error is `Err` (retry), never a pass.
  - Fix the code comment.
  - Add the S5-N3(a) unit test for this helper: a real time-locked blob and its hash must be refused, a wrong hash must be an error, and a `pruned_as_hex`-only reply must work.
  - Optional: add `.no_proxy()` for loopback daemon URLs in `VeyDaemonRpc::new` (`wallets.rs:54-61`). It is still missing, as noted in S5-N1.

### S6-2. LOW: no unit test for the new `timelocked` logic, and the old test was deleted
- **Where:** `wallets.rs:709-731` (inline JSON handling), `:894-898`. `unlock_time_is_read_from_the_prefix` was removed with the parser, and nothing replaced it.
- **Problem:** the rule for a missing field, a non-zero value, and a pool entry versus an `in` entry is safety-critical and untested. N3's e2e is still pending.
- **Fix:** move the per-entry logic out of the `get_transfers` JSON into a pure function, and test these cases: `unlock_time` 0 / non-zero / missing / non-integer, an entry in `pool` only, and two entries for the same txid with only one of them non-zero.

### S6-3. INFO: the price file load path does not bound `sequence`
- **Where:** `swap-feed/src/rate.rs:28-46`.
- **Assessment:** the file holds `sequence` as is. A file left at `u64::MAX` or `u64::MAX-1` by an earlier build or a hand edit still blocks every RPC change until the file is edited. This bypasses nothing meaningful: whoever can write the 0600 file can set any price anyway. The arithmetic in `server.rs:502-518` is overflow- and underflow-free.
- **Fix (optional):** on load, refuse or warn when `sequence > u64::MAX - MAX_SEQUENCE_STEP`.

### S6-4. LOW (porting trap): on macOS the ASB's own config file would trip the marker check
- **Where:** `swap-asb/src/main.rs:138-157`; `swap-env/src/defaults.rs:113-118,159-169`.
- **Problem:** on macOS, `directories_next` puts `config_dir` and `data_dir` in the same folder (`~/Library/Application Support/cairnport-xmr-swap`). So the default `asb/mainnet/config.toml` is written by `initial_setup` **inside** the default data dir `asb/mainnet` before `check_chain_marker` runs. Every start, including a fresh install, would then be refused ("not empty but has no CAIRNPORT_CHAIN marker").
  - On Linux the two folders differ (`~/.config` vs `~/.local/share`), and the wallet-rpc backend is Linux-only today, so this is not a live bug.
  - The same happens on Linux if an operator picks the config folder as the data dir at the prompt. The error message tells them how to recover.
- **Fix:** also ignore `config.toml`, or run the marker check (and marker creation) before `initial_setup`. Ignoring `.DS_Store` as well is a nicety.

### S6-5. INFO: leftovers
- `swap/src/asb/rpc/server.rs:113-116`: the new doc line was inserted between the `MAX_FIXED_PRICE_SAT` doc and its constant. As a result, `MAX_SEQUENCE_STEP` carries both doc lines ("highest accepted fixed price…") and `MAX_FIXED_PRICE_SAT` has none. The text also still says "per VEY" in the XMR build.
- Stale VEY text in the XMR build: `swap-feed/src/rate.rs:15,193,231` ("BTC per 1 VEY"), and `wallets.rs` comments that name VEY or Carrot (shared code, acceptable).
- `swap-fs/src/lib.rs:28-29`: `filter_map(|e| e.ok())` treats an unreadable entry as absent. That is fail-open, but only for a directory the user cannot read anyway. Negligible.

---

## Attack-mode reachability (N3 context)

- `monero-sys/src/lib.rs:1082-1090` is gated by `cfg!(all(debug_assertions, feature = "cairnport-attack-tests"))`, a compile-time constant, **and** by `CAIRNPORT_SWAP_REGTEST=1` and `CAIRNPORT_ATTACK=time_lock`.
  - The feature is off by default (`monero-sys/Cargo.toml:6-8`), and `[profile.release]` (`Cargo.toml:128-130`) does not enable debug-assertions. In a normal `--release` build the branch is constant-false and compiled out.
  - Turning the feature on through `swap` / `swap-asb` in release hits `compile_error!` (`swap/src/attack_tests.rs:8-9`).
  - **Safely unreachable in release.**
- Hardening, optional and unchanged from S5-I2:
  - monero-sys has no `compile_error!` of its own.
  - Unlike `test_regtest`, this branch does not require `regtest_verified` (daemon `nettype == fakechain`). A debug build with the feature and both variables set against a real network would time-lock the *seller's own* coins. That cannot harm a buyer.
- The patched wallet-rpc for testing (`xmr/monero-attack`) is outside both repositories. Make sure the release / packaging scripts can never pick it up through `CAIRNPORT_XMR_WALLET_RPC`. The mainnet SHA-256 pin already enforces this when it is set.

## Summary of required fixes
1. **S6-1 (MEDIUM):** add a hash-bound daemon `unlock_time` check (monero-oxide `pruned_transaction`) to `verify_transfer`, alongside the wallet check, with a unit test. Correct the code comment.
2. S6-2 (LOW): unit tests for the `timelocked` rule.
3. S6-4 (LOW, before any macOS port): keep `config.toml` from tripping the marker check.
