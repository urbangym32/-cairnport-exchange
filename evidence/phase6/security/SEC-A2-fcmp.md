# SEC-A2: FCMP++ payout, share announcements and Veylorah wallet changes (AppSec review)

- **Scope:**
  - Haveno `/home/claude/up/haveno`, commits 37-43 (`e0438a8`..`67b8e81`; patches/haveno 0037-0043).
  - monero-java patches 0003 and 0004.
  - Veylorah wallet `/home/claude/veylorahlab` (branch cairnport-haveno-fcmp), `806e8a8..22bc237` (`05a845c`..`22bc237`).
- **Context read:** PHASE5-FCMP-PAYOUT-DESIGN.md, PHASE5-RESULTS.md, reviews 3, 4 and 5 in `/mnt/project-files/phase5/reviews/`. I also read the upstream wallet code these patches depend on: `import_multisig`, `multisig_fcmp.cpp` and the Rust `msig.rs` key conversion and signing.
- **Method:** read-only source review. Nothing was built, run, fetched or changed. No testnet process was touched.

## Summary

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 1 |
| Medium | 1 |
| Low | 4 |

| ID | Sev | Area | Title |
|---|---|---|---|
| H-1 | High | wallet import_multisig + Haveno 0042/0043 | One trader can make the escrow unsignable for the other two parties by announcing false FROST share keys. The wallet accepts them, and a later announcement replaces an earlier valid one. |
| M-1 | Medium | Haveno 0037/0039 (dispute completion) | The dispute loser can burn each arbitrator proposal nonce with a co-signature carrying a bad share. Nobody is blamed, and after 5 renewals the arbitrator stops proposing. The dispute payout then stalls until a restart. |
| L-1 | Low | Haveno 0037 | The FCMP++ payout fee is bounded only by "≥ half the estimate for weight 3000" and the 0.05 VEY cap. A proposer can raise it, and each side pays half. |
| L-2 | Low | review 3 M-1, re-assessed | The 2-output provable self-payment change leak is **not reachable** in current Haveno flows, because the penalty fee is always > 0. It is still latent in the wallet. |
| L-3 | Low | Haveno tests | Haveno still has no tests for peer complete sets, kept co-signatures or share relay. Only the string classifier is tested (review 4 M-3, Haveno half). |
| L-4 | Low | Haveno 0043 | The stored first share announcement is re-imported only while the peer has sent no post-deposit export. A later bad export therefore always wins (this is the H-1 amplifier). |

No finding lets a single peer or the arbitrator get a payout signed with destinations or amounts other than those agreed. I found no nonce reuse. The forged-complete-set issues from reviews 3 and 4 are fixed correctly (see "Checked and fine").

---

## High

### H-1: A trader can make the escrow unsignable for the honest pair with a false share announcement

**Where:**
- Wallet (upstream code, reached by every Haveno multisig import):
  - `src/wallet/wallet2.cpp:15687-15694`: the announcement is parsed, `ann.signer == signer` is checked, then `verify_share_announcement`.
  - `src/wallet/wallet2.cpp:15726-15733`: an announcement **replaces** any earlier one from the same signer (`erase` + `push_back`).
  - `src/multisig/multisig_fcmp.cpp:86-116` `verify_share_announcement`: checks only a proof of knowledge per share key, main subgroup, no duplicates. Nothing ties the keys to the signer's actual replicated multisig key shares.
  - `src/multisig/multisig_fcmp.cpp:141-158` `derive_threshold_keys`: every signer's announcement is required, and all announced keys feed the holder masks.
  - `src/fcmp_pp/fcmp_pp_rust/src/msig.rs:150-175` `keys_from_replicated`: requires exactly C(n, t-1) share keys, each held by n-t+1 signers, summing to the group key. Otherwise `E_SHARE_SET` / `E_GROUP_KEY`.
- Haveno:
  - `ArbitratorProcessDepositRequest.java:121-130`: imports the trader's share and stores it.
  - `ProcessDepositResponse.java:72-81` and `CairnportFcmpShares.java:58-70`: import and re-import.
  - `Trade.java:4528` (`importStored`), then the normal `updatedMultisigHex` import, which runs after it and overrides it.
  - The class comment `CairnportFcmpShares.java:21-23` says "so a relayed announcement cannot be forged". That is true for relays. It does not hold for a signer lying about its own shares.

**Scenario (malicious seller A; arbitrator C and buyer B honest; 2-of-3 replicated keys k_AB, k_AC, k_BC):**
1. A runs a modified wallet-rpc. Its multisig export carries a valid header and a valid participant signature by A's multisig identity key, but its share announcement lists random keys S'_1, S'_2 with valid Schnorr proofs of knowledge, instead of S_AB = k_AB·G and S_AC = k_AC·G.
2. B and C import it, either as the 0042 `DepositRequest` share or later as A's `updatedMultisigHex`, for example after the trade turns against A. `import_multisig` accepts it, because:
   - the signer is a member;
   - the participant signature is valid;
   - each proof of knowledge verifies.

   It replaces any earlier genuine announcement from A.
3. Later, at payout, refund or dispute, B and C each run `fcmp_multisig_derive_keys`. The masks become S_AB:{B}, S_AC:{C}, S_BC:{B,C}, S'_1:{A}, S'_2:{A}. That is 5 keys instead of 3, with single-holder masks, so `keys_from_replicated` returns `E_SHARE_SET` and `transfer` / `sign_multisig` throw "FCMP++ multisig keys: threshold key conversion failed".
4. No pair can sign: not the honest buyer and arbitrator, and not a dispute payout or the trade-48 refund. Every honest wallet needs a valid announcement from **all** n signers. A can unlock at will by sending its genuine export, which gives it an extortion lever. `recover_trapped.py` fails the same way.

**Why current checks do not stop it:**
- The wallet verifies who sent the announcement, not whether its content is consistent with the shares. It never tries to derive keys at import time.
- Haveno never checks that keys derive before it publishes deposits:
  - the arbitrator relays deposits after importing both traders' shares;
  - traders never check after DepositResponse.

  So the escrow is funded first and found unsignable only at payout time.
- The latest import wins (wallet replacement, and L-4), so a genuine earlier announcement does not protect the trade.
- Under CLSAG this was not possible: the honest pair could sign with each other's info alone. FROST conversion needs all n, so this is a new veto power for every single participant. The arbitrator has the same power, but it is a required party anyway.
- The two honest parties together know k_AB, k_AC and k_BC, so the full spend key can be rebuilt off-protocol. No tool exists for that, and doing it reveals each party's keys to the other.

**Fix:**
1. **Wallet:**
   - In `import_multisig`, after the per-source checks, when announcements from all n signers are known (including the local one), run `derive_threshold_keys` on the candidate `updated_announcements`. Refuse the whole import if it fails, keeping the old state.
   - Once a derivation has succeeded, freeze the announcements: refuse a different announcement from the same signer. An honest signer's announcement is deterministic (`make_share_announcement` from `m_multisig_keys`), so this costs nothing.
   - Cheaper local check, as defence in depth: every share key the local signer holds that the kex marks as shared with `signer` must appear in `ann.share_pubkeys`.
2. **Haveno:**
   - Expose readiness through an RPC flag, or a describe or dry-run that calls `fcmp_multisig_derive_keys`.
   - The arbitrator refuses to relay deposits until its wallet derives keys from all three announcements.
   - Each trader checks the same after DepositResponse, before it counts its deposit as safe.
   - Treat a derivation failure as misbehaviour by the signer whose announcement was last replaced, and keep the first announcement that derived.
3. **Tests:** a unit test with a well-formed fake announcement from one signer. Both the import and the derivation must refuse it, and the other two must still sign.

---

## Medium

### M-1: The dispute loser can repeatedly burn the arbitrator's proposal nonce, and the renewal budget then runs out

**Where:**
- `TradeProtocol.java:174-220` `handle(PayoutPartialSignatureMessage)`: any trader is accepted as a dispute co-signer (`expectedSender`). On a misbehaviour error it logs, renews and acks false, but keeps no blame or blocklist.
- `Trade.java:1972-2043` `completeFcmpDisputePayout`: describe and `verifyDisputePayoutTx` check only the proposal inside the partial set, not the share. `completeFcmpSignature` (`Trade.java:2156-2169`) clears the live proposal before signing.
- Wallet `wallet2_fcmp_multisig.cpp:606-658`: the nonce is journaled and erased before computing. Lines 741-745: an invalid share gives "misbehaving signer", with the nonce already gone.
- `ArbitrationManager.java:672-690` `reproposeFcmpDisputePayout`: `count > MAX_ATTEMPTS` (5) per trade per process, then "not renewing ... again". The counter resets only on restart (`ArbitratorProtocol.onInitializeAfterMailboxMessages`).

**Scenario:**
1. The arbitrator rules for the buyer and sends `DisputeClosedMessage` with its FCMP++ proposal to both traders.
2. The losing seller runs `sign_multisig` on it, flips bytes in its own share in the partial set, and sends `PayoutPartialSignatureMessage{dispute=true, proposalHash=sha256(proposal)}` as fast as it can.
3. The arbitrator's checks pass:
   - the sender is a trader;
   - the proposal hash matches;
   - describe verifies the proposal;
   - the ruling matches;
   - the fee is within the cap.

   It completes, the wallet consumes the nonce and throws "misbehaving signer", and `onFcmpProposalLost` re-proposes.
4. The winner's honest co-signature of the old proposal now fails "different dispute payout proposal" and is nacked. The winner co-signs the new proposal, but the seller wins the race again.
5. After 5 renewals the arbitrator stops. Nothing completes until the arbitrator process restarts, and the seller can repeat the attack after each restart. No funds are lost, but the dispute payout can be held up for as long as the operator does not intervene.

**Why current checks do not stop it:** the wallet identifies the misbehaving signer, but Haveno only logs it (`TradeProtocol.java:195-197`). The design doc's "mark the counter-party" is not implemented. The renewal budget is shared between honest failures and attacker-caused ones.

**Fix:**
- When the wallet reports `misbehaving signer` and the blamed signer is the sender, record the sender as misbehaving for this trade:
  - ignore its further dispute co-signatures;
  - do not count that renewal against `MAX_ATTEMPTS`;
  - send the renewed proposal only to the other trader, or note in it that only the other trader's co-signature will be completed.
- Optionally, verify the co-signer's share before consuming the proposer nonce, if the Rust API can check a single share against its commitment. FROST shares are individually verifiable from the verification shares.
- Apply the same rule to the seller's normal-payout completion, where the co-signers are the buyer and the arbitrator.

---

## Low

### L-1: The FCMP++ payout fee has no relative upper bound
- **Where:**
  - `Trade.java:1872-1881` `verifyFcmpPayoutFee`: requires fee ≥ estimate(3000)/2;
  - `CairnportTradeSafety.java:87, 1172-1176`: cap `MAX_PAYOUT_FEE` = 50,000,000,000 atomic (0.05 VEY).
- **Scenario:** the seller (normal payout) or the arbitrator (dispute) proposes a fee anywhere up to the cap. The drill fee was about 0.036 VEY. Each side pays half (`getBuyerSellerPayoutTxFee`, or `txFeeSplit`). The CLSAG path compared the fee with an estimate from the tx weight, within a tolerance. The FCMP++ path cannot do that, because proposals report weight 0. The loss is bounded and goes to miners.
- **Fix:** also require fee ≤ k × estimate(`FCMP_PAYOUT_MAX_WEIGHT` for the actual input and output count), for example k = 2. Alternatively, have the wallet report the proposal's expected weight in describe (it can compute it from the proposal).

### L-2: Review 3 M-1 re-assessed: not reachable in current Haveno, latent in the wallet
- **Where:**
  - `XmrWalletService.java:1243-1248` sets `provableSelfPayments(true)` on every trade tx;
  - wallet `tx_builder.cpp:134-142` and `output_set_finalization.cpp:229-231` (`is_2out_normal`).
- **Re-assessment:**
  - The leak needs exactly one normal destination: the own return address plus a special change that shares D_e. Then d_e·K_v^return opens the change.
  - In Haveno, every reserve also pays the penalty fee to the burn address. `penaltyFee = 25 % × securityDeposit`, where `PENALTY_FEE_PCT` is enforced by the arbitrator (`OpenOfferManager.java:2112`) and the security deposit is at least 0.1 VEY (`Restrictions.java:32`). So a reserve always has two normal destinations and per-output D_e.
  - A buyer taker without a deposit makes no reserve (`TakerReserveTradeFunds.java:52`).
  - For deposits the flag has no effect.
- **Remaining risk:** any future single-destination use of the flag, through the RPC or a Haveno change, leaks the change to the holder of the tx key. The wallet still does not guard against it.
- **Fix:** in the wallet, refuse `provable_self_payments` or add a dummy output when the result would be the 2-out-normal layout. Keep the item open, but at Low.

### L-3: No Haveno tests for the security-relevant FCMP++ paths
- **Where:** the only test added in 0037-0043 is `core/src/test/java/haveno/core/trade/cairnport/CairnportFcmpTest.java`, which covers magic, hash and error strings.
- **Missing:**
  - a peer's complete set is not stored when its submit fails (review 4 M-2 / L-4 regression);
  - a kept co-signature is resent only for the same proposal hash;
  - an arbitrator does not co-sign a normal proposal during a dispute;
  - a share import failure is retried;
  - H-1 and M-1 cases.

  The wallet side has `tests/unit_tests/cairnport_fcmp_complete_set.cpp` (7 cases, good).
- **Fix:** add unit tests that mock the wallet. The `processPayoutTx` `!sign` branch and `handle(PayoutPartialSignatureMessage)` are pure decision logic around wallet calls.

### L-4: The stored announcement is re-imported only until the peer's post-deposit export arrives
- **Where:** `CairnportFcmpShares.java:64` (`if (peer.getUpdatedMultisigHex() != null ...) continue;`) and `Trade.java:4528`. `importStored` runs first, then the peer exports are imported and replace it.
- **Problem:** if the post-deposit export carries a different (bad) announcement, the genuine one from the DepositRequest is never restored. Alone this is a robustness issue. Combined with H-1 it means the attacker's latest export always wins.
- **Fix:** part of the H-1 fix. Keep the first announcement that derived keys, and in Haveno compare the announcement inside `updatedMultisigHex` with the stored one. Haveno cannot parse it, so this needs a wallet RPC, or the wallet freeze in H-1.

---

## Questions (not verified)

- **Q-1:** Does the Rust FROST `complete` check each share separately, so that "misbehaving signer" always blames the sender? Lines 741-745 suggest it does (`InvalidShare(p)`), but I did not trace `modular_frost`. M-1's blame-based fix depends on it.
- **Q-2:** `fcmpCompleteHash` (`Trade.java` near 1893-1904) now rethrows wallet errors that lack the "FCMP++ multisig" text, for example `multisig_import_needed` from `fcmp_multisig_verify_tx`. `SellerProtocol.onInitializeAfterMailboxMessages` → `hasUnpublishedCompleteFcmpPayout()` can then throw during initialisation while the payout is unpublished. I did not check whether the protocol recovers; it is liveness only.

---

## Checked and fine

**Destinations and amounts (no peer can get a different payout signed)**
- **Co-signer (buyer or arbitrator, normal payout):**
  - `describeAndVerifyNormalPayout` describes the exact hex it later signs. The wallet's `fcmp_multisig_verify_tx` rebuilds the inputs from its own scan, the key-image order, the outputs and the signable hash with its own view key, and checks balance and C~.
  - Haveno then checks exactly 2 recipients at the contract addresses, the amounts, unlock time 0, change only to the multisig primary address, and dust left ≤ max.
  - Self-send proposals appear in `finalized_destinations`, so a hidden self-send to a foreign spend key shows up as an extra recipient (refused) or as change at a wrong address (refused at `Trade.java:2405`).
- **Proposer (seller or arbitrator):** completes only with its own in-process nonce, which is keyed to the signable hash of its own proposal. Haveno re-verifies the partial against the contract or ruling, and the proposal hash must equal its stored proposal.
- **Trader co-signing a dispute payout:** verified against the ruling as before.
- **Arbitrator:** does not co-sign a normal proposal during a dispute (`ProcessPaymentReceivedMessage.java:102-110`, `Trade.java` `processPayoutTx`).

**Nonces**
- The proposer's raw seed is `OsRng` (`msig.rs` `preprocess`) and bound to the session. Pass 2 consumes it with journal-then-erase-then-compute. Haveno clears its live flag before completing, and restores it only on a parse error, which happens before the wallet touches the nonce.
- The co-signer keeps no nonce state. A re-run makes fresh nonces, and the kept co-signature is resent instead of re-signing.
- Wallet open, close and Windows backup clear the live flag. The idle close and the backup close are suppressed while a proposal is live.
- A restored wallet or Haveno backup cannot revive a nonce, because it exists only in process memory.

**Complete sets (reviews 3 H-1 and 4 M-1, M-2, L-1 to L-5)**
- `fcmp_multisig_verify_complete_tx` (`wallet2_fcmp_multisig.cpp:303-368`) checks:
  - the full proposal (`allow_spent` only here);
  - the signable hash of the final tx;
  - the key images in order;
  - the set's SA/L proofs;
  - the embedded re-randomized inputs, compared byte for byte (`FcmpInputCompressed` is a padding-free 128-byte POD, static-asserted);
  - pseudo-outs, through C~;
  - the embedded SA/L proofs.
- `fcmp_pp_parts_from_proof_v1` bounds-checks lengths and is wrapped in try/catch. BP+ and membership proofs are left to the daemon, and this is documented.
- Describe and submit share the verifier. `submit_multisig` separates "not enough signers" from "does not verify".
- Haveno never stores a peer's complete set before acceptance (`Trade.java:1704-1722`). `hasSignedPayoutTx` counts only LIVE or SETTLED SIGNED records. Transient refusals are no longer "illegal".

**Messages and shares**
- **`PayoutPartialSignatureMessage`:**
  - the sender is authenticated by signature key (`TradeProtocol.java:241-257`, `306-314`);
  - the role is gated by `expectedSender`;
  - the proposal is bound by sha256;
  - only length is logged.
- **Share relay:**
  - `DepositResponse` is accepted only from the arbitrator;
  - the wallet checks the account, membership, the participant signature over header, body and announcement, and `ann.signer == signer`;
  - a relayer cannot forge or swap another signer's announcement, only withhold it (see H-1 for the signer itself lying);
  - imports go one at a time, are persisted on `TradePeer`, and the export runs on the task thread.

**Spent-escrow waiver (0041/0043)**
- `anySpentOnChain` / `anyInPool` come from the daemon for the wallet's own escrow key images. Partial key images never look spent, so it fails closed.
- Signing paths still check `isMultisigImportNeeded` and the wallet's `multisig_import_needed`.

**Tx-key checks (wallet)**
- **Carrot:** D_e is bound to d_e and the stated address type, and the view tag and amount are opened with the bound s_sr. Received amounts have an overflow check. Keys are wiped with scope guards.
- **Legacy:** R-binding as in review 3 I-1, plus Carrot refusal in the unbound helpers.
- **Haveno's arbitrator:** reads the tx from its daemon after a no-relay submit (`XmrWalletService.java:1298-1353`), not from the peer's hex.

**RPC surface, process hardening and parsing**
- **New RPC surface:** only the optional `provable_self_payments` flag, reset by a scope guard, and `tx_hash` in describe. No new commands. Haveno's wallet-rpc login is passed through a config file, not argv.
- **wallet-rpc:** `prctl(PR_SET_DUMPABLE, 0)` at the start of `main` on Linux.
- **`portable_binary_iarchive`:** the signature length is checked against the expected constant before allocating (`05a845c`).
- **monero-java 0003/0004:** an empty `tx_hash` or a zero weight become null. `sign_multisig` `tx_hash_list` is filled only for completed sets (`wallet_rpc_server.cpp:4735-4737`), so a partial set is never taken for a complete one. A `carrot_v1` output target is parsed, and an unknown target throws instead of hitting a null pointer.

**Memory and logs**
- `fcmpPartialAttempts` and the static `IMPORTED` maps grow per trade. That is minor and not security-relevant.
- No view keys or shares are logged.
