# REVIEW 9: security pass fixes (SEC-A1 to SEC-A4)

Independent review, 7 Dec 2026. Read-only: no repository file was changed, nothing was built or run against the testnet, and no outside host was contacted. Read: the four SEC-A reports, Veylorah `29ed003`, Haveno `47c4235` (verification-metadata ignored), and the uncommitted diff in `/home/claude/-cairnport-exchange`. The only things executed were `sha256sum` on the installed wallet-rpc copies and `grep` over local logs.

## Summary

| Area | FIXED | PARTIAL | NOT FIXED |
|---|---|---|---|
| Wallet (SEC-A2 H-1, L-4) | 2 | 0 | 0 |
| Haveno, SEC-A1 | 7 (H1, M2, M3, M4, L7, L8, L9) | 2 (L5, L6) | 0 |
| Haveno, SEC-A2 | 0 | 2 (M-1, L-1) | 2 not attempted (L-2, L-3) |
| Haveno, SEC-A4 | 3 (M1, M2, L6) | 1 (L3) | 0 |
| Exchange repo, SEC-A3 / SEC-A4 | 6 (A3-2, 3, 4, 6, 8*, 9*) | 4 (A3-1, A3-5, A3-7 / A4-4, A4-5) | 0 |

\* not checked at runtime.

**New or residual issues:**
- **Medium:**
  - N1: the 720-block *minimum* reward can be pushed down by a single underclaimed coinbase. That freezes offers network-wide for a day and fixes huge requirements on trades that start in that window.
  - N2: the witness connection cap makes a slow-sender lockout cheap.
- **Low:** 7 items (N3 to N9).

An important correction to the brief: the logs show honest FCMP++ payout fees of **3.6e10 to 4.4e10** atomic, not 1.68e9. The 8x bound therefore never binds: the 0.05 VEY cap binds first, at about 3.5x. Honest payouts already sit at 72-88 % of that cap (N9).

---

## 1. Wallet, Veylorah `29ed003` (SEC-A2 H-1)

### Verdict: FIXED (L-4 is also closed by the freeze)

**Binomial count: correct for every supported t-of-n (2 ≤ t ≤ n ≤ 16).**
- In Monero kex, `m_multisig_privkeys` is one key per group of size m = n−t+1 that contains the local signer. See `multisig_account_kex_impl.cpp:796-822`: "shared secrets between each group of N - M + 1 signers". For N-of-N it is the single base key (`:741-745`).
- So each signer holds C(n−1, m−1) = C(n−1, n−t) keys, and any two signers share C(n−2, m−2) of them. With m = 1 (N-of-N) they share 0, which matches `per_pair = 0`.
- Aggregation coefficients are applied per key and do not change the count.
- This agrees with Rust `keys_from_replicated`, which expects C(n, t−1) keys with n−t+1 holders each.
- `binomial()` computes exact intermediate values and cannot overflow at n ≤ 16.

**Can the freeze lock in a bad set? No, for one malicious signer.**
- The freeze only applies when the *stored* complete set passes `fcmp_multisig_derive_keys`. That includes the share-set mask check, the group-key sum, own-shares and the t/n/group check.
- A signer can only attach a proof of knowledge to keys it knows. Every share it holds is also held by m−1 other signers.
- So a random key, or a dropped real share, leaves a single-holder mask at every honest verifier, and the derivation fails.
- In 2-of-3, the proof of knowledge plus the per-peer count check alone pin the announcement to exactly {S_AB, S_AC}.
- Colluding t−1 signers could swap shares that they hold jointly. That is outside the threat model.

**Can an honest flow be refused?**
- **Re-exports:** no. `make_share_announcement` iterates `m_multisig_keys` in its stored order, so the keys are identical and only the proofs change (unit test `reexport_keeps_the_share_keys_but_not_the_proofs`).
- **Haveno importing one peer at a time:** no for the normal order. An incomplete set is not derived, and the set is derived when the third announcement completes it.
- **Pre-fix wallets:** a stored set that derives becomes frozen, and honest flows are unaffected. A stored set that does not derive (only possible if the attack already happened before the fix) now refuses *every* import that keeps the set complete, including the honest co-signer's output info. The escrow was already unsignable in that case, so this changes nothing in practice.
- **Ordering:** yes, see N3. If a locally plausible false announcement is stored first, the honest announcement that completes the set is the one refused.

**Haveno side.** No separate readiness check was added, but `ArbitratorProcessDepositRequest` imports each trader's announcement through `importOne`, and that throws. The second import completes the set at the arbitrator (local + maker + taker = 3), so the arbitrator refuses before relaying. Traders then receive announcements that the arbitrator has already validated. This closes the pre-relay part of H-1. Traders still do not check after DepositResponse (`importStored` only logs), so a lying arbitrator is not caught. The arbitrator is a required party anyway.

**Tests.** The new unit tests cover only the pure helpers. Nothing exercises `import_multisig` itself: the freeze, the derive-before-store step, or ordering.

---

## 2. Haveno `47c4235`

| Finding | Verdict | Reason |
|---|---|---|
| A1 H1 coinbase reward | FIXED, but see N1 | The minimum `reward` over blocks [tip−719, tip] defeats fee inflation. 720 headers is under the restricted 1000 limit. Cached per tip height. Early chain: `start = max(1, …)`, rewards ≤ 0 are skipped, and an empty window throws (fail closed). Held under the class lock during the RPC: callers serialise, but I found no lock cycle. The requirement is still computed from wallet-observed amounts, not contract terms (minor). |
| A1 M2 stale wallet watch | FIXED | `updateCairnportWatch` takes height and confirmations from `monerod.getTx`. The daemon check requires `tx.getHeight() == recordedHeight` as well as the block hash. |
| A1 M3 id traversal | FIXED | `[A-Za-z0-9][A-Za-z0-9-]{0,99}` is enforced in the offer book, SignOfferRequest (also id == payload id), InitTradeRequest and the guard constructor. Honest ids (`prefix-UUID-version`) pass. |
| A1 M4 closed trade releases inputs | FIXED | `isFinished` is false while recovery is not FINAL or TRAPPED, so the trade stays initialised and `step()` keeps running. Closed trades add their reserve key images unless `excludesReservation`. Failed (not closed) trades are not covered, which matches the finding. Side effect: N5. |
| A1 L5 dispute path marks every record | PARTIAL | Records are now matched by hash, and the dispute path passes its hash. Permanent rejection is still decided from error text, which was the main point of L5. |
| A1 L6 daemon check fails open | PARTIAL | `checkCairnportCanSign` now refuses when the daemon check fails. `isCairnportBlockingSettlement()` (the buyer's payment-sent confirm, which is the finding's scenario) still calls the fail-open `checkCairnportDepositsOnDaemon()`. No new deadlock: the check runs under trade lock and walletLock, and only takes the per-trade safety monitor, in the same order as before. It adds about 3 RPCs per deposit to every sign. |
| A1 L7 rescan drops freezes | FIXED | `fixReservedOutputs` runs after the rescan and after the reopen. If `forceRestartMainWallet` leaves the wallet null, the second call throws into the existing catch, and the log line then says "rescan failed" even though it succeeded (cosmetic). |
| A1 L8 unsynced daemon | FIXED | `isSyncedWithinTolerance` is required. The suggested second source is not added. |
| A1 L9 foreign spend loops | FIXED | A CONFIRMED foreign spend leads to OPERATOR_REVIEW. TX_POOL still throws and retries, which is fine. |
| A2 H-1 | FIXED (wallet) | See section 1. The bins pin is updated. The installed wallet-rpc hashes to `88701f68…`, which matches `PINNED_RPC_SHA256` and `setup5.py`. |
| A2 M-1 nonce burning | PARTIAL | Blame only fires on `CairnportFcmp.isMisbehaviour` strings. A loser who removes its share from the partial (sends only its preprocess) passes pass-1 validation (`plan.complete = H.size()+1==t` is false). The arbitrator's nonce is then consumed (`wallet2_fcmp_multisig.cpp:605-660`), and `completeFcmpDisputePayout` throws "did not produce a complete transaction" (`Trade.java:2040`). That is not misbehaviour, so the sender is not blamed and the renewal is counted. Five repeats exhaust `MAX_ATTEMPTS` as before. Fix: blame the sender for any failure after nonce consumption, or check `share_signers` contains the sender before calling `sign_multisig`. There are no tests. Also N4. |
| A2 L-1 fee upper bound | PARTIAL (in effect a no-op) | The estimate is fee-per-byte × 3000. Logged fee-per-byte is 4.7-4.9e6, so the estimate is about 1.41e10, and 8x is about 1.13e11. That is above `MAX_PAYOUT_FEE` (5e10), so the absolute cap still binds, at about 3.5x. It cannot refuse an honest payout that the cap accepts. Logged honest payout: 4.378e10 = 3.11x (`… is 3.11x the estimate 14100000000`); evidence fee 3.5955e10 = 2.55x. A proposer can still inflate to the cap. A factor of about 4 would bite, but see N9. |
| A2 L-4 | FIXED | Closed by the wallet freeze: after derivation, a later bad export is refused, and the per-peer fallback imports the honest peer. |
| A2 L-2, L-3 | not attempted | No tests for M-1, M2, M4 or the fee bound (`CairnportSecurityPassTest` covers ids, https, settings, keys and confirmations only). |
| A4 M1 dev privilege key | FIXED | All four managers return `CairnportSettings.PRIVILEGE_PUB_KEYS` on VEY_TESTNET, before any `useDevPrivilegeKeys` branch. The private key is at `/home/claude/p5/secrets/…key` (0600, dir 0700), outside the repo. The `docs/PRIVILEGE-KEYS.md` that the code comment cites does not exist. |
| A4 M2 cap only on gRPC | FIXED | Checked in `OpenOfferManager.placeOffer` (error handler, return), `TradeManager.onTakeOffer` (inside the existing try), and the maker and arbitrator InitTradeRequest paths (nack). These throw where they did not before, but each sits in a handler that reports the error. They also enforce `checkWitnessPolicy`, including the new https rule, so a node with a non-loopback http witness and no `testHarness` now refuses every offer and take. That is intended, and the stacks pass the flag. These checks amplify N1. |
| A4 L3 settings loosening | PARTIAL | Range checks are added. Loosening is now gated by `-Dcairnport.testHarness=true`, but the finding's threat was injection of `-D` values through `JAVA_TOOL_OPTIONS`, a launcher `.cfg` or a profile, and that attacker can add this flag too. The same flag also turns off the witness https rule. Raw reads remain: `cairnport.maxConfirmations` (`CairnportTradeSafety.java:85`), `depositFeeOnTop`, `depositTopTierUnderLoad`, `cairnport.fcmp`, and test hooks (VEY_TESTNET + TESTNET daemon only). |
| A4 L6 daemon network | FIXED | A non-TESTNET daemon is refused in `XmrConnectionService`. |
| A4 Q1 desktop fee approval | FIXED (desktop no longer always refused) | Confirming in the UI auto-approves `configuredLimit`, so on the desktop approval is in effect off: the user never sees the deposit fee at take time. The maker approval has a 24 h TTL and is not renewable from the UI, so a desktop offer open longer than a day fails every take at the maker's deposit (`CairnportFeePolicy.getApproval` expires it). Low. |
| A3 L4 witness https | FIXED | Non-loopback http is refused unless `testHarness`. User-info is refused, and the host is compared exactly. |

---

## 3. Exchange repo (uncommitted)

| Finding | Verdict | Reason |
|---|---|---|
| A3-1 witness DoS | PARTIAL | Fixed: negative or missing length, the read before authentication, unbounded memory, and unbounded threads. Remaining: see N2. |
| A3-2 wallet-rpc binary | FIXED | SHA-256 pin, private copy in the 0700 workdir, `O_NOFOLLOW`, re-hash after writing. The pin matches the installed build. The pre-FCMP build `6a5c5eee…` is also accepted; that is harmless for FCMP++ escrows, which it cannot open. |
| A3-3 replay after restart | FIXED | Requests timed before `STARTED−1` are refused (see N8). |
| A3-4 file modes | FIXED for new files | `umask 077` with directories 0700. Existing records from older runs keep 0644/0755. |
| A3-5 symlinks, copies | PARTIAL | Fixed: the workdir `lstat`, the password file `O_NOFOLLOW` + `fstat` (owner and mode), and `--out` written 0600 `O_NOFOLLOW`. Not done: parent-directory checks, `dir_fd`-relative creation (later files are still opened by path), `O_EXCL`, and cleanup of the escrow wallet copy. |
| A3-6 doc | FIXED | |
| A3-7 / A4-4 API password | PARTIAL | Moved to `haveno.properties` (still the default `apitest`). The docker stack still binds `0.0.0.0`. `--useDevPrivilegeKeys` is removed. See N7. |
| A3-8 jar sums | FIXED | `sha256sum -c` in the Dockerfile. The base image is still a mutable tag, and there is no `--strict`. |
| A3-9 witness container | FIXED (not run) | `cap_drop ALL` + CHOWN/SETUID/SETGID, `no-new-privileges`, `read_only`. |
| A4-5 dependency rebuild | PARTIAL | The fallback is removed, and HEAD is asserted for 40-hex pins. jsonrpc4j is still fetched by the movable tag `1.6.0.bisq.1`, which the regex skips. The bitcoinj checksum was re-pinned to a non-identical rebuild of the same commit without a recorded cause, which is exactly the situation the finding warns about. |

---

## New and residual issues

### N1. Medium: one underclaimed coinbase sets the "conservative" reward for 720 blocks
**Where:**
- `CairnportTradeSafety.java:1135-1152` (`getConservativeBlockReward`, a minimum over 720 headers);
- consumers: `checkOfferWithinCap` (offer, take, maker and arbitrator) and `Trade.updateCairnportWatch` (`getOrSetRequiredConfirmations`).

**Background:** consensus allows a coinbase below base reward + fees (`blockchain.cpp:1566-1580`, `partial_block_reward`). The header `reward` is the sum of the outputs.

**Scenario:**
1. A miner (the same attacker model as H1) mines one block whose coinbase pays 1 atomic unit (plus that block's fees, which can be none).
2. For the next 720 blocks (about a day), `min` is about 1. Then `computeRequiredConfirmations` = 2·escrow/1, clamped to `Integer.MAX_VALUE`.
3. Every offer, take and InitTradeRequest on every node is refused as above the cap. That is a network-wide denial of service for one block's reward.
4. Any trade whose deposits are first seen in the window stores that requirement permanently (`getOrSetRequiredConfirmations` fixes it once). Its deposits never unlock or finalize, and the funds stay in escrow until someone steps in by hand.
5. Before the fix, an underclaimed tip affected only trades fixed during that one block.

**Fix:**
- Use a robust statistic, such as the median or a low percentile of the window, with the minimum clamped to at least half the median.
- Or compute the base reward from the emission formula.
- Never store a requirement above the cap. Fail the trade before relay instead.

### N2. Medium (residual of A3-1): the 64-slot cap can be held by slow senders
**Where:** `tools/witness/witness.py:100` (`timeout = 10` is a per-recv socket timeout, not a request deadline), `:175` (`rfile.read(n)`), `:205-223`.

**Scenario:**
1. Header parsing and `rfile.read` reset the 10 s timer on every byte.
2. An attacker who knows a node name (for example `alice`) sends headers that pass `precheck`: a well-formed 32-hex nonce, a 64-hex MAC, the current time, and `Content-Length: 1000000`. It then sends one byte every 9 s. Even without a valid node name, it can trickle the request line or headers.
3. 64 such connections hold every slot. Further connections are closed at once (`shutdown_request`), so every node's witness call fails. Signing, offers and takes refuse on every node using the witness, until the attacker stops.
4. The cost is 64 idle TCP connections. The new test checks a stalled connection and a burst, not a slow sender.

**Fix:**
- Put an absolute deadline per request (for example 15 s for headers and body).
- Cap connections per source IP.
- Front the witness with a TLS proxy that has request timeouts, as SEC-A3 suggested.

### N3. Low: a plausible false announcement stored first gets the honest one refused and blamed
**Where:** `wallet2.cpp:15761-15777` (derive only when the set is complete, so the *last* importer fails) and `ArbitratorProcessDepositRequest.java:126-131`.

**Scenario:**
1. Malicious maker A sends its DepositRequest first, carrying {S_AC, random}. That passes C's local check (one key in common).
2. The set is incomplete, so C stores it.
3. Taker B's honest DepositRequest then completes the set, the derivation fails, and `importOne` throws "FCMP++ share announcements do not derive the threshold keys" while processing **B's** request.
4. The trade fails before relay, so no funds are at risk. But the log and nack point at B, which can mislead an arbitrator deciding a penalty (reserve tx) by hand.
5. The arbitrator's wallet also keeps A's bad announcement (harmless once the trade is dead).

**Fix:** when the completing import fails the derivation, report every announcement whose per-key holder count is wrong. Alternatively, in Haveno, re-run the derivation after each `importOne` and blame the signer whose keys hold the single-holder masks.

### N4. Low: M-1 blames the sender for errors that the proposer's own state can cause
**Where:** `TradeProtocol.java:202-207`, `CairnportFcmp.isMisbehaviour`.

**Problem:**
- "does not match the local view" (`wallet2_fcmp_multisig.cpp:233`) and "do not balance" (`:270`) are computed from the **proposer's** transfers.
- Haveno has already checked that the proposal hash equals its own stored proposal. So, at completion, these errors arise only if the proposer's wallet view changed after it proposed, for example a rescan or re-import.
- "Failed to parse multisig tx data" leaves the proposal live, but still blacklists the sender.

**Scenario:**
1. The arbitrator's trade wallet view changes between proposal and completion.
2. The winner's honest co-signature is refused with "does not match the local view".
3. The winner is added to `fcmpMisbehavingSigners` for the life of the process.
4. Only the loser's co-signature can now complete, so the dispute payout stalls until a restart.

**Fix:**
- Blame only when the wallet error names the misbehaving signer and that signer is the sender (the `(misbehaving signer: <key>)` suffix).
- Treat the local-view and balance errors as proposer-side and renew without blame.

### N5. Low: an unreadable recovery file keeps every completed trade alive and reserves its inputs
**Where:** `CairnportDepositRecovery.java:318-327` (unreadable counts as unfinished), `Trade.java:906`, `XmrWalletService.java:992-997`.

**Scenario:**
1. `cairnport-deposit-recovery.properties` is corrupt or unreadable.
2. Every non-arbitrator closed trade is then "unfinished". At each startup all of them initialise, open their wallets and poll forever.
3. Every closed trade's reserve key images are re-frozen.

This fails closed, but on a node with history it is a large and unbounded cost. A record-level unknown should apply only to trades that ever had a record.

**Fix:** fail closed only for trades named in a recovery index or marked on the trade itself, and surface the corrupt file as an operator error.

### N6. Low: the L6 refusal does not cover the buyer's confirm
**Where:** `Trade.java:4727-4731`.

`isCairnportBlockingSettlement` still uses the fail-open variant. Use `checkCairnportDepositsOnDaemonOk()` and return true (blocking) when it fails.

### N7. Low: the harness writes the API password into a file whose old mode is kept
**Where:** `tests/phase5/stack.sh:38`, `docker/haveno-stack.sh:18`.

**Problem:**
- `( umask 077; printf … > haveno.properties )` sets the mode only when the file is created. An existing 0644 `haveno.properties` (for example one an operator copied in) keeps 0644 and now holds the password.
- The redirect also replaces any other settings in that file on every start.
- The password still defaults to `apitest`, and docker still binds `0.0.0.0`.

**Fix:** write a temporary file with mode 0600 and rename it over, and generate a random password per node.

### N8. Low: the witness start-time rule refuses honest nodes whose clock lags
**Where:** `witness.py:130`, `:151`.

After a witness restart, a node whose clock is d seconds behind is refused for d seconds (up to 300). The refusal is unauthenticated, so the client reports "not the witness holding this node's key" and refuses to sign. This is transient and fails closed. Document it, or allow a few seconds of skew.

### N9. Low (pre-existing, now visible): honest FCMP++ payout fees are close to the absolute cap
**Where:** `CairnportTradeSafety.java:87` (5e10), `Trade.java:1874-1891`.

**Problem:**
- Logged honest fees are 3.6e10 to 4.4e10, which is 72-88 % of `MAX_PAYOUT_FEE`.
- A payout with more inputs, or proposed at a higher default priority tier under backlog (tiers are about 4x apart), exceeds 5e10. Every co-signer would then refuse it with no 8x involvement.
- The brief's "about 1.68e9" does not match the logs, and `FCMP_PAYOUT_MIN_WEIGHT = 3000` is about a third of the real payout weight.

**Fix:**
- Derive both bounds from the real weight, using a weight figure from describe.
- Make the cap relative to that estimate, for example 4x at the proposer's tier.

### Other notes
- `docs/PRIVILEGE-KEYS.md` is cited in `CairnportSettings.java:39` but is missing.
- `setup5.py` now unregisters the arbitrator before registering it. If the key file is missing (`DEV_PRIV_KEY = None`), the test network is left with no arbitrator. This affects only the test.
- Not verified: the `read_only` witness container at runtime; that `isSyncedWithinTolerance` uses a peer-derived target height on a lagging node; and the wallet unit tests (not built).
