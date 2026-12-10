# Cairnport admin guide

Cairnport has no central server, so admin power is a signature, not a website login. This guide covers who can do
what, how an admin is appointed and removed, and where every action is recorded.

## Who holds what

| Key | Where it lives | What it can do |
| --- | --- | --- |
| Root key (two or more) | A hardware wallet, or an offline computer with an encrypted file (`CairnportAdminTool keygen`) | Appoint admins (certificates) and revoke them, together with a second root key. Nothing else. |
| Admin key | A hardware wallet (recommended), or the admin's own computer encrypted with the admin password (`cairnport-admin/admin-key.json` in the data folder) | Sign admin actions allowed by the roles in the admin's certificate. |

The root public keys are compiled into the app (`CairnportAdminRules`). An admin certificate lasts at most 400 days.

**Two keys for anything that matters.** The network needs two different root keys to appoint or remove an admin,
and two different admins to make a high-risk change (see "Co-signing" below). One stolen key, root or admin, cannot
on its own appoint admins, change fees, switch a market between fixed and market price, lower confirmations, or
pause trading for long.

## Roles

| Role | Actions |
| --- | --- |
| PRICING | Fixed USD price and the fixed-or-market switch per market (VEY/BTC, VEY/XMR) |
| FEES | Cairnport maker and taker fee per market (0% to 2%) |
| DISPUTES | Record dispute decisions (payouts are made in the dispute screen of an arbitrator node) |
| MODERATION | Ban and unban offers, nodes and BTC/XMR payment addresses |
| RECOVERY | Record stuck-trade recovery approvals (`tools/recover_trapped.py`) |
| SAFETY | Emergency pause and resume (see "Emergency pause") |
| AUDITOR | Notes only |

Confirmation tiers need the PRICING role.

Every admin may add a note.

## Appointing an admin

1. The new admin starts the app with `-Dcairnport.adminUi=true`, opens **Admin**, and creates an admin key with a
   password of at least 12 characters. The app shows the admin's public key.
2. The root key holder runs, on the offline computer:

       java -cp daemon-all.jar haveno.core.cairnport.admin.CairnportAdminTool issue-cert --dir ROOT_DIR \
            --admin-pub <ADMIN_PUBLIC_KEY> --label "Name (role)" --roles PRICING,FEES --days 90

   and sends the printed certificate to the admin and to a second root key holder.
3. The second root key holder checks the certificate (the tool prints its label, key, roles, dates and issuing root
   key) and approves it. The approval names the certificate in readable form (`label=... roles=... key=... from=...
   until=...`, review R-8), and a hardware root key shows that text on its screen: check it there.

       java -cp daemon-all.jar haveno.core.cairnport.admin.CairnportAdminTool approve-cert --dir ROOT2_DIR --cert <CERTIFICATE>

   The printed record is pasted into **Admin > Admins > Send a root record** on any node (or `RelayAdminRecord`).
   Until it arrives, nodes refuse the certificate ("1 of 2 root keys"), and only records signed after the approval count.
4. The admin unlocks the Admin section and imports the certificate. This publishes the admin's first record
   (`ADMIN_ACTIVATED`), so the appointment is in the audit log.

## Removing an admin

The root key holder signs a revocation. `--last-valid-hash` is the record hash (Audit log, CSV export column
`record_hash`) of the admin's last record that should still count. Only that record and the records before it in
the admin's chain keep counting; anything else the admin signed, before or after, under any date and even as a
second record with an old number, is ignored by every node. Use `none` to void every record of that admin.

    java -cp daemon-all.jar haveno.core.cairnport.admin.CairnportAdminTool revoke --dir ROOT_DIR \
         --admin-pub <ADMIN_PUBLIC_KEY> --last-valid-hash <RECORD_HASH|none> --reason "laptop lost"

A revocation counts only when two different root keys back it. The second root key holder runs the same command with
the same `--last-valid-hash`, or a stricter one (an earlier record, or `none`). A revocation backed by only one root key
shows as "revocation waiting for another root key" in the Admins tab; meanwhile it only ends that admin's one-admin
pauses, so a single stolen root key can do no more than that.

Each root record stands on its own, so revocations do not need to be made in order. If one admin is revoked more
than once, the strictest revocation counts (the one that keeps the fewest records), so a mistake can be corrected by
a stricter revocation but never loosened. A revocation that names a record a node does not have yet voids all of
that admin's records on that node until the record arrives.

**Retire an admin by revocation, not by letting the certificate lapse.** With no central server, nodes cannot prove
when a record was really signed. Someone who holds an admin key whose certificate has expired can still sign records
dated inside the old validity window, and every node takes them in (within the limits under "What nodes take in"; review R-2:
nodes no longer judge records by their own clock, so that every node holds the same records). So when a certificate
expires or the person stops being an admin, always revoke the key at its last record. The Admins tab shows such keys as
"EXPIRED, NOT REVOKED".

There is no way to take a role away from an admin key: revoke the key and issue a new certificate, with the
smaller set of roles, for a new key.

Paste the printed record into **Admin > Admins > Send a root record** on any node, or send it with the API
(`RelayAdminRecord`).

## Hardware keys

A root key or an admin key can stay on a hardware wallet that signs Bitcoin messages ("Sign message"). The key
never leaves the device; the node keeps only the public key.

- **Admin:** in **Admin**, choose "Hardware key" and paste the device's public key (hex, compressed). For each action
  the app shows the line to sign, for example

      Cairnport admin v2 | PAUSE minutes=360 scope=ALL | admin Dave (safety) | seq 12 | 2026-12-20T10:00:00Z | <64 hex>

  Sign it on the device with "Sign message" and paste the base64 signature back. Over the API: `ImportHardwareAdminKey`
  (with a `password` of at least 12 characters), then `PrepareAdminAction` and `SubmitSignedAdminAction`; both need that
  password in `admin_password`, so the API password alone cannot get actions prepared or submitted for the device.
  `PrepareAdminActionReply.summary` is the readable part of the line.
- **Setting the hardware key's API password (review R-10).** The device has to approve the password, so whoever holds
  only the gRPC API password cannot set or replace it. Two steps: call `ImportHardwareAdminKey` with `pub_key` and
  `password`; the reply's `text_to_sign` reads

      Cairnport admin API password | key <16 hex> | set <32 hex> | replaces <16 hex|none>

  Sign it on the device with "Sign message", then call `ImportHardwareAdminKey` again with the same `pub_key` and
  `password` and the signature in `signature`. The key shown must be your device's key; `replaces` is `none` the first
  time. The text to sign is valid only until the next request for one and while the node runs. A node that already
  holds a different admin key refuses the import, and an existing key is never overwritten. A hardware key registered
  before this release has no API password: set one in the same two steps.
- **Root key:** run `CairnportAdminTool` with `--root-pub HEX` instead of `--dir`. It prints the action ("Action: ...")
  and the line to sign, and a time; run the same command again with `--at TIME --signature BASE64` to get the
  certificate or record.
- **Read the device screen (review B-6).** The line holds the action, every field that matters (free text such as a
  reason or note is left out), the admin, the record number and the date in UTC; anything outside plain ASCII is shown
  as `\uXXXX`. Nodes check that the signed line matches the record exactly, so a signature on a different line is
  useless. Before you confirm on the device, compare its screen with what you meant to do, not with what the computer
  shows: a compromised computer can show you one thing and send the device another, and the device screen is the only
  part it cannot fake.
- **Co-signatures and approvals on the device (review R-8).** A `COSIGN` line shows what is co-signed, for example
  `COSIGN of [FEE_POLICY market=BTC makerFeePct=1.0 ...] target=<16 hex>`, and a root approval shows
  `ROOT_APPROVE_CERT [label=... roles=... key=... from=... until=...] cert=<16 hex>`. Nodes check that the readable
  part matches the record or certificate it names, so a co-signature cannot be shown as one change and count for
  another. Read the part in brackets before you confirm.
- **Length limit (review R-8).** The device shows a message of at most 640 characters; beyond that the Ledger Bitcoin
  app shows only a hash, which would be signing blind again. The node and `CairnportAdminTool` refuse to prepare a
  longer line, and other nodes refuse a v2 record whose line is longer. Keep labels short; a reason or note is not part
  of the line.
- **The old hash-only line (review B-6, R-9, R2 H-1/H-2).** Nodes refuse every hardware signature over the old
  hash-only line (`Cairnport admin v1 <hash>`), on every network and whatever the record's date: admin records,
  co-signatures, root approvals, revocations and certificates alike. The device showed only a hash, so such a
  signature could have been made blind, and its date is the signer's choice. There is no VEY mainnet yet, so v1
  signatures exist only on test networks; refusing them everywhere means every node, new or upgraded, holds the same
  records. On VEY_TESTNET a stored v1 record is dropped when the node starts; an admin whose chain contains one is
  re-appointed with a new key (and a certificate signed over the v2 line).
- All nodes must run this release before a hardware admin key signs a v2 record: older nodes do not know the v2 line
  and drop such records.

## Co-signing

These changes wait as PENDING until a different admin, with the role the change needs, co-signs them within 72 hours.
The change applies from the moment of the co-signature:

- fee changes;
- switching a market between fixed and market price (a market with no record yet counts as market price, so the
  first fixed price needs a co-signature; later fixed prices on a fixed market do not, unless one admin alone moves the
  price more than 10 times away from the last fixed price another admin set or co-signed);
- the first confirmation tiers on a market, tiers that lower any confirmation count, and tiers above 12 BTC or 30 XMR
  confirmations;
- a pause longer than 6 hours;
- ending a co-signed pause, or another admin's pause.

The pending list is in **Admin > Safety** and in `GetAdminPolicies` (`pending`). Co-sign there, or with
`AdminAction` type `COSIGN`. Read what you co-sign: your signature makes it count. The co-signature carries a readable
summary of the change (see "Hardware keys"), and nodes refuse it if the summary does not match the change.

## Emergency pause

An admin with the SAFETY role can pause new trading on one market (`BTC` or `XMR`) or on all (`ALL`):

- alone: up to 6 hours, once in 24 hours per admin;
- with a co-signature: up to 7 days.

While paused, nodes refuse to create, sign or take offers on that market. Trades already running are not stopped;
the payments code holds automatic releases during a pause (crypto payments stage 5). A pause ends by itself; the
admin who started a one-admin pause can end it early, anyone else needs a co-signature. Each pause is a record in
the audit log with its reason.

## Confirmation tiers

Bigger trades wait for more BTC or XMR confirmations before automatic release. Tiers are set per market as
`upTo:confirmations,...,*:confirmations`, where `upTo` is the trade's payment amount in sat (BTC) or piconero (XMR),
for example `1000000:3,10000000:6,*:12` on BTC. Rules: 1 to 10 tiers, amounts and confirmations rising, the last tier
open-ended, at least 3 (BTC) or 10 (XMR) confirmations and at most 100, and amounts at most 9223372036854775806
(review B-2: a larger amount made the payment watcher fall back to the defaults). If a node ever finds the admin tiers
unusable, it keeps the stricter of the defaults and the last valid admin tiers; it never falls back to weaker ones. One admin may raise tiers up to 12 BTC or 30 XMR
confirmations; anything else needs a co-signature.

## The audit log

Every admin action is a signed record kept for ever by every node (an append-only network store).

**What nodes take in (review B-1, R-2).** Every node decides from the records alone, never from its own clock, so a
node that joins late holds the same records as one that saw them arrive. A node stores (and so relays) an admin record
when its certificate has been approved by two root keys (records of any date inside the certificate's validity), the
key is not revoked by two root keys (or the record is one the revocation keeps: `--last-valid-hash` and the chain
before it), and the record is dated at most 10 minutes ahead. This is why an admin who leaves must be revoked (see
"Removing an admin"). Limits: at most 2 records with one number per admin (3 when a later record or a revocation names
the third), 100 records per admin per day (by record date), 5,000 per admin in all, 100,000 admin records in total.
Root records have their own budget (4 records per root key for one admin or certificate and 2,000 per root key in
all), so a full store never refuses a revocation. Records that cannot be placed yet (no approvals yet, a revoked key,
dated ahead) wait in memory (not stored, not relayed) until the record that makes them placeable arrives; each key has
its own share of that pool (500 records, 2 MB), so one key only pushes out its own records. When the whole pool is full,
keys without approved certificates lose records first, then the key with the most waiting records (ties go to the
lowest key, the same on every node). A node tells its peers which records it has refused or holds waiting, so they are
not sent again on every sync (review R-1); at most 5,000 of them go into one data request, root records first, then
the most recent (review R2 H-5). A refused record that a stored record later names is asked for again, and so is a
record pushed out of the pool while it waited for approvals, once its certificate is approved (review R2 H-3). Records
taken in after waiting are relayed to peers (review R-3). Automatic releases wait until a peer has sent this node the
network's data in full, so a pause cannot be missed after a restart. When a record the node had refused turns out to
be needed, the node asks for the network's data again; if the record is a root record or belongs to an admin with the
SAFETY, PRICING or FEES role (it could change a pause, the tiers or a policy), automatic releases also wait for that
sync. One admin key can set this off at most twice an hour; later ones for that key wait for its next slot (review
R2 H-4), so a stolen key cannot hold releases back for long by repeating it.

Records the node held before this release are checked again with the same rules when the node starts; any that do not
pass are dropped from its store (a warning is logged) (review R-5). Each admin's records
are numbered from 1 and each one carries the hash of the one before, so:

- a missing record shows as UNLINKED and the records after it wait; so does a record not dated later than the one
  before it;
- two records with the same number (a fork, which only the key holder can make) void that number and everything
  after it, and the admin shows as CHAIN FORK: revoke that key;
- records outside the part of the chain a revocation keeps show as REVOKED; a looser revocation of the same admin
  shows as LOGGED;
- a record that carries an older certificate than the record before it shows as UNLINKED (a replaced certificate
  cannot be used again);
- a record dated more than 10 minutes ahead shows as FUTURE until its time;
- a high-risk record shows as PENDING until co-signed (see "Co-signing");
- a record signed before its admin's certificate had two root approvals shows as UNAPPROVED;
- a fixed price more than 10 times above or below any fixed price applied in the hour before it (or the last one
  before that hour) shows as REFUSED;
- a fixed price one admin sets alone that is more than 10 times above or below the last fixed price another admin set
  or co-signed shows as PENDING until co-signed (review B-7: record dates are the signer's choice, so a stolen key
  could back-date records an hour apart and chain 10x steps; this limit does not depend on dates).

The Audit log screen filters and exports CSV. Records cannot be edited or deleted.

## Limits no admin can change

Fixed price above zero, at most 10 times up or down within an hour, at most 8 decimals; fees between 0% and 2%; markets
BTC and XMR only; two root keys to appoint or remove admins; co-signing rules and the pause limits; at most 50 bans in
force per admin; the network fee rule (15% over expected, 0.2 VEY backstop, 2% of the amount for deposits and
recovery). Changing these needs a new release.

## Sessions

The Admin section locks itself after 15 minutes without use, and after 2 hours in any case. After 5 wrong passwords
unlocking pauses for 5 minutes, doubling each time (at most an hour on this computer, at most a day over the API;
the two are counted separately, so API guesses cannot lock out the desktop). Before signing, the app checks that the
computer's clock is not behind the admin's last record.

Over the API (gRPC), every admin action (`ImportAdminCert`, `SetMarketPolicy`, `SetFeePolicy`, `AdminAction`,
`PrepareAdminAction`, `SubmitSignedAdminAction`) must carry the admin password again in `admin_password`; for a hardware
key that is the password given to `ImportHardwareAdminKey` (review B-6), and the device still signs each action. The API password alone cannot act with a session someone
else unlocked. These calls are rate limited.
