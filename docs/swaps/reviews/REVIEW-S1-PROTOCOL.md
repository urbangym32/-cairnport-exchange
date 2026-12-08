# Review S1: protocol safety of the VEY port (BTC<->VEY atomic swap)

Scope: `git diff 93839a2 HEAD` in `/home/claude/swap/cps` (3 commits), compared with upstream `/home/claude/swap/eigen-src` and with Veylorah wallet/consensus code in `/home/claude/swap/vey-src`. I also ran a short check against the private test node using my own throwaway `veylorah-wallet-rpc` (in /tmp, since stopped and deleted). I did not touch the e2e processes.

## Summary verdict

**Not ready for real funds.** The core lock check is sound. Bob only proceeds if the named transaction has one output that pays exactly the agreed amount to the shared address. The output must be found by the view key and pass the commitment check. Bob also waits for 10 confirmations, counted the same way as upstream. Nonzero `unlock_time` is rejected by consensus from HF17, so dropping upstream's timelock filter is safe. Carrot ties each one-time key to the transaction's first key image, and wallet2 handles the burning bug, so duplicate-key tricks do not apply.

The port does introduce problems elsewhere:
- **Bob's VEY can be frozen after Alice takes the BTC.** The new sweep code breaks if the shared address holds any output besides the lock output, and either party can add one at no cost (F1).
- **Secret keys are exposed to the local machine.** Every wallet, including the ones holding the joint spend key, runs as an RPC server with no login. Crashed runs leave these servers running (F2).
- **The scripted buyer accepts whatever the named seller offers.** That includes the price and the refund policy (F3).

No path was found where Alice gets the BTC without the agreed VEY becoming spendable by Bob. Every High finding leaves funds frozen or exposes keys; none lets a counterparty take funds through the protocol.

## Findings

### F1. High: the redeem and refund sweeps break when the shared address has any other output
`monero-wallet/src/wallets.rs:531-584` (`try_construct_sweep`). Callers: `swap/src/protocol/bob/common.rs:180` (Bob's redeem, retried forever) and `swap/src/protocol/alice/swap.rs:1325` (Alice's refund).

**What goes wrong.** The sweep works in four steps:
1. It lists every available output of the lock transaction through `incoming_transfers`.
2. It calls `sweep_all`, which spends every unlocked, non-dust output the scratch wallet holds. The wallet is restored one block before the lock, so this includes outputs from other transactions.
3. It requires `parse_key_images(blob) == key_images` as an **ordered** `Vec` comparison.
4. It fails if `sweep_all` returns more than one transaction.

Upstream instead swept the single largest output of the lock transaction. Meanwhile `verify_transfer` (`:679`) accepts a lock transaction that contains *any* output of the right amount, so extra outputs pass verification.

**Attack (Alice freezes Bob's VEY at no cost).**
1. Alice's lock transaction pays `[shared address: agreed amount, shared address: 1 atomic unit]`.
2. Bob's check passes, Bob sends the encrypted signature, and Alice redeems the BTC.
3. In Bob's sweep, `incoming_transfers` lists 2 outputs. The Carrot `sweep_all` skips dust (`vey-src/src/wallet/tx_builder.cpp:1042`, `ignore_dust=true`), so the transaction spends 1 input.
4. The key images differ on every attempt, and `infallible_construct_xmr_redeem_transaction` loops forever.

Alice gains nothing directly, but Bob's VEY is stuck until he exports the keys (`monero-recovery`) and sweeps by hand. Other ways to trigger it:
- Two non-dust outputs to the shared address: Veylorah sorts inputs by key image, so the ordered comparison fails about half the time.
- After locking, either party sends a non-dust amount to the shared address.

Bob can do the same to Alice's refund.

**Fix.** Sweep exactly the verified output: use `sweep_single` with the key image of the lock output whose amount equals the agreed amount (the largest such output), and compare key images as sets. Optionally, make `verify_transfer` reject a lock transaction that pays the shared address more than once.

### F2. High: every wallet runs as an RPC server with no login, including the joint-key wallets; crashes leave them running
`monero-sys/src/lib.rs:345-361` (`--disable-rpc-login`), `:254-270` (cleanup only on `Drop`), `wallets.rs:250-257, 310-335`.

**What goes wrong.** The main wallet and every scratch wallet are `veylorah-wallet-rpc` processes on a 127.0.0.1 port with no login. Scratch wallets hold the joint spend key `s_a+s_b` for redeem and refund. Any local process or user can call `query_key` (seed, spend key), `sweep_all` or `transfer`. epee checks neither Origin nor Content-Type, so a web page could also send text/plain POSTs and scan for the port. Upstream ran wallet2 inside the process, with no such endpoint.

The processes are killed only when the Rust handle is dropped. After `kill -9` or a panic-abort they are reparented to init and keep serving. In the running test environment I saw:
- two orphaned Alice scratch wallets of type **`spend`** (joint spend key loaded) under `.../alice/.../cairnport-scratch/`, parent pid 1, alive for 9+ minutes;
- three orphaned `view` scratch wallets for Bob;
- seven leftover scratch folders.

The reaper (`lib.rs:1243`) only finds processes through a pid file named after the wallet. Scratch folders have UUID names, so it never cleans them up.

**Fix.** Drop `--disable-rpc-login`. Start each process with a random 32-byte login, passed through `--rpc-login-file` or stdin (not argv, which other users can read in `/proc`), and send HTTP digest auth. Consider `--restricted-rpc` for view-only scratch wallets. Kill children if the parent dies (`prctl(PR_SET_PDEATHSIG)`). At startup, sweep `cairnport-scratch/`: kill the process in each pid file and delete the folder.

### F3. Medium: the scripted buyer (`buy-vey`) accepts any price and refund policy from the named seller
`swap/src/cli/api/tauri_bindings.rs:815-818`, `swap/src/cli/command.rs:85-128`.

**What goes wrong.** When the user has named a seller, `request_maker_selection` returns `true` for any quote from that seller. The `max_offer_difference_to_quote_percent: 1` check only compares the final offer with that *same* quote. Nothing limits the price, or the `anti_spam_deposit_ratio` that Bob forfeits on a refund. The ratio limit in `swap-env/src/config.rs:453` is a maker-side config check that a malicious maker can skip.

**Attack.**
1. The seller quotes 10x the expected price, or a 100% refund deposit.
2. The CLI swaps Bob's whole deposited BTC balance at that price.
3. Alternatively, the seller never locks VEY, and Bob's refund forfeits the deposit.

**Fix.** Add `--max-price` (BTC per VEY) and `--max-refund-deposit` (default 0). Refuse quotes above them, and print the accepted price and ratio before locking BTC.

### F4. Medium: `scan_tx` runs on a wallet that has not synced; correctness depends on a startup race
`wallets.rs:542` (sweep), `:641` (`received_amounts` → `verify_transfer`, `largest_received_utxo`).

**What goes wrong.** A newly restored wallet has synced height 1. Veylorah's `scan_tx` refuses a mined transaction above the synced height (`vey-src/src/wallet/wallet2.cpp:2496`, `wont_scan_future_tx`). The port calls `scan_tx` before `refresh` and turns off auto-refresh. It works only because the new wallet-rpc's first idle tick, within 200 ms of start, refreshes the wallet before the disable takes effect.

I measured it on the test node, scanning a transaction at height 1170 with a wallet restored at 1169:
- 6/6 successes with a fresh process each time, which is how the port runs it;
- 0/12 when the process had already been running for a while.

Any slowdown, such as a slow disk, a slow `generate_from_keys` or a changed wallet-rpc, makes:
- Bob's lock check fail on a mined lock (for example after a restart), so he retries until cancel and refunds, losing fees and any refund deposit;
- the redeem or refund sweep fail every time.

**Fix.** Call `refresh` before `scan_tx`, or restore at the lock height and refresh. Test with an already-running process.

### F5. Medium: the lock search matches per-address totals and returns the first match
`wallets.rs:728-760`. Called by `swap/src/protocol/bob/swap.rs:71` (after Alice redeems, with no check afterwards) and by `common.rs:253`.

**What goes wrong.** Upstream matched a **single output** equal to the amount. The port compares `t["amount"]`, which is the *sum* of outputs to one subaddress in one transaction, ignores `amounts`, includes pool entries, and returns the first hit.

On the post-redeem path (`check_for_tx_redeem_and_xmr_lock`), Bob sweeps whatever transaction this returns. Alice can place a decoy first: two outputs summing to the amount, one of them dust. Bob's sweep then fails as in F1, even though the real lock exists. On the BtcLocked path a follow-up `verify_transfer` catches it, so it is only a liveness issue there.

**Fix.** Match on individual `amounts`, and only on confirmed `in` entries. Run `verify_transfer` on the result. Prefer the transaction from the stored transfer proof when one exists.

### F6. Medium: a receive pool with several addresses is accepted at the start but rejected at redeem
`wallets.rs:490-503` (`bail!("VEY swaps sweep to exactly one address")`), used from `common.rs:166-186`.

**What goes wrong.** `BuyXmrArgs.monero_receive_pool` (GUI/API) may still list several addresses or percentages, as upstream allows. The VEY backend only refuses this when building the redeem, which is after Bob's encrypted signature has let Alice take the BTC. The redeem then fails forever.

**Fix.** Reject pools with more than one entry at swap start (in `buy_xmr` and the API), before any BTC is locked.

### F7. Low: joint spend keys are written to disk with an empty password and left behind on cancellation
`wallets.rs:310-335, 338-371`, `lib.rs:539-545, 664`.

**What goes wrong.** Scratch wallets and the persistent `swap_{id}_spendable` wallet are created with an empty password. Cleanup (`ScratchWallet::finish`) runs only if the future finishes. Futures dropped by `select!` or a timeout skip it: this happens normally for `wait_for_incoming_transfer` whenever the transfer proof arrives first, and on crashes. The swap database already stores `s_a`/`s_b`, so the extra exposure is moderate, but these files are not covered by any backup or erase story.

**Fix.** Use a random per-process password. Use a `Drop` guard that deletes the folder. Clean `cairnport-scratch/` at startup.

### F8. Low: a multi-destination `transfer` reports failure after the funds were already sent
`monero-sys/src/lib.rs:826-834`.

**What goes wrong.** `ensure!(destinations.len() == 1)` runs *after* `transfer` with `do_not_relay = !relay`. With `relay = true`, the transaction is already broadcast when the error is returned, so a caller that retries pays twice. The lock path uses `relay = false`, so it is safe.

**Fix.** Check the number of destinations before the RPC call.

### F9. Low: stored signed transactions can become invalid after a deep reorg
`SignedTx` (`monero-oxide-ext/src/lib.rs:566-620`).

**What goes wrong.** Each FCMP++ transaction commits to the tree root at `reference_block` (`vey-src/src/cryptonote_core/blockchain.cpp:95-122`). The engine saves the redeem and refund transactions and republishes them forever. A reorg deeper than the reference block (about 10 blocks) invalidates them permanently, and there is no rebuild path for Bob's redeem or Alice's refund. Upstream CLSAG transactions did not have this property.

**Fix.** If republishing fails and the lock output is still unspent, rebuild the sweep.

### F10. Info and checked items
- **Double-spend check** (`wallets.rs:427-457`): sound and conservative. It returns "yes" only if the transaction is absent from the daemon, an input key image is spent on chain, and that state has held for N *more* blocks. It blocks the caller for N block times (about 20-30 min), and it ignores `restore_height`.
- **Confirmation count** (`tx_presence`): `height - block_height` equals upstream's `top - bh + 1`. Correct.
- **tx_key in the transfer proof**: ignored by Bob, as upstream does. The `monero-sys` header says the lock proof "depends on" a patched `check_tx_key`. That is wrong: the proof never calls it. Keys are also truncated with `get(..64)`.
- **`parse_key_images` / `SignedTx::read`**: they only process the node's own transactions, never data from the counterparty. `read` does not check `hash` against `blob`; keep it that way only for the local database.
- **Hermes**: if a non-port seller funds a Hermes output, Bob retries `construct_data_tx` forever in `EncSigReadyToBeSent`. This is harmless because the redeem and cancel branches still run. Force `hermes_funding_sufficient()` to false.
- **Fixed price** (`swap-feed/src/rate.rs:215`): one constant `Rate` is used for both the quote and the execution, with 1e12 units (VEY `COIN` = 1e12). The maker cannot quote one price and execute at another, beyond Bob's 1% check.
- **Address prefixes**: mainnet 124/125/126 and testnet 121/122/123 match `cryptonote_config.h`. Stagenet still uses Monero's bytes, and Veylorah uses the same values, but it is refused at runtime.
- **`CAIRNPORT_SWAP_REGTEST=1`**: turns "testnet" into regtest timelocks. Remove it from release builds, or reject it there.
