# Review A6: Cairnport admin stage 3 (commit b32f66385)

Scope: `/mnt/project-files/admin-user/stage3/stage3.diff`. I read the full sources of `core/.../cairnport/admin/*`, `GrpcCairnportAdminService`, `AdminView` and the s3 tests. I also wrote a temporary PoC test (A6PocTest, 5 cases). It compiled and passed against the commit, confirming P1-P4 and P8. I deleted it afterwards and the tree is clean.

## Verdict

**Reject in the current form.** Approve once P1 and P2 are fixed, and P3 and P4 are fixed or explicitly accepted.

Several parts are good:
- The record and certificate crypto is careful: low-S, header normalisation, and canonical hashing across header encodings.
- `compute()` is deterministic. The order is fixed by createdAt, signer, seq and hash, and I found no order-of-arrival dependence.
- I found no input that makes `compute()` throw. Every value it parses is checked by `validateBody` at `fromProto`.
- Integer arithmetic is safe: minutes ≤ 10080 multiplied as a long, seq ≤ 1e9, createdAt ≤ year 3000.

But two owner requirements fail outright:
- A single stolen admin key can switch a market's pricing mode (P1).
- A single stolen root key can undo fees, confirmation tiers, prices and bans, including changes that two admins co-signed (P2).

---

## Findings

### P1: First FIXED price on a market is a single-admin mode switch, at any price (high)

**Where:** `CairnportAdminState.java:398-401` (`highRisk`, SET_MARKET_POLICY): `cur == null ? mode == Mode.MARKET : cur.getMode() != mode`.

**The rule is inverted for markets with no policy.** With no policy, a market behaves exactly like MARKET mode: sellers set their own price (`CairnportPolicyPricing.checkOfferPolicy`; a null policy and a MARKET policy take the same path). So the real switch is the first **FIXED** record, and the code lets one admin make it. The first MARKET record changes nothing, yet it is the one that waits for a co-signer. The existing test `s3HighRiskRecordsNeedASecondAdmin` asserts this behaviour ("a fixed price change stays a one-admin action").

There is also no price-step limit on a first fixed price: `recentFixedPrices` is empty.

**Attack.** A stolen PRICING key on a market with no policy publishes `FIXED usdPrice=0.00000001` (or 1e9). The PoC applies it at once:

`A6-P1: ... mode=FIXED, usdPrice=1E-8`

Every existing seller offer in that market expires. The market now trades only at the attacker's price until two admins switch it back. The same applies after P2 wipes a market's policies.

**Fix.**
- Treat `cur == null` as MARKET: `return (cur == null ? Mode.MARKET : cur.getMode()) != mode ? ... : null;`
- Update the test.
- Consider also requiring a co-signature for any FIXED price with no previous fixed price in the history (no step anchor).

### P2: One root key can retroactively undo fees, prices, tiers, bans and pauses, including co-signed ones (high)

**Where:** `CairnportAdminState.java:208-215` and `312-331` (revocation by one root, strictest wins, `lastValidHash="none"`); `isVoided` at `:455`.

**What a single root key can do.** One root key may publish ROOT_REVOKE with `lastValidHash=none`. Every record of that admin then becomes REVOKED, and so does every COSIGN the admin made. As a result:
- Fee and tier changes that two admins co-signed fall back to PENDING, then REFUSED. The PoC shows `fee=null tiers=null feeStatus=PENDING` after one root revoked only the co-signer.
- Fixed prices vanish, so the market falls back to "no policy". Combined with P1, the next single PRICING key sets any price.
- Bans are lifted.
- Raised confirmation tiers drop to the defaults (lower).
- Every pause any of the revoked admins signed is voided. That includes co-signed pauses, because `isVoided` triggers on any revocation, even one with a lenient `lastValidHash`.

The honest roots cannot undo this: "strictest revocation counts" and there is no un-revoke. The owner requirement says a single stolen root key must not change fees or lower confirmations. This does both, permanently, until new admins are appointed and every policy is re-made with two signatures.

**Fix (pick one, or combine).**
- **Two roots for retroactive revocation.** A revocation that removes records already in effect (any record after `lastValidHash` that is APPLIED, or that co-signed an APPLIED record) takes that retroactive effect only after `rootThreshold()` roots sign it, via a ROOT_APPROVE_REVOKE or a second ROOT_REVOKE naming the same or a stricter hash.
- **Single-root revocation as a suspension.** Until the second root signs, a single-root revocation only suspends the admin: their PENDING records and future records stop counting, and nothing already applied is undone.
- **Pause voiding.** Only void a pause if the revoked signer's pause record is actually outside the kept chain. Revoking a co-signer alone should not void a pause another non-revoked admin also signed, unless a second root agrees.

### P3: The 72-hour co-signing window is not enforceable; a back-dated COSIGN revives lapsed proposals (medium)

**Where:** `CairnportAdminState.java:427` (window checked on the signer-chosen `createdAt`); `:271-275` (expiry uses the node's `now` for display only).

**Attack.** Admin A proposes a fee of 2%/2%. The team deliberately does not co-sign it, and it shows REFUSED ("not co-signed within 72 hours"). Twenty days later, a stolen key of admin B (any FEES admin with no records dated after the proposal) publishes a COSIGN dated proposal+70 h. It is in-window by createdAt, so the change applies, with `effectiveAt` in the past. The PoC shows `A6-P3: lapsed fee change applied by back-dated cosign: makerFeePct=0.02`.

This is "one stolen key plus a proposal the team rejected", which is effectively one key. Back-dating also lets a single key insert past FIXED prices that make honest later price changes REFUSED in hindsight (the price step is re-checked in history order).

**Fix.** Timestamps chosen by the signer cannot prove "before the deadline", so make rejection explicit and final:
- Add a REJECT/WITHDRAW record. Any admin with the role, or the proposer, can sign it. Once it exists, it kills the target whatever the dates of any co-signature.
- And/or allow one root key to veto a pending record. Vetoing is the safe direction, consistent with one-root revocation.
- At minimum, say in the UI that "lapses after 72 h" is not a guarantee.

### P4: One stolen SAFETY key can end any single-admin pause at once, and the honest admin is then locked out for 24 h (medium)

**Where:** `CairnportAdminState.java:412-415` (RESUME is high risk only if a co-signed pause is in force); `:525-529`; cooldown at `:247-253`.

**Attack.** In an incident, honest admin H pauses ALL for 6 h. A thief holding another SAFETY key publishes RESUME ALL one second later, alone, and it is APPLIED. H cannot pause again for 24 h; the PoC shows `honest re-pause REFUSED`. RESUME has no cooldown, so the thief can cancel every other admin's single pause the same way. Only co-signed pauses resist, and they need a second admin within the window, which is slow in an emergency.

Pausing is the safe direction; resuming should be the harder one.

**Fix.**
- A single-admin RESUME ends only pauses that the resuming admin signed.
- Ending another admin's pause needs a co-signature, or must wait a minimum time (for example 30 min).
- Also do not count a pause that someone else's RESUME ended against the pauser's cooldown.

### P5: A single key can still keep trading paused 25% of the time, and one stolen key can ratchet confirmations to 100 (low)

**Where:** `CairnportAdminRules.java:110-117`; `CairnportAdminState.java:403-408`.

**Pauses.** One stolen SAFETY key can pause ALL for 6 h every 24 h indefinitely, until a root revokes it. Revocation does void the pause, which is the intended response, so this is acceptable only if root response is fast. Options: limit a key's single-signature pauses to one per 7 days, or require a second admin to confirm within 1 h or the pause lapses.

**Tiers.** One SAFETY key can raise tiers alone to `*:100`, about 17 h per BTC release. Undoing it then needs two admins. Consider capping single-admin raises, for example to twice the current value or a lower ceiling.

### P6: An API caller without the admin password can swap a hardware admin's certificate and brick its chain (medium)

**Where:**
- `CairnportAdminService.java:312-315` (`importCert` for external keys: no password, no check of `issuedAt`)
- `GrpcCairnportAdminService.importAdminCert`, which skips `confirmPassword` for hardware keys

**Attack.**
1. Every certificate is public, because it is embedded in each record.
2. A caller holding only the API password imports an **older** valid, unexpired certificate of the same admin key, or an unapproved one a stolen root issued for that key.
3. The admin's next record, signed on the device over a hash they cannot read, carries a certificate issued earlier than the previous one. `chainedTo` makes it UNLINKED, and it occupies that seq number.
4. From then on `checkCanAct` refuses every action ("earlier admin records are missing"). Publishing a new record at that seq would be a fork. The key is unusable until it is re-issued.

**Fix.** In `importCert`, refuse a certificate whose `issuedAt` is lower than the issuedAt of the certificate in this key's newest record, and refuse one that is not yet root-approved (or warn loudly). Require the password for `importCert` and `importExternalKey` wherever a key with a password exists. Show the certificate's issuedAt and approval state in the prepare/sign dialog.

### P7: Hardware signing shows only a hash; a compromised host can substitute the action (medium, design)

**Where:** `AdminCrypto.hardwareMessage` (`"Cairnport admin v1 " + hex(sha256)`); `AdminView.askDeviceSignature`; `CairnportAdminTool.printToSign`.

**Risk.** The device displays 64 hex characters, which no person can check against the intended action. Malware on the admin's computer, or anyone driving PrepareAdminAction over the API, can show "ban offer X" while asking the device to sign PAUSE ALL, RESUME, a 10× price step, a tier raise, a cert swap (P6), or a COSIGN of a different pending record. All of these are single-signature actions. The hardware wallet therefore stops key exfiltration but not misuse through the host.

The same holds for the root tool: `approve-cert` with `--root-pub` prints only a hash to sign. It also does not show `issuedAt` or the issuing root key, and `issuedAt` decides `approvedAt`.

**Fix.**
- Put a short human-readable summary into the signed text, in plain ASCII so devices can display it. For example `Cairnport admin v1 COSIGN fee BTC 0.002/0.003 #<hash>` or `PAUSE ALL 360m #<hash>`. Have nodes rebuild that summary from the record when verifying.
- Or ship an offline verifier that recomputes the hash from the record details.
- Use a dedicated derivation path or account for admin keys. A "Bitcoin signed message" key that is also used elsewhere can be phished into signing the prefix.
- In `approve-cert`, print issuedAt, expiresAt and the issuing root key, and refuse a certificate whose issuer is not a known root key. `err.contains("root key")` also lets through "a root key cannot be an admin key" (`CairnportAdminTool.java:124`).

### P8: A certificate may make another root key an admin key (low)

**Where:** `CairnportAdminCert.java:115` only refuses admin == the issuing root.

**Risk.** Root R1 can appoint root key R2 as an admin (the PoC validates such a certificate). One person or device then holds both a root vote and an admin vote. That blurs the "different keys" assumption behind both multisigs; for example, the holder of R2 could approve a certificate and also co-sign as that admin.

**Fix.** Refuse a certificate whose admin key is any root key (`CairnportAdminRules.isRootKey(adminPubKey)`).

### P9: The root threshold silently drops to 1 on a network with one root key (low)

**Where:** `CairnportAdminRules.java:133` (`Math.max(1, Math.min(2, keys))`).

**Risk.** With one root key, every root-multisig guarantee disappears without a warning. Production has no key list yet, so this will matter at launch.

**Fix.** Use a fixed per-network constant: 2 outside unit tests. Fail closed (and log an error) if fewer keys are configured. Add a release checklist item.

### P10: The UI tells admins a pause holds automatic releases; nothing does that yet, and tiers are not used (medium, until the payments code lands)

**Where:** `AdminView.java:647` ("A pause stops new offers, new trades and automatic releases"), and the pause confirmation text.

**What I checked.** `grep` finds no caller of `isPaused`, `getConfirmationTiers` or `confirmationsFor` outside the admin package. An admin who pauses because of a payment-chain incident will believe releases are held when they are not.

**Fix.** Until the payment watcher honours `CairnportAdminPause.isPaused` and the tiers, change the text to "new offers and new trades". Or block merging stage 3 until that is wired, and add a test that a paused market holds a release.

### P11: Mixed-version and upgrade effects (low / info)

- **Old nodes.** Pre-stage-3 nodes refuse the new record types ("unknown type") and apply SET_FEE_POLICY and other high-risk records from a single admin immediately. They also ignore root multisig. While old makers or arbitrators trade, the 2-of-2 guarantees do not hold network-wide. Enforce a minimum client version for trading (filter) when this goes live.
- **Testnet upgrade.** On the testnet, every existing certificate (issued by the single original root) becomes UNAPPROVED after upgrade. Approval counts only for records dated after it, so all current policies and bans disappear at once. Re-issue or approve certificates before upgrading, or document this.

### P12: Signature encoding details (info)

- **Header range.** `verifyHardware` accepts headers 31-42 and normalises them; this is correct. 27-30 are refused, but `canonicalSignature` also maps them; harmless, because verification rejects them first.
- **r ≥ n.** Not refused. In theory (r+n, s, recId|2) recovers the same key as (r, s, recId) with a different hash, but only when R.x < 2^256−n (probability ≈ 2^-128). Refuse `r >= n` and recId ≥ 2 for completeness.
- **BIP-322.** BIP-322 signatures (some wallets for taproot or segwit) are not supported. The UI should say which wallet and address types work.
- **Network domain.** Records and certificates carry no network id. If a root key is ever reused across networks, certificates and records replay across them. Add the network to the Canon domain before production.

### P13: Blocking work on the JavaFX thread (low)

**Where:** `AdminView.run` (`:942`) runs `publish` on the FX thread. For hardware keys this means:
- `prepare` → `checkCanAct` → `recompute()`, which grows with the permanent log
- `addPersistableNetworkPayload`
- a nested `showAndWait`

During the nested loop the 5 s refresh timer keeps rebuilding panes. The prepared record's `createdAt` is fixed when the dialog opens, so a slow signer produces an older timestamp (up to 30 min); that is harmless.

**Fix.** Run prepare and submit through `runAsync`, as `createAdminKey` already does, and show the dialog in between.

### P14: Smaller items (info)

- **Trailing separators.** `parseTiers` accepts trailing commas and colons (`"100:3,*:5,"`, `"*:5:"`) because `String.split` drops trailing empty strings. Leading zeros are also accepted. None of this is a safety problem, since the parsed values are what count, but the stored text differs from `formatTiers`. Use `split(",", -1)` and `split(":", -1)` for strictness.
- **Pause reason.** The pause reason is admin-written text shown to every user in the refusal message. That is a phishing channel for a stolen SAFETY key. Consider a fixed list of reasons, or a length cap, for the user-facing part.
- **Revoked proposer.** A PENDING record whose signer is later revoked, with `lastValidHash` keeping it, can still be co-signed. Consider dropping pending records of a revoked signer.
- **Pause clocks.** Pause checks use each node's own clock. Near the end of a pause, maker and arbitrator can disagree and a trade init fails; this is acceptable.
- **Prepared map.** It has no size limit, but the rate limit and TTL bound it to about 900 entries.

## Checked and found sound

- **Same key, two certificates.** A COSIGN from the same key with a second certificate is refused (`pendingSigners` is keyed by the signer key).
- **Unapproved co-signers.** A co-signer whose certificate is not approved is UNAPPROVED before the co-signature is considered.
- **Root self-approval.** A root approving its own certificate counts once.
- **Approval binding.** An approval binds `certHash` and `adminPubKey`, and `certHash` covers all certificate fields plus the root key, with the signature header normalised.
- **Malleability.** No third-party malleability: DER must be strict low-S, and the hardware form must be low-S with a normalised header. Re-encoding a hardware signature on a certificate breaks every record over it, because records sign the raw certificate signature.
- **Determinism.** `s3OrderOfArrivalDoesNotMatter` is valid. I found no HashMap-order or `now`-dependent effect on applied state; `now` only affects FUTURE status and how expired pending records are displayed.
- **Exceptions in compute.** None found. Every parse in `compute()` (`Mode.valueOf`, `BigDecimal`, `parseInt`, `parseTiers`, hex, `substring`) is guarded by `validateBody` at `fromProto`, and `relay` and `submitSigned` call `validate` too.
