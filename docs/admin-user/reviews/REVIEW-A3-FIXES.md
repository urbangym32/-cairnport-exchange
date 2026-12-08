# REVIEW A3: Check of the 0062 fixes for reviews A1 and A2

Reviewer: independent security review (A3)
Tree: /home/claude/up/haveno, HEAD = ff11ab49f (0062). HEAD~1 = 0061, HEAD~2 = 0060.
Method: I read the full 0062 diff and the code it touches: `CairnportAdminState.compute`, record validation, the service, gRPC, the declaration gating in OpenOfferManager and TradeManager, the desktop files, and how `P2PDataStorage` applies `DateTolerantPayload` and capabilities. I wrote 6 proof tests in a copy (`/tmp/rr/haveno/core/src/test/java/haveno/core/cairnport/admin/PocA3Test.java`). All 6 pass, so each problem they show is real. The 22 existing tests also still pass. I changed nothing in the original tree.

Out of scope, as agreed: A2-01, A2-02 and A1 M4. They are not re-reported here.

## Verdict

**Approve with fixes.**

The critical and high findings from A1 are fixed in the core logic:
- C1: a huge `seq` can no longer hang a node.
- H2: a revoked admin can no longer void its own past records.
- H3: root revocations no longer depend on a root chain.

The fix to `compute` is deterministic. I found no way for a peer, or for someone holding a stolen admin key, to make two nodes with the same record set and clock reach different states.

These problems remain:
- H1 (expiry and backdating) is only partly fixed. The date check covers live broadcasts, but not the initial-sync path, which also uses ordinary connected peers. Certificate replacement is still not enforced.
- The fixes add three Medium problems:
  - The root cannot narrow a revocation once one exists (N1).
  - Record validity depends on the Unicode version of each node's Java runtime (N2).
  - Because of the new 1-hour freshness rule, an admin record that misses the live broadcast can never be sent again, so every later record of that admin stays void on most nodes (N3).

Fix N1 to N3 before release. Fix the Low items in the next pass.

## Status of earlier findings

### Review A1

| ID | Status | Notes |
|----|--------|-------|
| C1 | FIXED | `seq` capped at 1e9, and `linkChain` visits only the numbers that exist. The regression test runs in milliseconds. |
| H1 | PARTIAL | Live broadcasts must be dated within 1 h in the past or 10 min in the future, and `relay()` checks this too. Missing: (1) Records that arrive in a GetData response are not date checked (`P2PDataStorage.java:604-617`, `checkDate=false`). `RequestDataManager` asks connected non-seed peers first (`:599-606`), so any peer that receives a GetData request can hand over backdated records signed under an expired certificate. These records are stored and apply for good. Proof: `PocA3Test.oldCertificatesStillWork`. (2) Certificate replacement is still not enforced: an admin can keep attaching an older certificate that has more roles (same test). (3) `compute` still never compares a certificate with `now`. |
| H2 | FIXED | Revocations name `lastValidHash`, and `linkRevoked` keeps only the chain that ends there. Forks and later records are REVOKED. See N1 for the remaining gap. |
| H3 | FIXED | Root records stand alone (seq 1, no prevHash). A duplicate or withheld root record affects only itself. |
| M1 | PARTIAL | Fixed: apply order is now (time, signer, seq), dates must strictly increase along a chain, and the price step is checked against every price in the last hour. Still open: one admin can backdate a record up to 1 h (and without limit through sync) and so make another admin's later price REFUSED after the fact (`PocA3Test.backdatingInsideLiveWindowStillRefusesOthers`). The step limit is 10x per hour, not per 24 h as suggested. Accept that limit or tighten it. |
| M2 | PARTIAL | Recompute is debounced (2 s). There is still no per-signer quota. Records from revoked signers are still accepted, stored and relayed. `GetAuditLog` is not paginated. |
| M3 | FIXED | New `CAIRNPORT_ADMIN_RECORDS` capability, appended at the end of the enum and advertised. |
| M5 | PARTIAL | Every API action that signs now asks for the admin password again. Sessions are capped at 8 h, and `importCert` checks the idle lock. Not done: the `ECKey` is not wiped on lock, the password still crosses gRPC as a String, and 8 h is long (A1 suggested 60 min). `lockAdmin` needs no password, a minor DoS. See also N6. |
| L1 | PARTIAL | The fee grace now includes applied policies dated in the future, so maker and arbitrator agree. Clone (`CreateOfferService.java:320`) and edit (`CoreOffersService.java:419`) still require the current fee exactly, so offers cannot be cloned or edited after a fee change. |
| L2 | PARTIAL | The longest lockout is now 1 h instead of 24 h. The counter is still global, kept in memory and reset by a restart. The API can now trigger it through any action (N6). |
| L3 | PARTIAL | Extra root keys are now format-checked, and the tool refuses to certify the root key. `setTestRootKeys` still has no network check, and added keys are not logged at WARN. |
| L4 | FIXED | bech32 addresses are lower-cased when banned and when matched. Node bans stay exact, which cannot be avoided. |
| L5 | FIXED | Format, separator, private-use, surrogate and unassigned code points are refused. The CSV guard is fixed. The UNASSIGNED check causes N2. |

### Review A2

| ID | Status | Notes |
|----|--------|-------|
| A2-03 | FIXED (wording) | The dialog now says honestly that open offers stay listed. Real expiry is deferred to the pricing stage (out of scope with A2-02). |
| A2-04 | FIXED | `isActive()` uses `CairnportMarkets.active()`, and `requireAccepted()` fails closed when the service is missing. |
| A2-05 | FIXED | Checked in activate, edit, the republish and refresh paths, the availability request and the maker's InitTradeRequest. Declining deactivates offers. Trades already under way are not affected (only new InitTradeRequests are refused). See N7 and N8 for side effects. |
| A2-06 | FIXED | `setKeep` keeps the selected row and skips refreshes when nothing changed. |
| A2-07 | FIXED (by reading the code, not run) | The navigation listener redirects TraditionalAccountsView to CryptoAccountsView, which covers the first-run popup and the tab-removal paths. |
| A2-08 | FIXED | The data model is set to market-based price with margin 0. Not done: re-locking when the policy changes while the screen is open. |
| A2-09 | PARTIAL | The popup shows only on Cairnport networks. The Admin button is still evaluated once, and its icon and label are not localised (cosmetic). |
| A2-10 | PARTIAL | Key creation and unlock (scrypt) run on a background thread. Publishing (sign, P2P add and two full recomputes) still runs on the JavaFX thread. |
| A2-11 | FIXED | A null maker address shows a warning. |
| A2-12 | FIXED | The display code comes from `Res` in the admin view, the rules and CreateOfferService. |
| A2-13 | FIXED | Fees, the recovery percentage and the 15% rule come from constants. The unlock throttle numbers are still literal text (trivial). |
| A2-14 | FIXED | Fields are trimmed before the formula check, every field is quoted, and line breaks are flattened. Small gap: `String.strip()` does not remove a leading no-break space (U+00A0). |
| A2-15 | No action needed | Info only. The take screen still does not check the declaration when it opens. |
| A2-16 | FIXED | Section 5(a) notices added. The declaration wording was softened, and legal review is still open. |

## New findings

### N1 (Medium): the root cannot narrow a revocation once one exists
- **Where:** `CairnportAdminState.java:140-146`. The earliest revocation of an admin counts, and later ones are only LOGGED. The existing test `rootRecordsStandAloneAndEarliestRevocationCounts` pins this rule.
- **Problem:** in a key-theft incident, the root often revokes at the head it can see, and only later finds that some earlier records were the thief's. A second revocation that names an earlier `lastValidHash` (or `none`) is ignored. The thief's records before the first `lastValidHash` stay in force for good. Only a new release can remove them.
- **Impact:** bans, prices or fees made with a stolen key can become permanent through one honest operator mistake. The rule stops a thief from widening a revocation, which is good. But it also stops the root from tightening one.
- **Fix:** when an admin has several revocations, use the most restrictive one. Take the intersection of the valid sets: the shortest chain whose end is an ancestor of every other `lastValidHash`, and `none` if any revocation says `none` or if two revocations name diverging chains. This is deterministic and can only shrink the valid set. Only the root can sign revocations, so a thief cannot use it. Have the tool show the chain being kept and ask for confirmation.
- **Proof:** `PocA3Test.revocationCannotBeNarrowed`. A thief's price of 1 stays APPLIED after a second revocation that names the honest record.

### N2 (Medium): whether a record is valid depends on the node's Java version
- **Where:** `CairnportAdminRules.java:102-106` (`isPrintable` refuses `Character.UNASSIGNED`). This is used by `validateBody` and by the certificate label check.
- **Problem:** which code points count as "unassigned" depends on the Unicode tables of the Java runtime. Java 21 uses Unicode 15.0. Java 24 and later use 16.0 or newer. A body that contains a newer character, such as a Unicode 16 emoji from a phone keyboard, is valid on a newer runtime and refused by `fromProto` on Java 21. The refused record is dropped and not relayed there. That admin's later records are then UNLINKED on Java 21 nodes and APPLIED on newer ones. The build targets Java 21, but daemon users can run any newer JDK, and so can whoever builds the desktop package.
- **Impact:** nodes disagree about bans, prices and fees. A malicious admin can cause this on purpose, and an honest admin can cause it by accident. Fee disagreement between maker and arbitrator makes offers fail to sign. The admin's own node sees no problem.
- **Fix:** do not use runtime Unicode tables for consensus rules. Use a fixed allow-list (for example printable ASCII plus a fixed, versioned set of ranges), or refuse only a fixed list of code points (bidi controls U+202A-202E and U+2066-2069, U+200B-200F, U+2028/2029, U+FEFF, C0/C1 controls). Keep the stricter checks for display only.
- **Proof:** `PocA3Test.validityDependsOnJvmUnicodeVersion`. On JDK 21.0.13, U+1FAE9 is UNASSIGNED and the record fails `validate()`. U+1FAE8 (Unicode 15.0) passes.

### N3 (Medium): an admin record that misses the live broadcast can never be sent again
- **Where:** `CairnportAdminRecord.java:184-188` (1 h freshness), `CairnportAdminService.java:354-358` (`relay` refuses old records), `P2PDataStorage.java:688-689` (peers refuse old broadcasts), `CairnportAdminService.java:332-334` (the "missing records" check looks only at the admin's own node).
- **Problem:** if a record does not reach the network within 1 h of its date, nobody can relay it any more. This can happen when the admin's node had few or no connections, or when the global admission limit dropped it. The admin's next records are broadcast normally, but peers do not have their predecessor, so they are UNLINKED. The admin's own node holds the whole chain and shows everything as fine, so the admin is never warned. The record can then spread only by chance, through GetData requests that peers happen to send to the admin's node. Seed nodes fetch only from other seeds.
- **Impact:** every later action of that admin (bans, prices, fees) silently has no effect on most nodes. The only remedy is a new key and certificate. This is a regression: before 0062, old records could be relayed again. The same applies to a root revocation relayed more than 1 h after the offline tool created it. That case can be recovered by issuing a new one.
- **Fix:** let a record older than the window in when its predecessor is already in the store and it chains to it. Or admit old records only when they fill a gap in a chain the node already knows. Either way, backdated records still cannot start new chains. Republish an admin's own unconfirmed records. Show the admin a warning when seed nodes do not report the record (for example, query one seed after publishing). Document the 1 h limit in the tool.
- **Proof:** `PocA3Test.missedRecordCannotBeRelayedLater`.

### N4 (Low): one record dated in the future blocks the admin's chain
- **Where:** `CairnportAdminService.java:342` (`createdAt = max(now, prev.createdAt + 1)`). Nothing checks that the result is still within the freshness window.
- **Problem:** suppose an admin's clock was once far ahead (a wrong clock, or a sync-path record from a stolen key). Every following record is then dated after that time, and every peer refuses it as "in the future" until that time comes. A record dated `now` instead is UNLINKED, because dates must increase along the chain.
- **Impact:** the admin can no longer act. They get no clear error, because the local store accepts the record.
- **Fix:** in `publishLocked`, refuse with a clear message when `prev.createdAt > now + MAX_FUTURE_SKEW_MS`. Also refuse when the new record is not `isDateInTolerance(now)`.
- **Proof:** `PocA3Test.futureDatedRecordBricksChain`.

### N5 (Low): the upgrade from 0060/0061 silently drops revocations and breaks some chains
- **Where:** `AdminRecordType.java` (ROOT_REVOKE now needs `lastValidHash`), `CairnportAdminRecord.validate` (root records must be seq 1), `CairnportAdminRecordStore.fromProto` (drops invalid records with a warning), and `CairnportAdminState.chainedTo` (dates must strictly increase).
- **Problem:** after the upgrade, every 0060-style revocation is invalid and is deleted from disk. Admins revoked under 0060 are active again. Chains that 0060 built with two records in the same millisecond (allowed then) are UNLINKED from that point. Records or labels that contain characters L5 now refuses are dropped too.
- **Impact:** this matters only for state already on VEY testnet, but there it is silent.
- **Fix:** list the testnet revocations before the upgrade and re-issue them with the new tool afterwards. Or wipe testnet admin state and re-issue certificates. Note this in the release notes.

### N6 (Low): every API action now counts toward the shared wrong-password lockout
- **Where:** `CairnportAdminService.java:216-231` and `:237`.
- **Problem:** `confirmPassword` uses the same global counter as `unlock`. Anyone holding the API password can send 5 wrong passwords through any admin action (rate limit 30/min) and block the desktop admin from unlocking or acting for up to 1 h, again and again. Lowering the cap from 24 h to 1 h also raises the guessing rate about 24 times, to roughly 24 guesses a day. scrypt and the 12-character minimum keep that acceptable.
- **Fix:** keep separate counters for the API and the desktop, store them on disk, and do not let failed API confirmations lock the desktop. A short-lived token issued by `unlock` and bound to the client (as A1 suggested) would avoid sending the password on every call.

### N7 (Low): the new declaration text silently stops API users' offers
- **Where:** `CairnportDeclarationService.java:50-53`. The wording changed in 0062, and `isAccepted()` compares the text hash. The new gating is in `OpenOfferManager.preventedFromPublishing` and the maker paths.
- **Problem:** every user who accepted under 0061 counts as "not accepted" after the upgrade. Desktop users see the popup again. Daemon and bot users get no prompt: their open offers are quietly no longer republished or refreshed, so they drop off the book, and takes of their offers are refused with "The maker cannot trade at the moment". The only sign is one WARN log line.
- **Impact:** honest API makers lose their offers without notice. Trades already under way are not affected.
- **Fix:** in the API, report the declaration state clearly (for example, return a specific error from `getMyOffers` or post a notification). Republish offers right after the declaration is accepted rather than at the next 30-minute cycle. Mention it in the release notes.

### N8 (Low): declining the declaration does not take down offers that are still being set up
- **Where:** `OpenOfferManager.java:2762-2768`. `deactivateAllOpenOffers` calls `deactivateOpenOffer`, which does nothing unless the offer is AVAILABLE (`:874-886`).
- **Problem:** an offer that is still pending (reserving funds, waiting for the arbitrator's signature) when the user declines is skipped. It may then be published by the place-offer flow once it finishes. Takes are refused, so no trade happens, but the popup's statement that the offers came off the book is wrong for that offer.
- **Fix:** cancel pending offers on decline, or check the declaration before the final `offerBookService.addOffer` in the place-offer path.

## Checked and found sound
- `compute` is deterministic. Each step uses a total order (time, signer, seq, hash), and maps are keyed by record hash. No step depends on the order in which records arrived. `now` matters only through the 10-minute future horizon, which settles within 10 minutes.
- Revoked signers: records outside the kept chain are REVOKED whatever their dates. If any record on the kept chain is missing, the whole kept chain is UNLINKED on that node and nothing is applied out of order. A thief's fork made before the revocation stops counting once the root names the honest head.
- `linkChain`: the fork point and gaps are handled in a single pass with no loops over missing numbers. Records before a fork stay valid.
- Revocation keys and hashes are lower-cased on both sides. `"none"` is handled after lower-casing.
- Declaration gating: no path refuses a trade already under way. Only new InitTradeRequests, availability requests and publishing are gated. Arbitrators are not gated.
- The API password re-check covers every API call that signs (import, market policy, fee policy, generic action). Relay does not need it, because it can only pass on records someone already signed.

## Proof tests

File: `/tmp/rr/haveno/core/src/test/java/haveno/core/cairnport/admin/PocA3Test.java` (copy only).
Command, run from `/tmp/rr/haveno`:

```
./gradlew --no-daemon -q --max-workers=1 -x :core:havenoDeps -x :p2p:test -x :common:test :core:test --tests 'haveno.core.cairnport.admin.*'
```

Result: PocA3Test 6/6 pass and CairnportAdminTest 22/22 pass, on JDK 21.0.13.

| Test | Shows |
|------|-------|
| `revocationCannotBeNarrowed` | N1 |
| `validityDependsOnJvmUnicodeVersion` | N2 |
| `missedRecordCannotBeRelayedLater` | N3 |
| `futureDatedRecordBricksChain` | N4 |
| `backdatingInsideLiveWindowStillRefusesOthers` | M1 is partial |
| `oldCertificatesStillWork` | H1 is partial (superseded certificate; expired certificate through the sync path) |
