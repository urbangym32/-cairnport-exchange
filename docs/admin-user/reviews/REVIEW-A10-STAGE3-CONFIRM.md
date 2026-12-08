# Review A10: Cairnport admin stage 3, confirmation review of the A9 fixes (commit a7c63badf)

Scope:
- `a9-fixes.diff`, read against the full `CairnportAdminState.java` (in particular `roleLostOnFork`, the ban limit in compute step 4, and `linkChain`) and the a8/a9 tests in `CairnportAdminTest.java`.

Tests:
- `haveno.core.cairnport.admin.*` gives 51 tests, 0 failures, 0 errors.
- I added one temporary PoC case (`a10PocBanBurstByBackdating`), ran it, then reverted the file. `git status` is clean.

## Verdict

**Accept for the owner's three hard requirements. N1 is closed. N2 is only partly fixed (new finding P1, medium).**

- No single stolen admin key or root key can change fees, switch pricing mode, lower confirmations or appoint admins. That includes using forks. I found no bypass.
- The ban rate limit does not hold against a thief. One stolen MODERATION key can back-date a burst of bans into the time since the admin's last record (P1). Bans are not on the owner's list, so this does not block the requirements. It does mean the N2 fix gives much less protection than it appears to. I recommend fixing P1 before release.

---

## Status of the A9 findings

| A9 | Status | Notes |
|---|---|---|
| N1 renewed certificate plus fork undoes co-signed work (high) | **Fixed** | The age rule is gone (`linkChain` `:382-383`). A fork-branch record becomes FORKED only if the same signer's records carry a newer certificate that lacks the role the record uses and that was approved by the root threshold at or before the record's date (`roleLostOnFork` `:403-420`, called at `:298-303`). A routine renewal with the same roles never matches. The A9 PoC is now `a9RenewedCertificateAndForkKeepCoSignedWork`, and the fee stays. The A8 M4 case (a demotion removes FEES and the thief co-signs with the old certificate) is still FORKED. |
| N2 ban flood (medium) | **Partly fixed, see P1** | 50 BAN_* records per signer per 24 h, counted by record date in `APPLY_ORDER` (`:312-320`). The count is deterministic. However, the signer chooses the record dates, so the limit can be gamed by back-dating. |
| N3 stale comments (nit) | **Fixed, with one leftover** | `:187`, `:210`, `:119` and `AdminRecordType.java:63` are fixed. Leftover: `:377-379` still says fork-branch records must "use the newest certificate". See P3. |

---

## Check results

### 1. N1 and forks: one stolen admin key against co-signed work and the two-admin rule

- **The thief cannot drop honest fork-branch records through the role check.** It needs a certificate that has the root threshold of approvals, is newer, lacks the role, and was approved by the record's date. Those come from the roots only. `approvalOf` needs threshold distinct root keys, so a lone stolen root key cannot supply one either.
- **A real demotion is still enforced.** An honest record made with the old certificate after the demotion was approved is dropped on a fork branch. That is correct, because the role was removed.
- **The thief keeps no extra power.** A fork-branch record made with an old, more powerful certificate must be dated no later than the demotion's approval. COSIGN records still need a pending target within 72 h. Proposals still need a second admin. The proposer, and anyone already in `pendingSigners`, cannot co-sign again from another branch.
- **Forks do not add a two-admin bypass.** Fork-branch one-admin records stay FORKED (`:323-325`), except tier raises up to the ceiling. Fees, mode switches, first or lower tiers, long pauses and ending a co-signed pause still need a second admin with the role.
- **Pre-existing, not introduced here (informational):**
  - A fork at number 1 lets the thief date records back to the certificate's approval. A non-forked chain only allows dates back to the last record.
  - With that, a stolen key that holds the role can co-sign an old proposal from another admin that was left to expire on purpose. The co-signature is dated inside that proposal's 72-hour window.
  - Two admins did sign it, and a later policy for the same market overrides it. Without a fork the same is possible on the main chain, inside the time since the key's last record. This is the A9 "P3 class".
  - If the owner wants to close it, a COSIGN could be refused when its target already expired at the latest record date the node holds. Owner's call.
- **Demotion that no record shows (informational, pre-existing):**
  - The roles of a newer certificate are only known once a record carries it.
  - If the roots demote a key but the admin never publishes with the new certificate, the old certificate keeps working on every branch.
  - For a stolen key, revoke it (threshold roots) instead of demoting it.

### 2. Does the role check open a new hole?

- **Unknown or not-yet-held target** (`:407-408` returns null): no new hole. `cosign()` refuses because the target is not in `pendingRecords`. Once the target arrives, the next compute applies the role check. Both are deterministic for a given record set.
- **Target that is not high-risk, or that has `requiredRole == null`** (COSIGN of a COSIGN or of a root record): never pending, so it is refused.
- **Role check passes but `cosign()` fails** (or the other way round): both check the same `requiredRole` of the target, so they agree.
- **Fork-branch record that uses its own newest certificate:** only certificates with a strictly later `issuedAt` are checked, so there is nothing to compare against. That is correct.
- **Two approved certificates with the same `issuedAt` and different roles:** the `<=` at `:414` skips them. Only the roots can create that, so it is informational.

### 3. Ban limit

- **Deterministic:** yes. `ordered` uses `APPLY_ORDER`, which is a total order with a hash tie-break. The window is a pure function of the dates. A ban that is refused is not counted. A forked ban never reaches the check, because bans do not `survivesFork`.
- **Can it be gamed by back-dating within the signer's own chain?** **Yes.** See P1.

### 4. Can compute() throw?

No new path throws.
- In `roleLostOnFork`:
  - `bySigner.get(...)` is non-null for any linked admin record.
  - `r.getCert()` is non-null, because forked records are admin records.
  - `body.get("target")` is a required key, validated as 32-byte hex.
  - `certApprovals.get` returning null is handled.
- In the ban block:
  - `computeIfAbsent` and `removeIf` work on a plain list.

---

## New findings

### P1: The ban limit can be defeated by back-dating bans into the time since the admin's last record (medium)

**Where:** `CairnportAdminState.java:312-320`. The window uses `r.getCreatedAt()`, which the signer picks. The only lower bounds are the previous record's date (`chainedTo` `:486`) and the certificate's `issuedAt`/approval (`CairnportAdminRecord.java:143`, `:290`).

**Scenario** (PoC `a10PocBanBurstByBackdating`, reverted):
1. A MODERATION admin's last record is at T0.
2. At T0+20 days a thief with the key signs 960 BAN_NODE records in one go, dated 30 minutes apart from T0 to T0+20 days. That is 48 per 24 h, under the limit.
3. Result: `A10-POC bans in force after one burst: 960`.

The burst size is 50 x (days since the key's last record, or since its certificate's approval). A rarely used moderation key whose certificate is 400 days old gives up to about 20,000 bans at once. Every later day adds 50 more. This is the same flood N2 described, only spread over back-dated dates.

**Fix:** use something the signer cannot back-date. Options:
- **(a) Recommended.** Cap the one-admin bans **in force** per signer, for example 50 bans not lifted by an unban. Bans beyond that need a COSIGN, like other high-risk records. Count them in `APPLY_ORDER` too, so it stays deterministic. Back-dating then gains nothing.
- **(b)** Count the limit per chain position, not per date. For example, at most 50 BAN_* records among any 24 h of the signer's records, measured against the **next** non-ban record's date. This is weaker.
- **(c)** Make one-admin bans expire (for example after 7 days) unless co-signed. A back-dated burst would then mostly be expired on arrival.

Add the PoC above as a regression test.

### P2: N2 residual after P1 is fixed (informational, owner trade-off)

Even with a working limit, a stolen MODERATION key can keep up 50 new bans a day (re-bans after honest unbans count too) until `rootThreshold` roots revoke it. Document this in incident response. It does not freeze the network.

### P3: Leftover stale comment and formatting (nit)

- `CairnportAdminState.java:377-379` still says fork-branch records must "use the newest certificate". The rule is now the role check in `roleLostOnFork`.
- `:382-383` leaves a dangling `)` on its own line where the age clause was removed. Join it to the line before.
