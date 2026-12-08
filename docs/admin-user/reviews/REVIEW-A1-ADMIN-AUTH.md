# REVIEW A1: Admin authorisation and privilege (patch 0060)

Reviewer: independent AppSec review (A1)
Scope: commit 703b79e19 (`HEAD~1` in /home/claude/up/haveno), mainly `core/.../cairnport/admin/*`, `core/.../cairnport/user/*`, `daemon/.../GrpcCairnport*`, and the hooks in FilterManager, HavenoUtils, OpenOfferManager, CreateOfferService, TradeManager, the proto resolvers and the app setup classes.
Method: manual review. Proof-of-concept unit tests ran in a scratch copy (`/tmp/a1/haveno/core/src/test/java/haveno/core/cairnport/admin/PocA1Test.java`). All 6 PoCs behaved as described below. Nothing in the tree was changed.

## Summary

| ID | Severity | Title |
|----|----------|-------|
| C1 | Critical | A single record with a huge `seq` hangs `CairnportAdminState.compute` on every node, permanently |
| H1 | High | Certificate expiry and certificate replacement are not enforced, because `createdAt` is self-asserted and can be backdated |
| H2 | High | A compromised or revoked admin can void its own pre-revocation history (bans, prices, fees) by forking its chain |
| H3 | High | Root revocations depend on the root key's own hash chain. One duplicated `seq` or one withheld root record un-revokes admins, and only a new release can fix it |
| M1 | Medium | Records are ordered by self-asserted time, so admins can rewrite history, retroactively refuse other admins' prices and bypass the 10x step |
| M2 | Medium | Store growth and CPU: unlimited records per admin, revoked or expired keys can still write to the permanent store, and recompute is O(n²) during sync |
| M3 | Medium | The payload is gated on `TRADE_STATISTICS_3`, so pre-0060 nodes receive an unknown oneof and the network splits during the upgrade |
| M4 | Medium | The fixed-price market policy is enforced only by the maker's own client. The arbitrator does not check it when signing an offer |
| M5 | Medium | The unlocked admin session is shared by every API client, has no absolute lifetime, and the key is not wiped |
| L1 | Low | Fee grace window and the +10 min future skew disagree, so makers get transient refusals. Offers cannot be edited or cloned after a fee change |
| L2 | Low | The unlock throttle lets an API user lock the admin out for up to 24 h, and the counter resets on restart |
| L3 | Low | Root-key override paths: `setTestRootKeys` has no network check (the doc says it has), extra keys are not validated, and the tool's error filter is too broad |
| L4 | Low | Payment-address bans are exact and case-sensitive (upper-case bech32 gets past them) |
| L5 | Low | Unicode bidi and format characters are allowed in labels and bodies, so the audit log can be spoofed. The CSV guard (0061) can be bypassed with `\n` |
| I1-I5 | Info | Hardening notes |

Verdict: **reject in its current form** (approve once C1, H1, H2 and H3 are fixed and M1 to M3 are addressed or explicitly accepted). The cryptographic core is solid. The weaknesses are in how state is derived from the records.

What is done well (checked, no finding): signatures are low-S and strict DER with re-encode equality, so third parties cannot malleate a record into a fork. `Canon` is unambiguous: every field is length-prefixed, the map is sorted and counted, and the cert, record and hash domains are separated. Proto3 rejects invalid UTF-8, so there is no surrogate collision. The record hash is computed from canonical fields, not proto bytes, so unknown proto fields cannot create a second hash. Every network and disk parse goes through `fromProto` and `validate()`. Roles are checked against the type. Root records are limited to `ROOT_REVOKE`. Production networks have no root keys, so the system fails closed. The key file uses scrypt plus AES-GCM with the public key as AAD, owner-only permissions and an atomic write. A non-admin peer cannot forge, replay as new, or reorder records. Replays deduplicate by hash.

---

## C1: One record with a huge `seq` hangs every node, permanently (Critical)

- **Where:** `CairnportAdminState.java:130` (`for (long seq = 1; bySeq.containsKey(seq) || seq <= maxKey(bySeq); seq++)`). `CairnportAdminRecord.java:121` checks only `seq >= 1`, with no upper bound and no check against the signer's existing chain.
- **Attack:** anyone holding any certified admin key publishes one record, for example a `NOTE` with `seq = Long.MAX_VALUE` and any 32-byte `prevHash`. An `AUDITOR`-only admin can do it. So can an admin whose certificate expired (backdate `createdAt` into the window, see H1) and a revoked admin (revocation does not stop a record being parsed, stored or relayed). The record passes `fromProto`, is stored and relayed by every node, and is persisted.
- **Effect:** `compute()` loops up to `Long.MAX_VALUE`, and `Collections.max` runs on every iteration. At `MAX_VALUE`, `seq++` overflows to `MIN_VALUE` and the loop never ends. `recompute()` is `synchronized` and runs on the UserThread, which is the JavaFX thread on desktop: on startup, on every arriving record and every 60 s. Every node on the network hangs, and hangs again on every restart because the record is reloaded from `CairnportAdminRecordStore`. The root key cannot undo it, because the chain loop runs before revocations are applied. Recovery needs a new release plus a store wipe. Even a moderate value (seq around 2^35) costs hours of CPU per recompute.
- **PoC:** `PocA1Test.hugeSeqHangsCompute`. `compute()` was still running after 5 s with one record.
- **Fix:**
  1. Iterate only over the sequence numbers that exist: walk `bySeq` in order and stop at the first gap. The rest are UNLINKED, which takes O(k).
  2. Bound `seq` in `validate()`, for example `seq <= 1_000_000`.
  3. At P2P acceptance (in addition to `validate()`), refuse a record whose `seq` exceeds the highest stored `seq` for that signer + 1 + a small slack. Also refuse records from signers revoked at that seq (see M2).
  4. Add a regression test with `Long.MAX_VALUE` and with a gap of 10^9.

## H1: Certificate expiry and certificate replacement are not enforced (High)

- **Where:** `CairnportAdminRecord.java:133` checks `createdAt` only against the certificate's window, and `createdAt` is chosen by the signer. `CairnportAdminState.compute` has no lower bound relative to `now` and does not compare the certificate with `now` at all. The only time constraint is `createdAt >= prev.createdAt` (`CairnportAdminState.java:135-136`). `certProblem` in `CairnportAdminService` is a client-side courtesy check.
- **Attack:** after the certificate has expired, the admin (or whoever holds the old key) signs new records dated inside the old window, at or after the last record's `createdAt`.
  - A `BAN_NODE`, `BAN_OFFER` or `BAN_PAYMENT_ADDRESS` applies indefinitely.
  - A price or fee policy becomes current if no other admin has published a later one.
  - Combined with M1, it can retroactively get other admins' price changes REFUSED.

  The same applies to role reduction. If the root re-issues a certificate with fewer roles, the admin keeps attaching the old certificate (any certificate for the key is accepted) for as long as `createdAt` can be placed inside the old window. Either way, the only real way to remove an admin is a revocation (and see H2 and H3 for how revocations fail).
- **PoC:** `PocA1Test.expiredAdminBackdates`. A ban dated inside a certificate that expired a year earlier is applied.
- **Fix:**
  - Make time objective at the point of entry. A node accepts a new record from the network only if `createdAt` is within ±N minutes of the receiving node's clock, as Haveno's `DateTolerantPayload` does. Keep accepting older records already in the store or from initial sync only if they were first seen inside the tolerance, or store a first-seen time. Records outside the tolerance are not relayed.
  - In `compute`, ignore a record whose `createdAt` is earlier than `prev.createdAt` or than the newest `createdAt` across all admins minus a tolerance.
  - Give certificates a serial and have a newer certificate (higher `issuedAt`) for the same key supersede older ones: a record must carry the newest certificate the node knows for that key, or the state ignores records signed under a superseded certificate after the newer one's `issuedAt`.
  - Treat `expiresAt < now - tolerance` with no prior record as a reason to refuse the record at P2P acceptance.

## H2: A revoked or compromised admin can void its own past (High)

- **Where:** `CairnportAdminState.java:123-140`. Two records with the same `seq` mark that seq **and everything after it** FORKED, whatever the revocations say.
- **Attack:** a key is compromised, or an admin is fired. The root revokes it with `lastValidSeq = L`, meaning records 1..L stay valid. The key holder then signs a second record with `seq = 1` (or any `s <= L`), dated inside the certificate window. All of that admin's records from `s` onward are FORKED. Their bans disappear (scammer nodes, offers and addresses are unbanned) and their price and fee policies stop applying, so state reverts to older or built-in values. This can be done at any time in the future with a single record, and the root cannot prevent it. The design comment says forks void later records "because the chain can no longer be trusted", but once the root has issued a revocation, the root has said which records it trusts.
- **PoC:** `PocA1Test.revokedAdminVoidsOwnHistory`. A ban at seq 2 under a revocation with `lastValidSeq=2` is undone by a seq 1 fork made after the revocation.
- **Fix:** put the hash of the last valid record (`lastValidHash`) in `ROOT_REVOKE`. For a revoked signer, take the trusted chain to be the one ending at `lastValidHash`, walking backwards, and ignore every other record from that signer, forks included. Also consider whether a fork from a non-revoked signer should void only records from the fork point on that are *not* ancestors of a root-pinned hash. At minimum, never let records dated after a revocation's `createdAt` affect a revoked signer's pre-revocation records.

## H3: Root revocations depend on the root's own chain (High)

- **Where:** `CairnportAdminState.java:145`. Revocations are taken only from `linked` records, and root records follow the same chain and fork rules. `CairnportAdminTool.java:90-91`: the operator types `--seq` and `--prev-hash` by hand, read from some node's audit log.
- **Attack and failure modes:**
  1. The root operator retries a revocation, or reads a stale or eclipsed audit log, and issues two `ROOT_REVOKE` records with the same `seq`. They have different `createdAt`, so they have different hashes. The root chain is now forked from that seq on: **every revocation from that seq on is ignored, forever**, and revoked admins act again. A fork cannot be repaired, and the only root key is compiled in, so the fix needs a release.
  2. A peer that withholds root record `k` from a node (an eclipse attack, or a GetData response truncated by store spam, see M2) disables revocations `k+1...` on that node, while other nodes apply them. Nodes then disagree on whether an admin is revoked.
  3. A compromised root key can likewise fork its own chain to cancel all past revocations. That is outside the threat model only if a root compromise is accepted as total.
- **PoC:** `PocA1Test.rootForkUnrevokes`. With two seq 1 revocations, the revoked admin's ban applies.
- **Fix:** make `ROOT_REVOKE` stand-alone. Apply every valid root-signed revocation whatever its chain status (forked, unlinked), taking the minimum `lastValidSeq` (or `lastValidHash`, see H2). Keep `seq` and `prevHash` for display only. Have the tool fetch the root's chain head from the node over gRPC and refuse to reuse a `seq`. Plan for root key rotation and a threshold of several root keys (see I2).

## M1: Ordering by self-asserted time lets admins rewrite history (Medium)

- **Where:** `CairnportAdminState.java:155` sorts by `createdAt`, then by hash. `:198` (`lastFixedPrice` in time order). `CairnportAdminService.java:308` (`createdAt = max(now, prev.createdAt)`).
- **Problems:**
  - (a) A `PRICING` admin B backdates a record between admin A's records. A's later price change can then become REFUSED under the 10x step rule, retroactively, and the current price changes to B's backdated value (`PocA1Test.backdatedPriceRefusesLaterRecord`: A's 10 → 90 becomes REFUSED after B inserts 1, and the current price is now 1).
  - (b) The step limit applies per record, not per unit of time. A chain of records in the same millisecond multiplies the price by 10^k (`PocA1Test.stepLimitChained` reached 10^6 in one ms).
  - (c) An admin's records in the same millisecond are applied in **hash** order, not `seq` order. Two quick actions, or a burst after the clock stepped back (every record pinned to `prev.createdAt`), can apply UNBAN before BAN, or price A after B, which reverses what the admin intended.
  - (d) The state is never final. Any late-arriving record can change past "facts", including the fee history the arbitrator's grace logic relies on.
- **Fix:** sort by `(createdAt, signer, seq)`, and require strictly increasing `createdAt` within a chain (`publishLocked`: `max(now, prev+1)`). Use the tolerance on entry (H1) so backdating is bounded. Apply the price step against a time window (for example at most 10x per 24 h measured from the oldest price in force inside that window), not just against the previous record.

## M2: Store spam and quadratic recompute (Medium)

- **Where:** `CairnportAdminService.java:108` runs a full `recompute()` for **every** arriving record. `compute` is O(n log n) plus building the audit log. No per-signer limit exists. Records from revoked or expired signers are still accepted, stored and relayed (status REVOKED or FUTURE, but kept forever). The record size limit is 8 KB.
- **Attack:** any admin key, including a revoked one or an expired one using backdating, publishes 10^5 to 10^6 records of 8 KB each. Every node stores them forever, initial sync triggers O(n²) recomputes, `GetAuditLog` replies exceed the gRPC message limit, and GetData responses truncate. Truncation feeds H3(2): missing chain links mean nodes disagree about the state.
- **Fix:** debounce recompute (one coalesced run per 1 to 2 s). At acceptance, refuse records from signers revoked at that seq, records that cannot link to a known chain head (allowing a small window), and records beyond a per-signer per-day quota. Paginate `GetAuditLog`. Make `compute` incremental, or cache per-signer chain results.

## M3: Capability gating uses `TRADE_STATISTICS_3` (Medium)

- **Where:** `CairnportAdminRecord.java:181-182`.
- **Problem:** every Haveno or Cairnport node advertises `TRADE_STATISTICS_3`, so pre-0060 nodes receive the new oneof case 60 in GetData responses and broadcasts. Their `CoreProtoResolver.fromProto` throws `ProtobufferRuntimeException`, which `GetDataResponse` does not catch (it catches only `InvalidPersistableNetworkPayloadException`) and which `Connection` treats as an exception. Their sync with patched peers fails or connections drop. The network splits until every node has upgraded, and a single admin record is enough to trigger it.
- **Fix:** add a new `Capability.CAIRNPORT_ADMIN_RECORDS` and require it, so that old peers are never sent these payloads.

## M4: The fixed-price policy is enforced only by the maker's client (Medium)

- **Where:** `CreateOfferService.java:161-166,223-226`. `OpenOfferManager` (arbitrator `processSignOfferRequest`, around line 2020 onwards) does not check the market policy, the margin, or `extraData["cairnport.policy"]`. Nothing else reads `CAIRNPORT_POLICY_KEY`.
- **Attack:** a modified client posts a fixed-price or non-zero-margin offer on a FIXED market. The arbitrator signs it and takers can take it. Offers made under an earlier policy also stay valid indefinitely after the policy changes.
- **Fix:** in the arbitrator's sign-offer path (and on the taker side), refuse an offer on a FIXED market unless it is market-based with margin 0 and `cairnport.policy` equals the current policy hash or one in force within a grace window (as in the fee logic). If that enforcement is deferred to the payments patch, record it as a known gap.

## M5: The admin session model (Medium)

- **Where:** `CairnportAdminService.java:192-229` and `:313`. `GrpcCairnportAdminService` exposes `publish` for any type to any API client.
- **Problems:**
  - Once the admin is unlocked (from the desktop or the API), every holder of the API password can sign admin actions without knowing the admin password.
  - Each publish refreshes `lastUse`, so a client that publishes a `NOTE` every 14 minutes keeps the session alive forever. There is no absolute session lifetime.
  - `importCert` (`:238`) calls `requireUnlocked()` without `maybeIdleLock()` first.
  - `lock()` drops the reference but does not wipe the `ECKey`, which stays in heap until garbage collection.
  - The password travels as a `String` over the (plaintext, localhost) gRPC channel.
- **Fix:** require the admin password, or a short-lived token issued by `unlock` and bound to the calling client, on every mutating admin call. Add an absolute lifetime (for example 60 min). Call `maybeIdleLock()` in `importCert`. Clear the private key bytes where bitcoinj allows it. Document that the API must not be exposed beyond localhost without TLS.

## L1: Fee grace and future skew (Low)

- **Where:** `CairnportFees.java:67-71` versus `CairnportAdminState.java:157` (records up to `now + 10 min` are applied).
- **Problem:**
  - A fee record dated up to 10 minutes ahead is already current on the maker's node, but the arbitrator's `acceptedFeePcts` excludes `effectiveAt > now`. Makers are refused until that time arrives, and a clock difference has the same effect.
  - Offers signed under an old fee keep that fee forever, because Haveno offers do not expire.
  - `CreateOfferService.java:320` (clone) and `CoreOffersService.java:419` (edit) compare against the current fee exactly, so after any fee change existing offers can no longer be edited or cloned.
  - The grace logic itself is correct: it accepts the fee in force at the start of the window, or the built-in fee, plus every fee that took effect during the window.
- **Fix:** use the same horizon in both places (accept `effectiveAt <= now + MAX_FUTURE_SKEW_MS`), or do not apply future-dated records in the state. Let clone and edit use `acceptedFeePcts`. Decide whether old-fee offers should be re-checked on re-sign or republish.

## L2: Unlock throttle (Low)

- **Where:** `CairnportAdminService.java:192-213`.
- **Problem:** the throttle is global and held in memory. A caller with the API password can repeatedly send wrong passwords and lock the real admin out for up to 24 h. Restarting the daemon resets the counter. The real protection against guessing is scrypt plus the 12-character minimum, which is acceptable.
- **Fix:** persist the counter. Throttle per client, or desktop and API separately. Show the lockout on the desktop with an override that needs local presence.

## L3: Root-key override paths (Low)

- **Where:** `CairnportAdminRules.java:62-83`. `CairnportAdminTool.java:80`.
- **Findings:**
  - `setTestRootKeys` is documented as "VEY_TESTNET only" but has no network check. It is honoured on any network whenever `-Dcairnport.unitTest=true` is set and in-process code calls it. That is not reachable remotely, but it is a trap. Move it to a test fixture, or also require `Config.baseCurrencyNetwork() == VEY_TESTNET` and `looseningAllowed()`.
  - `-Dcairnport.adminRootPubKeys` is correctly gated by `looseningAllowed()` (VEY_TESTNET plus `cairnport.testHarness=true`). It affects only the local node: other nodes still refuse records signed with the added key. But VEY_TESTNET is currently the only network with admin keys, so treat it as production. Validate the entries (66 hex characters, a valid point) and log the added keys at WARN.
  - The tool's `issue-cert` ignores any `validate()` error containing "root key". That also swallows "a root key cannot be an admin key", so the tool will print such a certificate. Nodes refuse it, but match the exact message instead.

## L4: Payment-address and node bans are easy to evade (Low)

- **Where:** `FilterManager.java` (the hook in `arePeersPaymentAccountDataBanned`). `CairnportAdminRules.java:143`.
- **Problem:** the match is exact and case-sensitive. A bech32 BTC address written in upper case is the same address but is not matched. Node bans match the exact `host:port`, and a new onion address gets past them (an inherent limitation).
- **Fix:** normalise addresses per chain (lower-case bech32, decode to the script or public key) both when banning and when matching.

## L5: Spoofing text in the audit log (Low)

- **Where:** `CairnportAdminRules.java:91` (`isPrintable` excludes only ISO control characters).
- **Problem:** bidi overrides (U+202E), zero-width characters and look-alike characters are allowed in labels, notes and reasons, so an admin can make audit entries display misleadingly. In 0061, `AdminView.csv()` uses `matches("^[=+\-@\t\r].*")`, which fails for values that contain `\n`, so a value such as `"=HYPERLINK(...)\nx"` is not neutralised. Labels can start with `=` and contain `\n`.
- **Fix:** reject Unicode categories Cf, Cs, Co and Cn, and line and paragraph separators, except `\n` in free text. In the CSV guard, check only the first character (`!v.isEmpty() && "=+-@\t\r".indexOf(v.charAt(0)) >= 0`).

## Info

- **I1:** `CairnportAdminState` getters (Lombok `@Getter`) return the live `HashSet` and `TreeMap` objects to FilterManager, gRPC and the UI on other threads. Return unmodifiable views. There is a lock-order hazard: `publishLocked` takes `keyLock` and then the service monitor (via `recompute`), and a state listener that ever calls `getStatus()` synchronously would deadlock. The desktop listener currently uses `Platform.runLater`, so it is fine today.
- **I2:** There is a single compiled-in root key, with no rotation and no M-of-N threshold. A root compromise is unrecoverable without a release. Consider a 2-of-3 root, or a root revocation list shipped in releases. Production networks currently have no root keys, which fails closed (good). Do not reuse the VEY_TESTNET key in production.
- **I3:** The sign-up declaration (`CairnportDeclarationService`) is enforced only by the client. A modified client skips it, and arbitrators do not check it. That is acceptable for a legal attestation, but should not be described as a control.
- **I4:** A ban that arrives mid-trade triggers Haveno's `ApplyFilter` on later protocol steps, and the two peers and the arbitrator may see the ban at different moments. This is the same as Haveno's filter, but admins should be told about it.
- **I5:** Admin powers here are logging only for `DISPUTE_DECISION` and `RECOVERY_APPROVAL`: nothing reads them to authorise payouts. Keep it that way, or bring them under the same review as C1, H1, H2 and H3 before anything consumes them.

## Verdict

**Reject** as it stands. C1 lets any admin key that was ever issued, including an expired, revoked or AUDITOR-only one, permanently freeze every node on the network with one record. H1 to H3 mean that expiry, role reduction and revocation (the levers the root has against a bad or compromised admin) can each be bypassed or undone. After fixing C1, H1, H2 and H3, and fixing M3 or accepting it for the rollout, the patch would be **approve with fixes** for M1, M2, M4 and M5 and the Low items.

### PoC excerpt (C1)

```java
CairnportAdminCert c = CairnportAdminCert.issue(root, k.getPubKey(), "a", EnumSet.of(AdminRole.AUDITOR), T0 - DAY, T0 + DAY);
CairnportAdminRecord r = CairnportAdminRecord.fromProto(CairnportAdminRecord.create(k, c, Long.MAX_VALUE, new byte[32], T0,
        AdminRecordType.NOTE, Map.of("text", "x")).toProtoRecord());   // passes validation
CairnportAdminState.compute(List.of(r), T0);                            // never returns
```
