# Review A7: Cairnport admin stage 3, A6 fixes (commit 36cc68ea5)

Scope:
- `a6-fixes.diff`, read against the full sources of `core/.../cairnport/admin/*`, `GrpcCairnportAdminService` and `AdminView`.
- Every `isRevoked` caller in core, daemon and desktop.

Tests:
- `haveno.core.cairnport.admin.*` gives 48 tests, 0 failures, 0 errors.
- I also wrote a temporary PoC test (A7PocTest, 5 cases). It confirmed N1-N4 and the mechanism behind N5. I deleted it afterwards and `git status` is clean.

## Verdict

**Reject again, but the remaining work is narrow.**

P1, P4, P5 (tiers), P8, P9, P12 (r ≥ n) and P14 (tiers) are fixed correctly. I found no new determinism or exception problems:
- The new revocation code uses a TreeMap per admin and a HashSet only for its size.
- Ties are broken by APPLY_ORDER.
- Every new parse was already validated at `fromProto`.
- The threshold floor cannot throw at startup.

Two owner requirements still fail:
- **N1.** A single stolen admin key can still change fees and switch pricing mode. It forks its own chain, which voids its earlier co-signatures. This hole was already in stage 3; A6 missed it.
- **N2.** A single stolen root key can still undo co-signed fees, raised tiers (fewer confirmations) and co-signed pauses. The P2 fix holds only while the root revokes one admin. It can simply publish one ROOT_REVOKE per co-signer.

N3 and N4 are weaker forms of the same suspension design problem.

---

## Status of the A6 findings

| A6 | Status | Notes |
|---|---|---|
| P1 first FIXED price single-admin | **Fixed** | `highRisk` uses `defaultMode()` = MARKET (`CairnportAdminState.java:445`). The test override needs both the static setter and `cairnport.unitTest`, so it cannot be reached in production. A first FIXED price now needs a co-signer. Later prices keep the 10× step anchor, because `recentFixedPrices` skips MARKET entries and keeps the last fixed price. |
| P2 one root undoes co-signed work | **Partly fixed** | A rollback with fewer than rootThreshold roots is now only a suspension, and the backing rule is fail-safe (a stolen root cannot force a stricter rollback than the honest roots named). But see N2 (several revocations from one root), N3 (back-dated suspension drops single-admin tier raises and cascades into honest admins' prices), N4 (a suspended key keeps its co-signing power) and N5 (backing by sequence number, not by chain). |
| P3 back-dated COSIGN revives a lapsed proposal | **Accepted** | The UI text now warns (`AdminView.java:657-660`). Note N4: a root suspension does not stop this either. Only a rollback by rootThreshold roots does. |
| P4 single RESUME ends another admin's pause | **Fixed** | `CairnportAdminState.java:463-467`. Ending another admin's pause now needs a co-signature, so the cooldown lockout sub-issue goes away. |
| P5 tier ratchet / 25% pause duty cycle | **Partly fixed** | Tiers are fixed: a single admin can set at most 12 for BTC and 30 for XMR, and once co-signed tiers exceed the cap every later change needs a co-signer (conservative). The pause duty cycle is unchanged. It is now acceptable because one root key can suspend the admin, which voids their single-signer pauses at once (`isVoided`). Call it accepted in the docs. |
| P6 cert swap by API caller | **Partly fixed** | Older certificates are refused. But see N6: a newer, unapproved or future-dated certificate can still be imported without the admin password for hardware keys. The new "older than the stored certificate" check then makes that swap permanent. |
| P7 hash-only signing, tool output | **Partly fixed / accepted** | `approve-cert` now prints the issue time and the issuing root. Showing only a hash on the device is accepted. See N10: on a network the tool does not know, `validate()` stops at the membership check, so the root-as-admin and root-signature checks never run in the tool. |
| P8 root key as admin key | **Fixed** | `CairnportAdminCert.java:116`. Nodes enforce it at `fromProto`. Tool caveat: N10. |
| P9 threshold drops to 1 | **Fixed** | `CairnportAdminRules.java:142-155`. Startup is safe: `Config.baseCurrencyNetwork()` is a static with default VEY_TESTNET and is wrapped in try/catch, so nothing throws. MAINNET, STAGENET and XMR_LOCAL have no root keys, so the threshold is 2 and no certificate can ever be approved. That fails closed, but local regtest admin flows stop working (dev note). VEY_TESTNET has 3 keys, so its threshold is 2. |
| P10 UI says pause holds releases | **Partly fixed** | Only the pause-section text changed. See N7: the pause confirmation dialog and two Javadocs still say "automatic releases". There is still no caller of `isPaused` or `getConfirmationTiers` outside the admin package in this tree. |
| P11 mixed versions / testnet upgrade | **Not addressed** | Still open. N8 adds to it. |
| P12 signature details | **Partly fixed** | `r ≥ n` is refused (`AdminCrypto.java:132`). recId ≥ 2 is harmless now that r < n. Still open: no network id in the signing domain (cross-network replay if a root key is ever reused) and no BIP-322 note in the UI. |
| P13 FX-thread blocking | **Accepted** | Comment added. |
| P14 small items | **Partly fixed** | `parseTiers` now uses `split(…, -1)` and rejects leading zeros. Still open: the pause reason as a phishing channel, and pending records of a revoked proposer (now worse for suspended proposers, see N4). |

---

## New findings

### N1: One stolen admin key undoes every co-signed decision it took part in by forking its own chain (high)

**Where:** `CairnportAdminState.java:328-352` (`linkChain`). Line 345 marks every record at seq ≥ forkAt as FORKED, COSIGNs included.

**Scenario.**
1. Admins F1 and F2 co-sign a fee change: F1 proposes, and F2's COSIGN is F2's record number n.
2. A thief with F2's key publishes any other valid record at number n, for example a second COSIGN with a different reason, dated just after F2's record n−1.
3. F2's COSIGN becomes FORKED, so the fee record falls back to PENDING and then REFUSED. Fees revert.

PoC output:

`A7-N1 after fork by one key: fee=null feeStatus=PENDING ... co=FORKED two records with number 1 from this admin`

The same single key, forking at an early number, also reverts:
- a co-signed FIXED↔MARKET switch (switching pricing mode);
- co-signed first tiers or tiers above the single-admin cap (fewer confirmations);
- co-signed long pauses;
- a co-signed RESUME (which revives the pause).

This breaks "a single stolen admin key must not change fees or switch pricing mode". Two roots can repair it with a rollback naming F2's honest chain head, because `linkRevoked` keeps that chain. Until then, the network runs on the reverted state.

**Fix.** A fork should only take away what the forking key could do alone:
- In the fork range (seq ≥ forkAt, both branches), mark single-admin records FORKED.
- Still pass COSIGN records and high-risk proposals to `cosign()` and the pending path. `pendingSigners` already de-duplicates by key, so both branches cannot count twice.
- Keep `checkCanAct` blocking a forked key.
- Add a test: a fork after a co-signature leaves the fee applied.

### N2: One root key can still undo co-signed fees, tiers and pauses by suspending every signer (high)

**Where:**
- `CairnportAdminState.java:225-227` (suspension date = earliest revocation, from any root, any date)
- `:487-488` (a COSIGN is refused when both signers are suspended)
- `:513-518` (a co-signed pause is voided when every signer is in `revocations`, which includes SUSPENDED)

**Scenario.** A stolen root key publishes four ROOT_REVOKE records, one each for F1, F2, S1 and S2. Each is dated T0−1 day with `lastValidHash=none`. Root records stand alone, so nothing limits how many one key signs or how far back they are dated; `createdAt` only has to be > 0. Every co-signed record of those admins now has a suspended target and a suspended co-signer. PoC output:

`A7-N2 before: fee=true tiers=[*:40] paused=true`
`A7-N2 after one root: fee=null tiers=null paused=false`

So one root key changes fees, lowers confirmations (40 back to the defaults) and lifts a co-signed 33-hour pause. This is exactly A6 P2, at the cost of one extra record per admin. It is permanent: there is no un-revoke, so the team must appoint new admins and re-sign everything. The new test `a6OneRootKeyOnlySuspends` only suspends one of the two co-signers.

**Fix.** Make every effect that a suspension has on **co-signed** work require rootThreshold distinct root keys in total:
- When checking a COSIGN between two suspended admins, refuse it only if the union of root keys that suspended the target's signer and the co-signer has at least rootThreshold members.
- Apply the same rule in `isVoided` for a co-signed pause.
- Simpler and equivalent in effect: a single-root suspension never touches co-signed records or co-signed pauses. Only a backed rollback does, and a backed rollback already drops them through `linkRevoked`.

The trade-off: if one honest root suspends two stolen admins, they can keep co-signing new changes until a second root agrees. That is the same principle the fix already accepts ("undoing needs rootThreshold roots"), and the second root's rollback removes those changes. State the trade-off in the docs.

### N3: A back-dated single-root suspension also lowers confirmations and spreads to honest admins' prices (medium)

**Where:** `CairnportAdminState.java:283, 293-297` (every non-high-risk record of a suspended signer dated ≥ suspendedAt becomes REVOKED); `:225-227` (any date). The accepted residual lists "prices, bans" only.

**Scenario, tiers.**
1. Two admins co-sign BTC tiers `*:3`.
2. Admin A raises them alone to `*:12` (allowed by P5).
3. One root key suspends A, dated just before the raise.
4. Tiers fall back to `*:3`. PoC output: `A7-N3 after one root: [*:3] up=REVOKED`.

That is "one root key lowers confirmations", which the owner requirement forbids.

**Scenario, price cascade (by code reading).**
1. H sets FIXED 10 (co-signed).
2. Two hours later, suspended-to-be admin S sets 90 (within the 10× step).
3. Two hours after that, H sets 800 (within 10× of 90).
4. A back-dated suspension of S removes 90. H's 800 is then checked against 10 (80×) and becomes REFUSED.

A single root key can therefore also drop a **never-suspended** admin's records. The price stays at a stale value.

**Fix.**
- Exempt records that move toward safety from single-root suspension: tier raises (anything `lowersAny` would not flag), bans, and RESUMEs of the admin's own pause (the pause itself is already voided).
- Keep the dropped prices of a suspended admin as step anchors in `recentFixedPrices`, so that removing them never makes another admin's price REFUSED.
- Extend the documented residual to say exactly what remains (single-admin price changes and unbans).

### N4: A suspension does not stop a stolen key's co-signatures (medium)

**Where:** `CairnportAdminState.java:487-488`. A suspended co-signer is refused only when the target's signer is also suspended.

**Scenario.**
1. F1 proposes a 2%/2% fee. The team deliberately leaves it unsigned.
2. F2's key is stolen. An honest root suspends F2 at once.
3. The thief publishes a COSIGN dated **after** the suspension, still within 72 h of the proposal.
4. It counts. PoC output: `A7-N4 ... fee=FeePolicy(makerFeePct=0.02, takerFeePct=0.02 ...) co=LOGGED revoked=true`.

A back-dated COSIGN (before the suspension date) also counts, and that covers every proposal in the last 72 h plus every lapsed one (P3). So suspension, the only thing one root can do quickly, has no effect on the stolen key's most dangerous power: turning a proposal the team rejected into an applied change. With P3 accepted, the response to a stolen FEES, PRICING or SAFETY key is always "get two roots to roll back", and the docs should say so.

**Fix.**
- Refuse a COSIGN dated at or after its signer's suspension, whatever the target. With N2 fixed, the reason for the current exception (protecting earlier co-signed work from back-dated suspensions) is gone.
- Also drop a suspended proposer's pending records from `pending` (A6 P14 item).
- The back-dated co-sign case needs P3's REJECT record, or a rollback.

### N5: Rollback backing compares sequence numbers, not chains, and ties go to the earliest-dated revocation (low)

**Where:** `CairnportAdminState.java:229-235`.

**Scenario.** This needs a stolen admin key A and a stolen root key Rb: exactly the incident revocation exists for.
1. The thief forks A at number k, with record Y on its own branch.
2. Honest root Ra revokes with `lastValidHash = X_k` (the honest branch).
3. Rb revokes naming `Y_k`, back-dated.
4. Both keep k records, so each backs the other. The earlier-dated revocation, Rb's, wins, and the thief's branch is the one that keeps counting.

In practice the back-dated suspension then also drops most of it (N3). The rule as stated, "a root key naming a stricter or the same lastValidHash backs it", is still not what the code does.

**Fix.**
- Back a candidate only with revocations whose `lastValidHash` is the same record, an ancestor of it (walk `prevHash` through `byHashAll`), or `none`.
- When two equally strict candidates on different branches are both backed, use their common ancestor rather than a date.

### N6: The P6 fix makes a swap to a newer certificate permanent, and hardware keys still need no password (medium)

**Where:**
- `CairnportAdminService.java:312-316` (`newest` includes the **stored** certificate)
- `GrpcCairnportAdminService.java:164` (no `confirmPassword` for external keys)

**Scenario.**
1. A caller with only the API password imports a valid certificate for the hardware key that is newer but unapproved. Examples: one the roots issued and then decided not to approve, one with fewer roles, or one a single stolen root issued with `issuedAt` far in the future. `importCert` does not check that `issuedAt ≤ now` or that the certificate is approved.
2. The admin's records now either carry an unapproved certificate (UNAPPROVED) or cannot be made at all (`createdAt < issuedAt` fails `validate`).
3. The admin's real, older certificate is now refused, because the stored certificate is newer. The key is bricked until a certificate dated even later is issued and approved. With a far-future `issuedAt`, the key is lost for good.

**Fix.**
- Compare only against the certificate in the key's newest **published** record; that is the only constraint `chainedTo` imposes.
- Refuse `issuedAt > now + MAX_FUTURE_SKEW_MS`.
- Refuse, or require an explicit override for, a certificate that `state.getCertApproval` does not show as approved, once any record exists.
- Require a separate local admin-UI password for hardware keys too.

### N7: Pause text still promises release holds (low)

**Where:**
- `AdminView.java:573`: the confirmation dialog says "Pause new trades and automatic releases…".
- `CairnportAdminState.java:115` and `AdminRecordType.java:63`: the Javadocs say the same.

No code in this tree holds a release on `isPaused` or reads the tiers. The fix commit says the payments thread wires this in.

**Fix.**
- Align the dialog text now.
- Gate merging stage 3 on the payments patch, with a test that a paused market holds a release.

### N8: Stricter validation is a consensus change (info)

P8 (any root key as admin key) and P14 (trailing separators and leading zeros in tiers) tighten `validate`, which runs at `fromProto`.

**Effect.** Records that b32f66385 accepted are now dropped by upgraded nodes. The signer's later records then become UNLINKED, and mixed-version nodes compute different states.

**What to do.**
- If stage 3 never ran on a shared network, nothing is needed.
- Otherwise, check the testnet log for such records before upgrading, and add this to P11's upgrade notes.

### N9: Callers treat "suspended" as "revoked"; stale docs (info)

**Where:**
- `CairnportAdminService.java:186` and `:523`
- `GrpcCairnportAdminService.java:125`
- `AdminView.java:189, 199, 288-289, 544`

**What I checked.** Every caller treats `isRevoked == true` for a suspended admin as fully revoked. That is safe, because it fails closed: a suspended admin cannot act from this node, cannot co-sign, and sees "revoked, ask for a new key". I found no caller that breaks.

**Gaps.**
- The admins table cannot tell a suspension (one root, nothing undone) from a backed rollback, and operators need to know that a second root is still required.
- `getSuspendedAt` is exposed through Lombok `@Getter`, but nothing uses it.

**Stale docs:**
- The class Javadoc (`CairnportAdminState.java:44-47`) still says "the strictest revocation counts".
- The tool Javadoc (`CairnportAdminTool.java:53-54`) says "the earliest revocation counts".

**Fix.**
- Show "suspended (needs N roots to roll back)" in the admins table.
- Update both Javadocs.

### N10: The tool skips certificate checks on networks it does not know (low)

**Where:**
- `CairnportAdminCert.validate`: the membership check returns first, at `:114`, before the root-as-admin and signature checks.
- `CairnportAdminTool.java:107` and `:125`.

**Problem.** The tool runs with Config's static default network, VEY_TESTNET. For any other network's root key, `validate` stops at "not signed by a Cairnport root key". The tool lets that error through, so `issue-cert` and `approve-cert` never check the root signature or the root-as-admin rule. A6 P7's suggestion to refuse an issuer that is not a known root key was not done. Nodes still reject such certificates, so the impact is a root approving something useless or forged without noticing.

**Fix.**
- Add a `--network` option to the tool and set Config's network from it.
- Or run the signature and root-as-admin checks before the membership check.

---

## Checked and found sound

- **Determinism.** `revokesByAdmin` is a TreeMap. `suspendedAt` is a minimum over the records. The `backers` set is only counted. Best-candidate ties use APPLY_ORDER. COSIGN checks read precomputed maps. The shuffle test in `a6OneRootKeyOnlySuspends` passes, and I found nothing that depends on order of arrival or on HashMap iteration.
- **Exceptions in `compute()`.** The new paths read only `adminPubKey` and `lastValidHash`, which are validated; `parseTiers` returns null and `highRisk` handles it; `t` is non-null before the new COSIGN conditions run. I found no exception path.
- **Backing direction.** A stolen root naming "none" or an unknown hash cannot make a rollback stricter than what the honest roots named. Its revocation only backs theirs.
- **Future-dated revocations.** A ROOT_REVOKE dated beyond the horizon is ignored until its time comes (FUTURE), then counts from that date. This is not a new hole. Back-dating is the real lever (N2, N3).
- **P4.** A RESUME that needs a co-signer ends, when co-signed, only pauses still in force at the co-sign time, and ending a co-signed pause still needs two admins.
- **Threshold floor.** `rootThreshold()` never throws. The unit-test bypass needs both the static override and the system property.
