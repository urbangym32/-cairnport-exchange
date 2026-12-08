# Review A9: Cairnport admin stage 3, final re-review of the A8 fixes (commit 804710c04)

Scope:
- `a8-fixes.diff`, read against the full `CairnportAdminState.java` and the s3/a6/a8 tests in `CairnportAdminTest.java`.

Tests:
- `haveno.core.cairnport.admin.*` gives 49 tests, 0 failures, 0 errors.
- I added one temporary PoC case (`a9PocRenewedCertFork`) to `CairnportAdminTest.java`, ran it, then reverted the file. `git status` is clean.

## Verdict

**Reject, for one high finding (N1). It is a one-line cause with a small fix. Everything else is ready.**

The redesign is much simpler and mostly sound:
- A lone root key now does nothing except end one-admin pauses.
- The backing rule cannot make the result stricter than the honest roots' consensus, or more lenient than it.
- Fork survivors now chain on their own branch.
- I found no determinism or exception problems.

However, the new M4 certificate check (`newestCert`) lets **one stolen admin key undo co-signed fees, co-signed first tiers or tiers above the ceiling (so confirmations go down), and co-signed mode switches**. The only precondition is that the roots renewed that admin's certificate at some point, which is routine. This breaks the owner requirement "a single stolen admin key must not change fees or lower confirmations".

M6 (ban flood) is still open and is the owner's call. See below.

---

## Status of the A8 findings

| A8 | Status | Notes |
|---|---|---|
| M1 one root borrows an honest revocation | **Fixed** | A root revocation takes effect only with `rootThreshold()` backers. A co-signed pause is voided only when every signer is revoked with effect (`:583-585`). Dates no longer matter. Residual: a stolen root can complete a revocation that **one** honest root has signed and is still waiting on a second root, e.g. a retirement that keeps everything up to the head. It can only make the honest pick count, or a more lenient pick that descends from it. That is the honest root's own intent, so I rate it informational. |
| M2 suspended key blocks prices | **Fixed** | Suspension and step anchors are gone. `stepHistory` is appended only in `apply` (`:629`). |
| M3 fork lowers tiers / refuses honest price | **Fixed for tiers. Price residual accepted.** | A forked tier record that needs no co-signer still applies (`:308`). The price cascade (an honest price REFUSED after the forked admin's own price is dropped) only delays: the honest admin can step towards the target within 10x per hour. It is one-shot per stolen key, so it is low. |
| M4 fork survivor reuses an older certificate | **Fixed as reported, but the fix causes N1 (high)** | The A8 scenario is now refused. The check compares against the newest certificate on **any** record of the signer, including a record the thief adds, so it also drops honest records that only predate a routine renewal. |
| M5 "none" backs a stolen fork pick | **Fixed** | Records at or after a fork are kept only if `rootThreshold` roots named that exact hash (`:250-252`, `:434`). "none" is not an exact match. Residual: honest "none" plus a stolen fork-branch pick gives "keep pre-fork records only". That is more lenient than the honest root wanted, but a lone honest root has no effect anyway, and a second honest "none" makes "none" the strictest backed pick. Informational. |
| M6 ban flood not stopped by one root | **Open (owner trade-off)** | A lone root now stops nothing but one-admin pauses. A stolen MODERATION key can ban every node, offer or payment address, re-dating its bans after each honest unban, until `rootThreshold` roots revoke it. Bans are not in the owner's list, but this is the clearest "one key degrades the network until two roots act" case left. See N2. |

---

## New findings

### N1: One stolen admin key undoes co-signed fees, tiers and mode switches by forking, if its certificate was ever renewed (high)

**Where:**
- `CairnportAdminState.java:355-356`. `newestCert` is the maximum `issuedAt` over **every** record of the signer: all branches, unlinked records, and the thief's own fork record.
- `:369-370`. A fork survivor is dropped if its certificate is older than `newestCert`.

**Scenario** (PoC `a9PocRenewedCertFork`, 2 roots, threshold 2):
1. f1 proposes a BTC fee and first tiers `*:20`. f2 co-signs both (seq 1 and 2, cert1).
2. The roots renew f2's certificate (cert2, same roles, approved by both roots). f2 publishes a NOTE with cert2.
3. A thief with only f2's key publishes one NOTE at number 1, carrying cert2. This makes a fork at seq 1.
4. Both of f2's honest COSIGNs chain correctly on their branch, but they carry cert1, which is older than `newestCert`. So they become FORKED, and the targets drop back to PENDING. After 72 hours they are REFUSED.

PoC output:

`A9-POC before: fee=FeePolicy(BTC, 0.002/0.003 ...) tiers=[ConfirmationTier(upTo=null, confirmations=20)]`
`A9-POC after one admin key fork: fee=null tiers=null co=FORKED coT=FORKED fee=PENDING tiersRec=PENDING`
`A9-POC after 4 days: fee=null tiers=null fee=REFUSED`

**Effect:**
- Every co-signed decision the stolen key took part in before its newest certificate is reverted, whether as proposer or co-signer. That covers fees, fixed/market switches, first tiers and tiers above the ceiling (confirmations fall to the defaults or to the earlier tiers), and co-signed pauses.
- Certificates expire after at most 400 days (`CairnportAdminCert.MAX_VALIDITY_MS`), so renewals are routine. Role changes count as renewals too.
- The thief does not need f2 to have published with cert2. Any copy of a newer cert issued to that key is enough, even one not yet approved, because `newestCert` does not check approval.

**Fix:** drop the age comparison and check roles instead. A fork survivor (and, in `cosign`, a fork-survivor co-signature) is refused only if a **newer, approved** certificate of the same signer exists that lacks the role the record uses, and that certificate was approved at or before `r.createdAt`. The role is the type's `requiredRole`, or for a COSIGN the target's `requiredRole`.
- Renewals with the same roles then never drop honest records.
- The A8 M4 case (cert2 removes FEES, thief uses cert1) is still refused. The thief would have to date the record before cert2's approval, and the 72-hour co-sign window around that date limits this to the existing P3 class.
- `chainedTo` already keeps certificates monotonic along each branch.
- Add the PoC as a test: renew a cert with the same roles, fork at seq 1, and assert the fee and tiers stay.

### N2: Ban flood by one stolen MODERATION key lasts until `rootThreshold` roots act (medium, continuation of M6)

**Where:** `CairnportAdminState.java:642-647` (one-admin bans), and the revocation threshold at `:244`.

**Scenario:** a stolen MODERATION key bans each maker node, offer and payment address as it appears. `FilterManager` enforces node bans. Honest unbans are one-admin records, but the thief re-bans with later dates. A single honest root can no longer stop it.

**Fix (owner's choice):**
- Either accept it and document that incident response for a stolen admin key needs `rootThreshold` roots online,
- or rate-limit one-admin bans, e.g. at most N node bans per admin per 24 hours, with more needing a co-signer. That mirrors the pause cooldown.

### N3: Stale comments (nit)

- `CairnportAdminState.java:187` still has the old Javadoc ("Admins revoked by at least one root key, to the earliest revocation's date"). It sits directly above the new one for `revocationPending`.
- `:210` says "the earliest revocation ... of each admin counts". The rule is now the strictest backed one.
- `:119` and `AdminRecordType.java:63` say the payment watcher holds automatic releases. That is only true with the payments thread's patch 0100, so merge them together, or word it as "with the payments patch".

---

## Checked and found sound

- **Determinism.**
  - `revokesByAdmin` is a TreeMap. Candidate selection uses `keptSeq`, then `APPLY_ORDER`, and is set-based (backers are a set).
  - `linkChain` only looks up a record's parent in `branch` entries made at an earlier number, so the arrival order within a number does not matter.
  - `forkAt` and `newestCert` are computed over the set.
  - The existing shuffle tests pass. I found no order dependence.
- **compute() never throws.** In the new code:
  - `lastValidHash` and `adminPubKey` are validated at `fromProto`.
  - A seq-1 survivor uses `chainedTo(null, r)`, so the empty `prevHash` lookup is harmless.
  - `isVoided` reads `signers.get(0)` on a list that is never empty.
  - `isAncestorOrSame` is bounded.
- **One stolen admin key with fork branches:**
  - Two COSIGNs of one target from different branches: the second is refused, because `pendingSigners` already holds the key.
  - Co-signing its own proposal on another branch: refused, because the proposer is in `pendingSigners`.
  - Replaying a proposal on two branches gives two separate pending records, and each still needs a second admin.
  - A forked one-admin PAUSE is FORKED. It still sets `lastPauseBySigner`, which only hurts the thief's own key.
  - A forked long pause, a forked RESUME of another admin's or a co-signed pause, and forked fees or mode switches all still need a co-signer.
  - Back-dating on a branch is bounded below by the fork parent's date and the certificate's approval. Backdating a pause only shortens it.
  - A forked tier "raise" dated before a co-signed lowering is overridden, because the lowering applies at its co-sign time.
  - Apart from N1, I found no 2-admin bypass.
- **One stolen root key:**
  - It cannot approve a certificate alone: `approvalOf` needs threshold distinct keys.
  - It cannot undo anything alone: a revocation needs threshold backers.
  - A backer only backs candidates that descend from (or equal) its own pick. So a stolen root can never create a backed candidate stricter than what the honest roots back.
  - When `rootThreshold` honest roots agree on a pick, that pick is the strictest backed one, whatever the stolen root names. The stolen "none" in `a8OneRootKeyChangesNothingButOneAdminPauses` confirms this.
  - Its only unilateral effect is ending one-admin pauses (`revocationPending`, `:583`), which is the safe direction.
- **Freeze by one key.**
  - Pauses: at most 6 hours per 24 hours per key, and one root ends them.
  - Prices: the M2 anchor is gone.
  - The only open item is N2 (bans).
