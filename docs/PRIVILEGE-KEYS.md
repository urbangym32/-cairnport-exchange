# Cairnport privilege keys (retired)

Haveno trusts a short list of "privilege" public keys for four actions: registering an arbitrator, publishing a
filter (banned offers, nodes, seed nodes or payment methods), publishing an alert or update notice, and sending a
private notification to a user. Whoever holds a matching private key can do all four, alone, in software.

**On Cairnport networks no privilege key does any of this any more** (second sweep P-1, EP-1, N-3, and review R4).
The single key is replaced by co-signed admin records on hardware keys; see `ADMIN-GUIDE.md`, "Arbitrators, filters
and alerts". This page says what replaced the key, what is left of it, and how to retire it.

## What replaced it

| Action | Before | Now |
| --- | --- | --- |
| Admit an arbitrator | one privilege key; the raw private key was sent to the arbitrator node over gRPC | the arbitrator's identity (`host:port` and the hash of its signature key) is pinned in the build (`CairnportGovernance.PINNED_ARBITRATORS`) **and** a co-signed `ARBITRATOR_ADD` admits it (two ARBITRATORS admins) |
| Remove an arbitrator | one privilege key | `ARBITRATOR_REMOVE` (see "Removing arbitrators" below), or a build that no longer pins it |
| Filter | one privilege key; seed and node bans persisted to the config file | the filter applies only while a co-signed `FILTER_APPROVE` names its hash and its readable content (two FILTERS admins); a co-signed `FILTER_REVOKE` withdraws it |
| Alert or update notice | one privilege key | the alert shows only while a co-signed `ALERT_APPROVE` carries its exact text, kind, version and date (two ANNOUNCEMENTS admins); a co-signed `ALERT_REVOKE` withdraws it. Alert text may carry no link, domain or address at all |
| Private notification | one privilege key | not accepted at all |

`RegisterDisputeAgent` refuses any registration key on these networks: the arbitrator node registers without one and
logs the identity to pin and admit. Mediators and refund agents cannot register.

## Removing arbitrators (review R4, P-1)

If removal were as easy as one signature, one stolen or rogue ARBITRATORS key could remove every arbitrator. With no
arbitrator left, every offer disappears from every book and no trade can start until two admins admit them again.
So:

- **One admin, one arbitrator.** One admin may remove an arbitrator alone, and has at most one such removal in force
  at a time. The limit counts what is in force, not dates, because the signer chooses a record's date. The admin's
  allowance comes back only when that arbitrator is admitted again.
- **A floor.** Removing an arbitrator when fewer than two would be left (`MIN_ARBITRATORS_AFTER_SINGLE_REMOVE`) always
  needs a co-signer. So does any removal beyond the admin's one.
- **Co-signed removals** (two ARBITRATORS admins on hardware keys) have no such limit. That is deliberate: two admins
  can also admit arbitrators.
- **Open trades still finish.** A trade keeps the arbitrator key it was made with, so a removed arbitrator can still
  rule on its open disputes and co-sign their payouts. Only the desktop's "verify a ruling signature" tool looks
  arbitrators up in the current list, so it cannot check a removed arbitrator's ruling. Check that one by hand
  against the arbitrator key recorded in the trade.

So that removals cannot halt trading, **pin and admit at least three arbitrators before mainnet**. With one or two,
the floor means that only two admins together can remove any of them.

## "Hardware key only": what a node can and cannot check

Governance records (`ARBITRATOR_ADD`, `ARBITRATOR_REMOVE`, `FILTER_APPROVE`, `FILTER_REVOKE`, `ALERT_APPROVE`,
`ALERT_REVOKE`, `VEY_CHECKPOINT`) and their co-signatures count only when both of these hold:

1. **The signature is a device-format signature** over the readable v2 line: a 65-byte Bitcoin "signed message"
   signature (`AdminCrypto.isMessageSignature`). This is a **format check only**. Anyone who holds a *software* copy
   of an admin private key can make that format with any Bitcoin message signer. It does not prove that a hardware
   device signed.
2. **The admin's certificate carries `DEVICE_KEY`.** This is the root keys' signed statement, made in the key
   ceremony and shown in the certificate summary that two root keys sign on their devices, that the admin key was
   generated on a hardware device and never left it.

Nothing a node sees can prove where a private key was made. So "hardware only" is exactly as strong as the ceremony
that issues `DEVICE_KEY` certificates (`KEY-CEREMONY.md`). The barrier a node actually enforces is the
**co-signature**: every governance action needs two different admins with the role. A stolen software key still needs
a second, independent admin.

Root holders: issue `DEVICE_KEY` only after you have watched the key being generated on the device (the device shows
the public key; compare it with the certificate). Never issue it for a key that was imported into a device, or made
on a computer.

## The old privilege key must be retired

Nodes running a build from before this change (before patch "replace the single privilege key with co-signed
hardware admin records") **still trust the old key** `02a38b52…825967` (VEY_TESTNET) for arbitrators, filters
(including seed-node bans that they persist to their config file), alerts and private notifications. Until no such
node is left, whoever holds that private key can still reach those users. Retire it in one recorded ceremony:

1. **Force old versions off first.** With the old key, publish one last filter whose only setting is
   `disableTradeBelowVersion` set to the first version with this change (no bans, no node lists). Old nodes then
   refuse to trade until they upgrade. Two people take part: one signs, one reads the filter on screen before it is
   published, and both sign the ceremony record.
2. **The same on new nodes.** New nodes ignore filters signed with that key. Publish the same minimum version as a
   Cairnport filter and have two FILTERS admins approve it (`FILTER_APPROVE`, co-signed), so new and old nodes agree.
3. **Destroy the key.** Wipe every copy of the private key: the file on the test machine
   (`/home/claude/p5/secrets/cairnport-testnet-privilege.key`), backups, password managers and hardware tokens.
   Write down who destroyed which copy, and when, in the ceremony record that the two people sign. Use a secure wipe
   for files, or destroy the medium.
4. **Ship the next releases with a minimum version** that keeps excluding the old builds, so a copy of the key that
   escaped destruction reaches no user.

Until step 3 is done, treat the old key as a root key: offline, its own holder, and every use watched by a second
person.

There is no VEY mainnet yet. Mainnet builds never trust any privilege key, so there is nothing to retire there. Do
not make a new privilege key for mainnet.
