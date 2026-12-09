# REVIEW-P2: Portwallet P1 fixes, quote cache TTL, CPFP port

Reviewer: independent security review (read-only).
Repo: /home/claude/pw/cps.
Commits reviewed:
- fbe1408 (HEAD~2): Portwallet review P1 fixes
- e11416c (HEAD~1): asb quote cache TTL, cherry-picked
- 32f7662 (HEAD): CPFP fee estimation, port of eigenwallet PR #977

Upstream comparison: `git diff e30e8ac pr977 -- bitcoin-wallet/src/wallet.rs`.

## Verdict

**Not ready as is. No critical findings. Three medium findings.**

**HEAD~2 (P1 fixes).**
- What is fixed:
  - The Tor text is now accurate.
  - The first-run plain-HTTP warning is in place.
  - Explorer links are now https-only.
- The https / `--daemon-ssl` fix does not work:
  - With `--daemon-ssl enabled` and no CA or fingerprint, Veylorah's wallet2 refuses to open or create a wallet. Any https node now breaks the VEY wallet. This fails closed, so no funds are at risk, but the new warning text tells users to switch to https.
  - Even if the wallet did open, the GUI calls `set_daemon` at every start without `ssl_support`. That resets the connection to `autodetect`, which can fall back to plain HTTP: the downgrade the fix was meant to prevent.
- The new remote-node warning can be bypassed with userinfo in the URL.
- The removed npm dependency is still in yarn.lock. That breaks `yarn install --immutable` in CI (not run).

**HEAD~1 (quote cache TTL).** Correct. Only informational notes.

**HEAD (CPFP port).**
- No deadlock.
- No arithmetic overflow or underflow.
- Fee caps hold, with one small exception (finding 5).
- Compared with upstream, the port improves two things: it uses the signed-weight estimate, and it no longer holds the wallet lock during the network fee lookup.
- The main problem is in upstream too. Sync fetches previous txouts, so BDK can compute the fee of transactions that third parties sent the user, and those count as "ancestors".
  - An attacker who sends the user a small output inside a large low-fee transaction makes the user's next send, sweep or swap lock pay up to min(20% of amount, 100,000 sat) extra.
  - This is griefing bounded by the caps. It is not unbounded loss.
- The commit message says "our own unconfirmed transactions", which understates this.

## Findings

### 1. MEDIUM: Any https VEY node now stops the wallet from opening (`--daemon-ssl enabled` without a CA or fingerprint)
- **Where:**
  - monero-sys/src/lib.rs:574-577
  - Veylorah source /home/claude/-cairnport-exchange/vendor/veylorah-core/src/wallet/wallet2.cpp:427-438 (same check in /home/claude/swap/vey-src/src/wallet/wallet2.cpp:762-767)
  - contrib/epee/src/net_ssl.cpp:443-458
- **Problem:**
  - wallet2 `make_basic` runs for every `open_wallet` and `create_wallet` in `--wallet-dir` mode, through `vm2 = *m_vm` at wallet_rpc_server.cpp:3729. It throws when SSL support is `enabled` and verification is not `none`, unless `has_strong_verification(host)` returns true.
  - `has_strong_verification` returns false for the default `system_ca`. It returns true only for user certificates or a user CA, or for a `.onion`/`.i2p` host.
  - Portwallet passes no `--daemon-ssl-ca-certificates`, no `--daemon-ssl-allowed-fingerprints` and no `--daemon-ssl-allow-any-cert`. So with an https node, wallet-rpc starts, but opening or creating the wallet fails with "Enabling --daemon-ssl requires ...".
  - HEAD~2 also made Settings accept https, and both new warnings say "Use ... an https:// node". A user who follows that advice is left with a VEY wallet that will not open.
  - This fails closed: no funds risk. But the claimed downgrade protection is not delivered, because https cannot be used at all.
  - Verified by reading the Veylorah source in the two trees above, not by running the bundled binary. **Unverified:** whether the pinned release binary was built from this source.
- **Fix:** pick one.
  - (a) Pass `--daemon-ssl-ca-certificates <system CA bundle path> --daemon-ssl-allow-chained` (verification becomes `user_ca`, which counts as strong).
  - (b) Ask the user for the node's certificate SHA-256 and pass `--daemon-ssl-allowed-fingerprints`.
  - Until one of these exists, reject `https://` in Settings and in first-run setup, and remove "or an https:// node" from both warnings.
  - Do not use `--daemon-ssl-allow-any-cert`: it is open to MITM.
  - Add a regtest or integration test that opens a wallet against an https node.

### 2. MEDIUM (latent): `set_daemon` at every start resets SSL to "autodetect", undoing `--daemon-ssl`
- **Where:**
  - src-gui/src/store/middleware/storeListener.ts:126-129 (calls `changeMoneroNode` when the VEY wallet becomes available, so on every launch)
  - storeListener.ts:218
  - swap/src/cli/api.rs:422-455
  - monero-wallet/src/wallets.rs:246-248
  - monero-sys/src/lib.rs:920-927 (`set_daemon` sends only `address` and `trusted:false`)
  - Veylorah wallet_rpc_server_commands_defs.h:2646 (`KV_SERIALIZE_OPT(ssl_support, "autodetect")`)
  - wallet_rpc_server.cpp:4747-4775
- **Problem:**
  - The `set_daemon` RPC rebuilds the wallet's SSL options from the request. If `ssl_support` is missing, it defaults to `autodetect`.
  - In autodetect, epee's net_helper.h:241-247 falls back to plain HTTP (`CONNECT_NO_SSL`) when the TLS handshake fails, which an on-path attacker can force.
  - So once finding 1 is fixed and an https wallet opens, the startup `set_daemon` call silently turns the downgrade protection off again.
  - It is latent today only because finding 1 stops an https wallet from opening.
  - The same applies to any later CA or fingerprint options: `set_daemon` would drop them as well.
- **Fix:** one of the following.
  - Send `ssl_support: "enabled" | "disabled"` from `daemon.ssl`, plus the same verification parameters (`ssl_ca_file` or `ssl_allowed_fingerprints`). Note that `set_daemon` has no `allow_chained` field, so option (a) of finding 1 cannot be repeated through it.
  - Or skip `set_daemon` when the node has not changed.
  - Or restart wallet-rpc with new flags instead of calling `set_daemon`.

### 3. MEDIUM: CPFP pays for third-party unconfirmed parents; an attacker can make each send or swap lock pay up to the fee cap
- **Where:**
  - bitcoin-wallet/src/wallet.rs:3324-3359 (`unconfirmed_ancestors`)
  - wallet.rs:2219-2247 (`fee_with_ancestors`)
  - wallet.rs:1304 and wallet.rs:657 (`client.sync(..., true)` and `full_scan(..., true)`: `fetch_prev_txouts = true`, see bdk_electrum-0.23.2 bdk_electrum_client.rs:103-119 and 183-202)
- **Problem:**
  - Because previous txouts are fetched, `wallet.calculate_fee(&tx)` succeeds for incoming transactions whose inputs are not ours. Any unconfirmed transaction that pays the wallet therefore counts as an ancestor, along with its unconfirmed parents (depth 1), when BDK knows their prevouts.
  - An attacker (or a careless exchange) can:
    - send a small output inside a large transaction at the relay minimum (for example 100 kvB at 1 sat/vB, or a 2-level chain);
    - when the user next sends, `required_child_fee` is target_rate x (child + ancestor weight) minus the ancestor fee;
    - so the fee is pushed up to `clamp_cpfp_fee`: min(20% of amount, 100,000 sat).
  - `max_giveable` drains every spendable UTXO, within `MAX_TX_LOCK_INPUTS` = 25 of the largest for a swap and all of them for a sweep. So the attacker output is picked up automatically in sweeps, and in swap locks whenever it is among the largest 25.
  - The surcharge comes off the swap amount (`amount = drain - fee`). Nothing tells the user apart from an info log line.
- **Does it exceed the caps?** No, apart from finding 5.
- **Can it break a swap?** Not through CPFP itself. The risk that already exists is that the lock transaction spends an unconfirmed output the attacker can RBF or double-spend, so `TxLock` never confirms.
  - Bob loses no BTC: no VEY is locked before `TxLock` confirms, and the double-spent output was never Bob's.
  - The swap stays stuck waiting for the lock, and the inputs are tied up until BDK drops the conflicted transaction.
  - CPFP makes this case more likely, because the commit actively supports locking on an unconfirmed deposit. It also makes it costlier: the user pays up to the cap for a package that may never confirm.
- **Upstream PR #977 has the same behaviour.** The commit message "spends outputs of our own unconfirmed transactions" is inaccurate: it covers any parent whose prevouts BDK knows.
- **Fix:**
  - Count only ancestors the wallet created: every input of the transaction is ours (`wallet.is_mine` on each prevout script, or `sent_and_received(tx).0` equal to the input total).
  - Alternatively, or in addition, bound the surcharge separately, for example ancestor vsize at most a few kvB, or surcharge at most k x child-only fee.
  - For swap locks, prefer confirmed UTXOs or our own change, or exclude unconfirmed foreign UTXOs from `max_giveable` and `TxLock::new`.
  - Show the CPFP surcharge in the GUI (send dialog and swap amount).

### 4. LOW: Remote-node warning can be bypassed with userinfo or a hostname prefix
- **Where:** src-gui/src/renderer/components/modal/context-error/VeyNodeSetup.tsx:25-32 (`needsRemoteNodeWarning`); `NODE_URL` at line 22; SettingsBox `isValidUrl` at line 206
- **Problem:**
  - The host is taken with `/^(https?):\/\/(\[[^\]]+\]|[^\s/:]+)/`, but Rust uses `Url::parse(...).host_str()` (monero-sys/src/lib.rs:110-115). They disagree on these URLs, which the frontend validators accept but which point at remote hosts:
    - `http://localhost:x@evil.example:48081`: the frontend reads host `localhost` and shows no warning; Rust connects to `evil.example`.
    - `http://127.0.0.1@evil.example:48081`: `/^127\./` matches, so no warning.
    - `http://127.0.0.1.nip.io:48081`: no warning.
  - This needs a user to paste a crafted URL (for example from a "use this node" guide). That is exactly the social-engineering case the warning exists for.
- **Fix:**
  - Parse with `new URL(url)` and use `.hostname`.
  - Reject URLs with `username` or `password`.
  - Match loopback as a complete IPv4 literal in 127.0.0.0/8, `[::1]` or `localhost`.
  - Optionally repeat the check in Rust (`change_monero_node` and `initialize_context`) and log a warning there.

### 5. LOW: `clamp_cpfp_fee` can exceed the 20% relative cap and is inconsistent with `estimate_fee`
- **Where:** bitcoin-wallet/src/wallet.rs:3376-3388, compared with `estimate_fee` at wallet.rs around lines 3450-3475
- **Problem:**
  - `estimate_fee` applies the relative cap and returns early, so it can return less than 1000 sat for small amounts.
  - `clamp_cpfp_fee` applies `min(relative)` first and then `max(MIN_ABSOLUTE_TX_FEE)`. So when ancestors exist and the amount is under 5000 sat, the fee is 1000 sat, which is more than 20% (up to about 180% at 547 sat).
  - The same send without ancestors pays the relative cap instead.
  - Upstream has the same ordering. The impact is tiny amounts only.
  - The unit test at wallet.rs:4423-4429 asserts this behaviour as intended.
- **Fix:** decide which bound wins and make both functions agree. The simplest option is to apply the 1000-sat floor before the relative cap, as `estimate_fee` effectively does, or to refuse the send.

### 6. LOW: Insufficient-funds branch of `max_giveable` ignores ancestors (diverges from upstream)
- **Where:** wallet.rs:2052-2131 (`ancestors` stays zero in the `CoinSelection` branch)
- **Problem:**
  - Upstream computes ancestors from the dummy PSBT in this branch too: the real UTXOs plus the fake deposit, which is skipped.
  - The port does not. So when the wallet holds only small unconfirmed UTXOs, the fee returned, and from it `min_deposit_until_swap_will_start` / `min_bitcoin_lock_tx_fee`, underestimates.
  - After the deposit, `max_giveable` is recomputed with ancestors, so this only affects the hint.
- **Fix:** call `unconfirmed_ancestors(&wallet, &psbt)` in this branch as well (the fake input's txid is unknown and is skipped).

### 7. LOW: The fee from `max_giveable` is priced for one input set; `TxLock::new` / `send_to_address` re-select coins later
- **Where:**
  - swap/src/cli/api/request.rs:1184-1188 (quote time)
  - swap-core/src/bitcoin/lock.rs:122-131 (`send_to_address(amount, spending_fee, change, MAX_TX_LOCK_INPUTS)`)
  - the Apollo path: lock.rs:140-150, wallet.rs:1859 (`send_to_address_with_apollo_output`) and wallet.rs:1983-2048
  - bitcoin-wallet/src/lib.rs:218-222 (withdraw sweep)
- **Checked:**
  - In the normal case (wallet unchanged) the amounts are consistent:
    - Plain swap: `amount + fee` equals the drain total, so the same inputs are selected and no change output is created.
    - Apollo: `amount + apollo + fee` equals the drain total, and the change weight is already priced in.
  - Fee caps are applied to the total drain, as before.
  - `withdraw` with an amount uses `send_to_address_dynamic_fee`, which now prices ancestors of the selected PSBT. Its coin selection is deterministic for the same wallet state, so this is consistent too.
- **Problem:**
  - Between the quote and the lock (seller selection can take up to 300 s), a new UTXO can arrive or a parent can confirm. Coin selection can then pick another set.
  - The absolute fee then carries a CPFP surcharge for parents that are no longer spent or are already confirmed (overpay up to the cap), or misses new ones (underpay).
  - This is the same pattern as the existing weight drift. CPFP makes the amounts larger.
- **Fix:**
  - Recompute `max_giveable` immediately before `TxLock::new`, or pin the selected outpoints from `max_giveable` (`add_utxos` plus `manually_selected_only`).
  - Optional: skip the surcharge for ancestors that already have another unconfirmed child of ours paying for them (double CPFP, see finding 9).

### 8. LOW: yarn.lock still contains `@tauri-apps/plugin-updater`; CI `yarn install --immutable` should fail
- **Where:** src-gui/package.json (dependency removed); src-gui/yarn.lock:1605-1607 and :6156 (still listed); .github/actions/setup-build-environment/action.yml:79 (`yarn install --immutable`)
- **Problem:**
  - This is a Yarn Berry lockfile (`__metadata: version: 8`). With `--immutable`, install fails when the lockfile would change.
  - **Unverified:** not run, because builds in this repo were out of scope.
- **Fix:** run `yarn install` and commit the updated yarn.lock.

### 9. INFO: CPFP correctness notes (checked)
- **Deadlock: none found.**
  - `self.wallet` is a tokio Mutex.
  - `estimate_fee_for_psbt` (wallet.rs:2203-2215) takes and releases the lock before `fee_with_ancestors`.
  - `send_to_address_dynamic_fee` (wallet.rs:1729-1748) releases the lock before calling it.
  - `max_giveable_with_optional_apollo` computes ancestors under its own lock and drops it explicitly before the fee lookup (wallet.rs:2035, 2135).
  - `combined_fee_rate` and `combined_min_relay_fee` (wallet.rs:1472-1620) use only the cached estimators, not the wallet lock.
  - `exclude_reserved_outpoints` uses a separate std Mutex (unchanged).
  - No caller holds `self.wallet` while calling `max_giveable*` or `estimate_fee_for_psbt` (the field is private).
  - Compared with upstream, the port takes the ancestor snapshot under the same lock as the dummy PSBT, which is a little more consistent. It also fixes the old behaviour of holding the wallet lock across a network fee fetch.
- **Overflow and underflow: none found.**
  - Ancestor fees use `checked_add(...).unwrap_or(MAX_MONEY)`.
  - The child fee uses `package_fee.checked_sub(ancestor_fee).unwrap_or(ZERO)`.
  - `checked_mul_by_weight` returns an error on overflow.
  - The relative cap uses `unwrap_or(MAX_ABSOLUTE_TX_FEE)` (upstream uses `expect`).
  - `Weight + Weight` (wallet.rs:3352, 2233) is unchecked, but it is bounded by real transaction weights (depth at most 1).
  - The hard cap of 100,000 sat always applies last.
- **Unknown or confirmed parents:**
  - Unknown, confirmed, or fee-uncomputable parents are skipped. With no ancestors, the path is the old `estimate_fee`, unchanged.
  - Ancestors that already overpay lower `required_child_fee`, but `max(child_only_fee, ...)` keeps the child at least at its own rate.
  - A parent that is confirmed on chain but not yet synced looks unconfirmed. The result is overpayment within the caps.
- **Traversal order:** the `seen` check runs before the depth check in LIFO order. A transaction reached first as a grandparent (depth 1) and later as a direct parent is not expanded to its own parents. This only undercounts (same in upstream).
- **Double CPFP:** each new child pays a parent's whole deficit again, even if an earlier child of ours already paid it.
- **Weight:** the port uses `estimated_signed_wallet_weight` (correct). Upstream used `unsigned_tx.weight()`, which underestimates.
- **Doc comment misplaced:** the new function was inserted between `estimate_fee`'s doc comment and `estimate_fee` (wallet.rs:3301-3324). `estimate_fee` lost its docs, and `unconfirmed_ancestors` now carries both texts. Move it above the doc block.
- **Tests:**
  - Upstream's integration tests (bitcoin-wallet/tests/cpfp.rs: direct parent, parent plus grandparent, great-grandparent ignored) were not ported. Only `clamp_cpfp_fee` and `cpfp_target_rate` have unit tests. `unconfirmed_ancestors` and `fee_with_ancestors` are untested.
  - The commit's claim of a regtest swap is **unverified** (not run).
  - Suggestion: port the three upstream tests, and add one where the parent is a third-party transaction (finding 3).

### 10. INFO: P1 items: status
- **P1-1 Tor claims: fixed for the Use Tor tooltip.**
  - The VEY Tor switch is hidden, but the component is kept (SettingsBox.tsx:787-810, still with the old tooltip text; dead code).
  - settingsSlice.ts:140 still has the comment "VEY wallet traffic goes through Tor by default" next to `enableMoneroTor: true`. It is dev-facing, but wrong.
  - Deferred as agreed: Electrum and VEY over Tor. The 2-minute status ping of all 10 default third-party Electrum servers (rpc.ts:243-260) remains.
  - The tooltip now tells users to "use servers ... you run yourself", but the defaults are public servers and nothing in the GUI says so. Consider saying that the default list is public servers.
- **P1-2 node handling: partly fixed.**
  - The first-run warning and confirmation work, apart from finding 4.
  - Settings shows only a caption, with no confirmation, and the value is saved as typed.
  - The first-run `accepted` checkbox is not reset when the URL changes to another remote host. Minor.
  - Explicit default ports are rejected by Rust: `https://host:443` and `http://host:80`. `Url::port()` returns `None` for the scheme's default port (monero-sys/src/lib.rs:115), but the frontend regexes accept these URLs. Use `port_or_known_default()`.
  - Not addressed: node URL credentials are logged (rpc.ts:230), and plain HTTP to remote hosts is still allowed after confirmation (a deliberate choice).
- **P1-6 explorer: fixed for scheme and `{txid}`** (brand.ts:19-24).
  - The regex allows userinfo (`https://x@host/...`). This is a build-time value, so it is fine.
  - Still open: the testnet flag is ignored (conversionUtils.ts:46-58, `_testnet`), so a testnet build with explorer templates links to the mainnet explorer.
- **P1-7 leftovers:**
  - `useMoneroRpcPool` is now forced false in Settings.
  - rpc.ts:251 still branches on the stored value. A stale `true` only skips VEY status checks, so this is harmless. The proper fix is a store migration.
  - The ASB default Electrum list (swap-env/src/defaults.rs:57) is unchanged.
  - Port 48081 is used everywhere now.
- **Deferred items (Electrum and VEY over Tor, macOS/Windows bundles, wallet-rpc pin):**
  - Handling is not misleading in the code changed here, except that the warnings recommend https (finding 1).
  - P1-4 (dmg/nsis targets still built) is still open in tauri.conf.json. It was not touched by this commit, so it was not re-checked in detail.

### 11. INFO: HEAD~1 quote cache TTL (e11416c)
- **What changed:** a straight cherry-pick. `QUOTE_CACHE_TTL` (120 s) became `maker.quote_cache_ttl_secs` (default 30 s, serde default, so old configs still load). It is wired through swap-asb, the orchestrator and the test harness.
- **Notes:**
  - There is no bound check. A value above about 1000 years makes moka panic at startup (moka `time_to_live` panics on such durations; **unverified** for the moka version in use). The setting is operator-only.
  - Errors are also cached for the TTL, which is now shorter. That is fine.
  - A shorter TTL means quotes, including reserve proofs, are recomputed more often. The cache key is `(min_buy, max_buy)`, not per peer, so the load stays bounded.
  - The edited comment ("wallet caches its fee estimate on its own") matches the cached fee estimators in bitcoin-wallet.
