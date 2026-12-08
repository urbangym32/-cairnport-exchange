# Review A8: Cairnport admin stage 3, final re-review of the A7 fixes (commit 328f6080a)

Scope:
- `a7-fixes.diff`, read against the full sources of `CairnportAdminState`, `CairnportAdminService.importCert`, `CairnportAdminTool`, `CairnportAdminCert`, `CairnportAdminRecord`, `CairnportAdminRules`, `GrpcCairnportAdminService` and the s3/a6/a7 tests.

Tests:
- `haveno.core.cairnport.admin.*` gives 49 tests, 0 failures, 0 errors.
- I also added 5 temporary PoC cases (`a8PocM1`-`a8PocM5`) to `CairnportAdminTest.java`. AGENTS.md forbids new test files, so they went into the existing file. All five reproduced the findings below. I reverted the file afterwards, and `git status` is clean.

## Verdict

**Reject. The remaining work is small, but two owner requirements still fail.**

The A7 fixes have the right shape:
- Co-signed work now survives a fork.
- A single root key acting alone on a fresh pair of admins no longer undoes co-signed work.
- Rollback backing follows the chain.
- `importCert` is tightened.
- The tool checks the root signature offline.

I found no determinism or exception problems in the new code.

But the new rules have holes:
- **M1 (high).** One stolen root key can still undo co-signed fees, co-signed tier changes and co-signed pauses. It "borrows" any earlier revocation by an honest root of either signer, for example a routine key rotation or retirement. This breaks "a single stolen root key must not change fees or lower confirmations".
- **M3 (medium).** One stolen admin key can still lower confirmations by forking its own chain. The fork voids the key's own earlier tier raise, and a fork has none of the N3 protections. The same fork also makes an honest admin's later price REFUSED.
- **M2 (medium).** The new price-step anchor lets a **suspended** stolen PRICING key block every later honest price change in a fixed-price market, co-signed ones included, until two roots roll it back.

M4 (medium), M5 (low) and M6 (medium, a trade-off) are the remaining items.

---

## Status of the A7 findings

| A7 | Status | Notes |
|---|---|---|
| N1 fork voids co-signatures | **Partly fixed** | Co-signatures and co-signed records now survive a fork. `a7ForkOrSuspensionsCannotUndoCoSignedWork` covers this, and I confirmed that `pendingSigners` de-duplicates by key, so a key cannot count twice or co-sign its own other-branch record. But surviving records skip **all** chain checks (M4), and the fork still drops the key's own safety-direction records without anchoring prices (M3). |
| N2 one root suspends every signer | **Partly fixed** | This holds when the only root keys against the pair are the stolen one. `rootsAgainst` counts every root that ever revoked either signer, at any date and for any reason, while the suspension date is the earliest one, which the stolen root sets. Any earlier honest revocation of one signer therefore makes the count 2 (M1, PoC confirmed). |
| N3 back-dated suspension lowers tiers and cascades into prices | **Partly fixed** | Tier raises and bans now survive a suspension, and the cascade case is handled by `stepHistory`. But anchors are added without a step check and can only narrow, which is M2. The fork path has the same cascade and the tier drop with no fix (M3). Keeping bans weakens the one-root answer to a ban flood (M6). |
| N4 suspended key keeps co-signing | **Accepted (P3 class)** | Document it. Note that M4 removes the chain's date ordering for a forked key, so back-dating becomes unlimited for any key willing to fork. |
| N5 backing by number, not chain | **Mostly fixed** | `isAncestorOrSame` is correct and bounded. Residual: a root that names "none" backs **any** candidate, including a stolen root's pick of the thief's fork branch. That branch then counts in full (M5, low). |
| N6 cert swap made permanent | **Fixed** | The stored-cert comparison is gone. A future-dated cert (beyond the skew) and an unapproved cert are refused (`CairnportAdminService.java:312-322`). Residual: `GrpcCairnportAdminService.java:164` still skips the password for hardware keys. That is acceptable now, because only a root-approved cert no older than the newest record's cert can be imported, so the worst case is a downgrade the roots themselves issued. |
| N7 pause text | **Partly fixed** | The dialog is fixed (`AdminView.java:573`). These still say automatic releases are held: the Javadocs at `CairnportAdminState.java:118` and `AdminRecordType.java:63`, and `CairnportAdminPause.java:29` ("held by the payment watcher"). No caller in the tree holds releases or reads the tiers. Merging should still wait for the payments patch, together with a test that a paused market holds a release. |
| N8 stricter validation is a consensus change | **Open, document** | As agreed, add it to the P11 upgrade notes. |
| N9 stale docs and suspended-vs-revoked UI | **Partly fixed** | The class Javadoc is updated. Still stale: `CairnportAdminState.java:209` ("the earliest revocation ... counts") and `CairnportAdminTool.java:54` ("the earliest revocation counts"). The admins table still cannot tell a suspension from a rollback (fails closed). |
| N10 tool cert checks | **Fixed** | `checkCertOffline` (`CairnportAdminTool.java:161-169`) checks the root signature and that the admin key is not the issuing root, whatever network the tool runs on. The tool cannot check "admin key is not any other root" without the network's root list, and the nodes enforce that. |
| P11 version mix / testnet upgrade | **Open, document** | As agreed. |

---

## New findings

### M1: One stolen root key undoes co-signed fees, tiers and pauses by borrowing an honest root's earlier revocation (high)

**Where:**
- `CairnportAdminState.java:234-239`. `suspendedAt` is the minimum over all roots' revocations, so the stolen root chooses it. `revokingRoots` collects every root, whatever date it revoked.
- `:547` (COSIGN check) and `:577` (`isVoided`), both through `rootsAgainst` (`:581-585`).

**Scenario** (PoC `a8PocM1`, 2 root keys, threshold 2):
1. F1 and F2 co-sign a BTC fee and a 10-hour ALL pause.
2. Later an honest root retires F1 (key rotation) with a ROOT_REVOKE that keeps all of F1's records (`lastValidHash` = F1's head). Nothing changes: the fee and pause are still in force.
3. A stolen root publishes ROOT_REVOKE for F1 and F2, both dated T0−1 day, naming "none".
4. `rootsAgainst(F1, F2)` = {honest, stolen} = 2 ≥ threshold, and both are suspended from T0−1 day. So F2's COSIGNs are refused, and the co-signed pause is voided.

PoC output:

`A8-M1 after honest retirement: fee=FeePolicy(...0.002/0.003...) pause=Pause(... cosigned=true)`
`A8-M1 after ONE stolen root: fee=null pause=null feeStatus=PENDING co=REFUSED`

**Effect.** The stolen "none" also backs the honest head-rollback, so that rollback now counts, which is harmless. Revoking old keys on rotation is routine, and the A7 incident procedure (suspend first, roll back later) creates exactly this state. In practice, one stolen root can then revert fees, mode switches and lowered or first tiers (more or fewer confirmations), and lift co-signed pauses, for every decision a revoked admin ever took part in.

**Fix.** Make the count depend on the record. A root counts against a record only if its own revocation of that record's signer is dated **at or before** that record. Concretely:
- Store the revocations per admin as sorted (date, root) pairs.
- In `cosign`, count the roots that revoked c's signer at or before c.createdAt, plus those that revoked t's signer at or before t.createdAt.
- In `isVoided`, do the same at the time of each signer's signature.

Honest roots date revocations "now", so they never cover earlier co-signed work, and a back-dating stolen root stays at 1.

Add this case as a test.

### M2: A suspended PRICING key can block every later price change in a fixed-price market (medium)

**Where:**
- `CairnportAdminState.java:317-321`. A suspended admin's dropped price is added to `stepHistory` without any step check.
- `:680-689`. `recentFixedPrices` always includes the newest entry, however old it is.

**Scenario** (PoC `a8PocM2`):
1. H sets FIXED 100 on BTC.
2. One root suspends the stolen key T.
3. T, now suspended, publishes FIXED 0.01. It is dropped (REVOKED) but becomes the newest step anchor.
4. H's 110, two hours later, is REFUSED. So is H's 120, five days later. The price stays at 100.

PoC output:

`A8-M2 thief=REVOKED honest2h=REFUSED honest5d=REFUSED price=100 revoked=true`

**Effect.**
- Co-signed prices are blocked too. Both the pending path (`:324-327`) and `apply` run the same check.
- Switching to MARKET and back does not help, because the step anchor survives.
- T can repeat this at any time after the suspension.
- One suspended key therefore freezes the fixed price of a market (a stale-price risk for traders) until two roots roll it back.

Before this commit, a suspension simply removed T's prices.

**Fix.** An anchor may only rescue, never block:
- A price passes if it is within the step of the **applied** history, or within the step of the history that includes dropped prices. The second case covers the N3 cascade, because the newer dropped price shadows the older one.
- Also anchor a dropped price only if it was itself within the step at its time.

Add the PoC as a test.

### M3: One stolen admin key lowers confirmations, and refuses honest prices, by forking its own chain (medium)

**Where:**
- `CairnportAdminState.java:310-311`. A forked record that one admin could make alone is FORKED, with no `isSafetyDirection` exception and no step anchor.
- `:387-394`. Bans are not in `survivesFork`, so they are dropped in `linkChain`.

**Scenario** (PoC `a8PocM3`):
1. Two admins co-sign BTC tiers `*:3`.
2. Admin A raises them alone to `*:12`, which is allowed.
3. Separately, H sets XMRM 10 (FIXED). Two hours later A sets 90, and two hours after that H sets 800.
4. A thief with A's key publishes any record (a NOTE) at the raise's number.

PoC output:

`A8-M3 before: tiers=[*:12] price=800`
`A8-M3 after fork by one admin key: tiers=[*:3] up=FORKED price=10 honest800=REFUSED`

**Effect.** This is the N3 problem again, reached through a fork instead of a root. A single stolen admin key undoes its own raise, so confirmations fall from 12 to 3. Lowering confirmations otherwise needs a co-signer. The same fork also makes a **different**, honest admin's price REFUSED and leaves the market at a stale price.

**Fix.** Treat fork-dropped records exactly like suspension-dropped ones:
- Keep safety-direction records: tier raises within the ceiling, and bans if M6 keeps them. That means adding the ban types to `survivesFork`.
- Keep dropped prices as rescue-only anchors (see M2).

A shared helper for "dropped one-admin record" avoids the two paths drifting apart.

### M4: Records that survive a fork skip every chain check, so a forked key can reuse an older certificate with roles it has lost, at any date (medium)

**Where:** `CairnportAdminState.java:372-376`. At seq ≥ forkAt, survivors are linked with no `chainedTo`: no prevHash, no date order, and no certificate-age check.

**Scenario** (PoC `a8PocM4`, 2 roots):
1. Admin X holds cert1 (FEES+SAFETY). The roots replace it with cert2 (SAFETY only), and X publishes record 2 with cert2.
2. Another admin's fee proposal is pending.
3. Using X's key with cert1 **on the chain** is UNLINKED, as intended.
4. Using X's key with cert1 at **number 2 (a fork)**, the COSIGN counts and the fee applies.

PoC output:

`A8-M4 old cert on chain: co=UNLINKED fee=null`
`A8-M4 old cert via fork: co=LOGGED ... fee=FeePolicy(0.02/0.02)`

**Effect.**
- This breaks the documented rule "a replaced certificate with more roles cannot be used again" (class Javadoc, `:55-56`).
- The record's date is free within the old certificate's validity, so the N4/P3 back-dating also no longer needs the key to be idle. A forked key can revive any lapsed proposal from the old certificate's window.
- It is still "one key plus another admin's proposal" (P3 class), but the key no longer even holds the role.

**Fix.**
- Refuse a fork survivor whose certificate `issuedAt` is older than the newest certificate on **any** record of that signer (all branches).
- Require each survivor to chain (prevHash and increasing date) to a record of the signer at seq−1 on either branch.

### M5: A root naming "none" backs a stolen root's choice of the thief's fork branch (low, residual of N5)

**Where:**
- `CairnportAdminState.java:245-247`. "none" is an ancestor of everything.
- `:410-428`. `linkRevoked` keeps the named branch with no fork rules.

**Scenario** (PoC `a8PocM5`):
1. A thief with admin key A forks at number 2 with a price of 999 (Y2). On its own, the fork makes Y2 FORKED.
2. An honest root revokes A with "none", meaning undo everything.
3. A stolen root names Y2.
4. Y2 is backed by 2 roots and counts as the rollback. The honest X2 is REVOKED, and the thief's Y2 is APPLIED.

PoC output:

`A8-M5 fork only: y2=FORKED price=100`
`A8-M5 honest none + stolen Y: y2=APPLIED x2=REVOKED price=999`

This needs two stolen keys (admin and root). The suspension still drops thief records dated after the honest revocation.

**Fix.** In `linkRevoked`, if the signer's chain has a fork, cap the kept chain at forkAt−1, or apply the fork rules above it. A rollback should never promote a forked branch.

### M6: Bans (and tier raises) by a suspended key keep counting, so one root no longer stops a ban flood (medium, trade-off of the N3 fix)

**Where:**
- `CairnportAdminState.java:314` and `:587-594`.
- `a6OneRootKeyOnlySuspends` asserts this behaviour ("o2" is kept).

**Scenario.**
1. A stolen MODERATION key keeps banning every maker node, offer or payment address it sees. `FilterManager.java:429` enforces node bans.
2. One root suspends it. The bans after the suspension still count.
3. Honest unbans are one-admin records, but the thief can always date its re-bans later.

Trading stays blocked until two roots roll the key back. Before this commit, one root stopped it at once. That was the same reasoning that made the P5 pause duty cycle acceptable. The same holds, more mildly, for a suspended SAFETY key holding tiers at the single-admin ceiling. Tier changes have no cooldown, so it can re-raise after every co-signed lowering.

**Fix.**
- Keep the exemption for tier raises only.
- Let a one-root suspension drop bans again. The owner requirements do not cover bans, an unban is low harm, and honest admins can re-ban alone.
- Optionally drop the tier-raise exemption too, if fast "one root stops it" matters more than N3's back-dating concern. That is the owner's call, and the docs should state it.

---

## Checked and found sound

- **Determinism.**
  - `stepHistory`: each entry is appended inside the APPLY_ORDER loop, with time = `r.createdAt` or the co-sign's `createdAt`, so the list is non-decreasing in time. Ties follow APPLY_ORDER.
  - `forkedRecords` is only used for `contains`. `revokingRoots` is only used for set sizes.
  - `approvalOf` iterates a TreeMap by time, with lists in APPLY_ORDER.
  - `pendingRecords` (HashMap) only feeds the TreeMap `pending`, and the per-record status does not depend on order.
  - I found no dependence on arrival order.
- **`compute()` never throws.**
  - `new BigDecimal(usdPrice)` on the anchor path runs only when `usdPrice` is present, which validation allows only for FIXED records, as a valid decimal.
  - `isAncestorOrSame` is bounded by `byHash.size()` and handles missing records and seq 1.
  - Every `lastValidHash` and `adminPubKey` is validated at `fromProto`.
  - `approvalOf` handles certificates no record carries.
- **Single stolen admin key, fork-specific checks.**
  - The fork branch cannot count the same co-sign twice.
  - A key cannot co-sign its own record on the other branch (`pendingSigners` holds the proposer).
  - A forked one-admin pause is FORKED, and a long one still needs a co-signer, so the cooldown cannot be bypassed.
  - A forked high-risk record still needs another key.
  - The cooldown entry is set before the fork and suspension checks, which only hurts the key itself.
- **A single root key cannot appoint an admin.** `approvalOf` needs rootThreshold distinct keys, and the issuer counts as one. A rollback below the threshold is only a suspension. Apart from M1, a lone root does not touch co-signed work.
- **Freeze by one key.** Pauses are unchanged: at most 6 h per 24 h for one key, voided by a one-root suspension. Apart from M2 (price updates) and M6 (bans), I found no one-key freeze.
