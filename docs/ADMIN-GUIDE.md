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
   key) and approves it:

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

**Expired certificates.** With no central server, nodes cannot prove when a record was really signed. Someone who
holds an admin key whose certificate has expired could still sign records dated inside the old validity window.
So when a certificate expires or the person stops being an admin, always revoke the key at its last record. The
Admins tab shows such keys as "EXPIRED, NOT REVOKED".

There is no way to take a role away from an admin key: revoke the key and issue a new certificate, with the
smaller set of roles, for a new key.

Paste the printed record into **Admin > Admins > Send a root record** on any node, or send it with the API
(`RelayAdminRecord`).

## Hardware keys

A root key or an admin key can stay on a hardware wallet that signs Bitcoin messages ("Sign message"). The key
never leaves the device; the node keeps only the public key.

- **Admin:** in **Admin**, choose "Hardware key" and paste the device's public key (hex, compressed). For each action
  the app shows a line `Cairnport admin v1 <64 hex>`; sign it on the device with "Sign message" and paste the base64
  signature back. Over the API: `ImportHardwareAdminKey`, then `PrepareAdminAction` and `SubmitSignedAdminAction`.
- **Root key:** run `CairnportAdminTool` with `--root-pub HEX` instead of `--dir`. It prints the line to sign and a
  time; run the same command again with `--at TIME --signature BASE64` to get the certificate or record.
- The device shows only the hash, not what it means. Check the action in the app or tool before signing, on a
  computer you trust.

## Co-signing

These changes wait as PENDING until a different admin, with the role the change needs, co-signs them within 72 hours.
The change applies from the moment of the co-signature:

- fee changes;
- switching a market between fixed and market price (a market with no record yet counts as market price, so the
  first fixed price needs a co-signature; later fixed prices on a fixed market do not);
- the first confirmation tiers on a market, tiers that lower any confirmation count, and tiers above 12 BTC or 30 XMR
  confirmations;
- a pause longer than 6 hours;
- ending a co-signed pause, or another admin's pause.

The pending list is in **Admin > Safety** and in `GetAdminPolicies` (`pending`). Co-sign there, or with
`AdminAction` type `COSIGN`. Read what you co-sign: your signature makes it count.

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
open-ended, at least 3 (BTC) or 10 (XMR) confirmations and at most 100. One admin may raise tiers up to 12 BTC or 30 XMR
confirmations; anything else needs a co-signature.

## The audit log

Every admin action is a signed record kept for ever by every node (an append-only network store). Each admin's records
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
  before that hour) shows as REFUSED.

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

Over the API (gRPC), every admin action (`ImportAdminCert`, `SetMarketPolicy`, `SetFeePolicy`, `AdminAction`)
must carry the admin password again in `admin_password`. Hardware-key admins sign each action on the device instead. The API password alone cannot act with a session someone
else unlocked. These calls are rate limited.
