# Cairnport admin guide

Cairnport has no central server, so admin power is a signature, not a website login. This guide covers who can do
what, how an admin is appointed and removed, and where every action is recorded.

## Who holds what

| Key | Where it lives | What it can do |
| --- | --- | --- |
| Root key (two or more) | A hardware wallet, or an offline computer with an encrypted file (`CairnportAdminTool keygen`) | Appoint admins (certificates) and revoke them, together with a second root key. Nothing else. |
| Admin key | A hardware wallet (recommended; required for the governance roles below), or the admin's own computer encrypted with the admin password (`cairnport-admin/admin-key.json` in the data folder) | Sign admin actions allowed by the roles in the admin's certificate. |

There is no "privilege key" any more on Cairnport networks: arbitrators, filters and alerts are admitted by co-signed
admin records (see "Arbitrators, filters and alerts"). The old testnet privilege key must be retired as described in
`PRIVILEGE-KEYS.md`.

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
| MODERATION | Ban and unban offers, nodes and BTC/XMR payment addresses (a node ban is by onion address, which its owner can change: see "Bans") |
| RECOVERY | Record stuck-trade recovery approvals (`tools/recover_trapped.py`) |
| SAFETY | Emergency pause and resume (see "Emergency pause"), confirmation tiers, VEY checkpoints (`VEY_CHECKPOINT`, always co-signed) |
| ARBITRATORS | Admit arbitrators (`ARBITRATOR_ADD`, always co-signed) and remove them (`ARBITRATOR_REMOVE`, see "Arbitrators, filters and alerts") |
| FILTERS | Approve and withdraw network filters (`FILTER_APPROVE`, `FILTER_REVOKE`, always co-signed) |
| ANNOUNCEMENTS | Approve and withdraw in-app alerts and update notices (`ALERT_APPROVE`, `ALERT_REVOKE`, always co-signed) |
| AUDITOR | Notes only |
| DEVICE_KEY | Not a permission: the root keys' statement that this admin key was generated on a hardware device and never left it. Needed, on top of the role, for every governance record and co-signature (ARBITRATORS, FILTERS, ANNOUNCEMENTS and VEY checkpoints) |

Confirmation tiers need the SAFETY role.

Give the governance roles (ARBITRATORS, FILTERS, ANNOUNCEMENTS, and SAFETY when the admin signs checkpoints) only to
hardware keys, and put `DEVICE_KEY` in their certificate only after a root key holder watched the key being generated
on the device (`KEY-CEREMONY.md`). Each governance role needs at least two admins, on different people, or nothing in
that role can ever be done.

Every admin may add a note.

## Appointing an admin

1. The new admin starts the app with `-Dcairnport.adminUi=true`, opens **Admin**, and creates an admin key with a
   password of at least 12 characters. The app shows the admin's public key.
2. The root key holder runs, on the offline computer:

       java -cp daemon-all.jar haveno.core.cairnport.admin.CairnportAdminTool issue-cert --dir ROOT_DIR --network VEY_TESTNET \
            --admin-pub <ADMIN_PUBLIC_KEY> --label "Name (role)" --roles PRICING,FEES --days 90

   and sends the printed certificate to the admin and to a second root key holder.
3. The second root key holder checks the certificate (the tool prints its label, key, roles, dates and issuing root
   key) and approves it. The approval names the certificate in readable form (`label=... roles=... key=... from=...
   until=...`, review R-8), and a hardware root key shows that text on its screen: check it there.

       java -cp daemon-all.jar haveno.core.cairnport.admin.CairnportAdminTool approve-cert --dir ROOT2_DIR --network VEY_TESTNET --cert <CERTIFICATE>

   The printed record is pasted into **Admin > Admins > Send a root record** on any node (or `RelayAdminRecord`).
   Until it arrives, nodes refuse the certificate ("1 of 2 root keys"), and only records signed after the approval count.
4. The admin unlocks the Admin section and imports the certificate. This publishes the admin's first record
   (`ADMIN_ACTIVATED`), so the appointment is in the audit log.

**Signatures name the network (gap G-B11).** Every certificate and admin record is signed for one network: the
signature covers the network's name (`VEY_TESTNET`, later the mainnet name), so it counts on no other network, even
where the same keys were used. `CairnportAdminTool` needs `--network` for every command except `keygen`; give the
network the certificate or record is for. Certificates and records signed before this change name no network; they
keep counting on `VEY_TESTNET` only, until they are signed again, and never on any other network. Never use one root
or admin key on two networks (`KEY-CEREMONY.md`).

## Removing an admin

The root key holder signs a revocation. `--last-valid-hash` is the record hash (Audit log, CSV export column
`record_hash`) of the admin's last record that should still count. Only that record and the records before it in
the admin's chain keep counting; anything else the admin signed, before or after, under any date and even as a
second record with an old number, is ignored by every node. Use `none` to void every record of that admin.

    java -cp daemon-all.jar haveno.core.cairnport.admin.CairnportAdminTool revoke --dir ROOT_DIR --network VEY_TESTNET \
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

## Switching the root keys

The build pins the first root key set (`CairnportAdminRules`, for example `VEY_MAINNET_ROOT_PUB_KEYS`). The root key
holders can move the network to a new set without a release, for example from Electrum wallets to hardware wallets, or
to replace a lost or exposed key. A switch names the new set in full (3 to 5 keys) and is signed by two keys of the set
in force. Once two matching switches are on the network, every node uses the new set, and the old keys can no longer
issue or approve certificates or switch again. Only their revocations keep counting (two keys of one set): a switch
never brings a revoked admin back, and two old keys together can still revoke an admin (take power away, never grant
it). That is one more reason to destroy the old keys (step 5).

0. Only switch once (nearly) every node runs a release that knows root key switches (the first: Haveno patch 0223).
   An older node cannot read the switch and keeps trusting the old keys; before launch every node runs such a release
   anyway, later publish a minimum version first.
1. Each new holder makes their key (`KEY-CEREMONY.md`) and reads out the public key; write the new set down.
2. Two holders of the set in force each sign the same switch. The step is one more than the step the Admins tab shows
   ("Root keys in force (step N ...)"); the first switch after a release is step 1 unless the release says otherwise.
   With a hardware wallet or Electrum (`--root-pub`), the tool prints the line to sign; it shows every new key in full:
   compare each one, character by character, with what you wrote down.

       java -cp daemon-all.jar haveno.core.cairnport.admin.CairnportAdminTool rotate --root-pub <YOUR_ROOT_KEY> --network VEY_MAINNET \
            --step 1 --new-keys <KEY1>,<KEY2>,<KEY3> --reason "move to hardware wallets"

   Sign the printed line with "Sign message", then run the same command again with `--at <TIME> --signature <BASE64>`.
   For a later switch (step 2 and up) add `--current-keys <the set in force>`.
3. Send both printed records (Admin > Admins > Send a root record). The Admins tab then shows the new set and step.
4. Two keys of the new set approve every admin certificate again, dated at the certificate's issue time so that the
   admin's earlier records (arbitrator admissions, prices, tiers) keep counting:

       java -cp daemon-all.jar haveno.core.cairnport.admin.CairnportAdminTool approve-cert --root-pub <NEW_ROOT_KEY> --network VEY_MAINNET \
            --cert <CERTIFICATE> --keep-date yes

   Until then those admins count for nothing: their prices, fees, confirmation tiers, arbitrator admissions, filters
   and pauses drop out of every node's state (a running pause ends). The new keys' approvals cannot be sent before the
   switch (nodes cannot read the new keys' records until they hold it), but they can be signed in advance (`--keep-date
   yes` gives them the certificate's date): sign them before the switch, switch in a quiet hour, and send them right
   after step 3. A pause that must stay on is started again once its admin is approved again. Revocations carry over: a revocation that
   two keys of an earlier set backed keeps counting, so a switch never brings a revoked admin back.
5. Destroy the old keys (wipe the wallets, destroy the seed backups) and write it down in the offline folder.

**Two switches at once fail closed.** If two different switches for the same step both have two signatures (holders
who disagree, or stolen keys), no root key counts on any node: admins and arbitrators stop counting until a release pins
a root key set again (with `VEY_MAINNET_ROOT_KEYS_STEP` raised to that set's step, so older switches are ignored). The
Admins tab shows "ROOT KEY CONFLICT". So one stolen key can never switch, and two keys that were switched out (step 5
not done) can at worst stop the admin records counting or revoke admins, never take over. Do step 5. A node restarted during a conflict
drops the records of keys the conflict leaves unknown; after the release that ends it they are fetched again from
peers that kept them, or signed again. A release that pins a new set also drops the earlier sets from the chain:
revocations that only earlier keys backed stop counting then, so the new keys sign them again before that release.

A node that has not yet seen a switch cannot read the new keys' records; once the switch arrives it asks its peers for
the network's data again and takes them in.

## Hardware keys

A root key or an admin key can stay on a hardware wallet that signs Bitcoin messages ("Sign message"). The key
never leaves the device; the node keeps only the public key.

- **Admin:** in **Admin**, choose "Hardware key" and paste the device's public key (hex, compressed). For each action
  the app shows the line to sign, for example

      Cairnport admin v2 | PAUSE minutes=360 scope=ALL | admin Dave (safety) | seq 12 | 2026-12-20T10:00:00Z | <64 hex>

  Sign it on the device with "Sign message" and paste the base64 signature back. Over the API: `ImportHardwareAdminKey`
  (with a `password` of at least 12 characters; on a node with no admin key yet also the one-time `setup_token`, below), then `PrepareAdminAction` and `SubmitSignedAdminAction`; both need that
  password in `admin_password`, so the API password alone cannot get actions prepared or submitted for the device.
  `PrepareAdminActionReply.summary` is the readable part of the line.
- **Setting the hardware key's API password (review R-10).** The device has to approve the password, so whoever holds
  only the gRPC API password cannot set or replace it. Two steps: call `ImportHardwareAdminKey` with `pub_key` and
  `password`; the reply's `text_to_sign` reads

      Cairnport admin API password | code ABCD-EFGH | key <16 hex> | set <32 hex> | replaces <16 hex|none>

  The code is new for every request (review L-3). The node also writes it to its own log ("the device must show code
  ..."). Sign only if the device shows the same code as your screen and the node's log: another code means the text
  was swapped, by another API caller or by malware on the computer that asked. Sign it on the device with "Sign message", then call `ImportHardwareAdminKey` again with the same `pub_key` and
  `password` and the signature in `signature`. The key shown must be your device's key; `replaces` is `none` the first
  time. The text to sign is valid only until the next request for one and while the node runs. A node that already
  holds a different admin key refuses the import, and an existing key is never overwritten. A hardware key registered
  before this release has no API password: set one in the same two steps.
- **First admin key over the API (review L-3).** On a node with no admin key yet, `ImportHardwareAdminKey` needs a
  one-time setup token, so someone who only has the gRPC API password cannot make their key this node's admin key. The
  first call without it is refused and the node writes the token to its log and console ("one-time admin setup token
  ..."); pass it in `setup_token`. It is valid for 30 minutes and for one key. A wrong token is refused after a
  one-second wait, and the token in the log stays valid until it expires (review R4, L-3), so someone with the API
  password cannot keep replacing it while you copy it; the node logs how many wrong tokens it saw. Only when no valid
  token exists is a new one written. In the desktop app (Admin, "Hardware key") no token is needed. Once a key is registered, no token is asked for.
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
- ending a co-signed pause, or another admin's pause;
- every governance record: `ARBITRATOR_ADD`, `FILTER_APPROVE`, `FILTER_REVOKE`, `ALERT_APPROVE`, `ALERT_REVOKE` and
  `VEY_CHECKPOINT`, both signatures from hardware keys with `DEVICE_KEY` certificates;
- `ARBITRATOR_REMOVE` when it would leave fewer than two arbitrators, or when its admin already has a removal in force
  that it made alone;
- lifting another admin's ban (`UNBAN_OFFER`, `UNBAN_NODE`, `UNBAN_PAYMENT_ADDRESS` of a ban that a different admin
  made, gap G-B12). An admin lifts their own bans alone.

**Price and mode changes wait only 6 hours (review R4, P-4).** While a fixed price or a fixed-or-market switch waits for
its co-signature, everyone can read it, so its market is held: no new offers, no offer signing, no takes (running
trades and releases go on). The hold lasts as long as the record can be co-signed, and that is only 6 hours for these
records (not 72); after that the record is refused and must be signed again. One admin can put at most one such change
up for co-signature a day, so a stolen PRICING key holds a market for at most 6 hours a day.

**Dates.** The newest record wins, so a record dated ahead could win over everything signed until its date. Every
admin record may be dated at most 60 seconds ahead of a node's clock (gap G-B12); a later one waits, unseen, until its
time. Two exceptions: a pause (see "Emergency pause") and root records (revocations and certificate approvals, made on
an offline computer), which keep 10 minutes.

The pending list is in **Admin > Safety** and in `GetAdminPolicies` (`pending`). Co-sign there, or with
`AdminAction` type `COSIGN`. Read what you co-sign: your signature makes it count. The co-signature carries a readable
summary of the change (see "Hardware keys"), and nodes refuse it if the summary does not match the change.

## Arbitrators, filters and alerts

These used to need one privilege key, held in software. Now (second sweep P-1, review R4):

- **Arbitrators.** An arbitrator counts only if the build pins its identity (`host:port|sha256 of its signature key`,
  `CairnportGovernance.PINNED_ARBITRATORS`) **and** a co-signed `ARBITRATOR_ADD` admits it. The arbitrator node
  registers without any key (`RegisterDisputeAgent`, or the desktop's Account tab, Ctrl+R) and logs the identity to pin
  and admit. Every node also writes its own identity line to `cairnport-arbitrator-identity-<NETWORK>.txt` in its app
  data folder as soon as its onion is up, so a future arbitrator can send it before the network and its seeds exist
  (patches/haveno 0224). An arbitrator also needs an account password and its own BTC and XMR nodes.
- **Removing arbitrators.** One admin may remove one arbitrator alone, and has at most one such removal in force at a
  time (the allowance comes back when that arbitrator is admitted again). Removing one of the last two arbitrators,
  or a second one, needs a co-signer. So one stolen key can take out at most one arbitrator and can never empty the
  order book. A removed arbitrator still finishes its open trades: each trade keeps the arbitrator key it was made
  with. Pin and admit at least three arbitrators before mainnet. Each node, an arbitrator's included, caps the open
  escrow of its trades at 90 block rewards (halved during a hashrate anomaly; one counterparty may use at most 25% of
  it, traders without a completed trade on that node together at most 50%), so the number of arbitrators also sets
  how much escrow the network can hold open at once.
- **What a ruling can do on its own** (second sweep P-2, review R4-2). A trader's node co-signs an arbitrator's
  dispute payout only when both of these hold:
  - **The wait is over.** At least 12 hours have passed since this node itself first took in the dispute, by its own
    clock (`cairnport.minRulingWaitMinutes` can only raise it, except on the isolated VEY testnet with the test
    harness). Dates chosen by the opener or the arbitrator are never used. A ruling that arrives earlier stays
    pending and is checked again when the wait is over. A ruling for a dispute this node never saw opened (it missed
    the "dispute opened" message) is not dropped: the dispute is registered from the ruling, shown to the user with a
    notice, and the 12 hours count from that moment, so the trader can still answer in the dispute chat first.
  - **It does not contradict this node's own payment watcher.** Refused: a ruling that pays the buyer less than the
    trade amount after this node's watcher confirmed the buyer's full payment; and, on the seller's node, a ruling that
    gives the buyer the trade amount when the trade period is over and the watcher, still watching, saw no payment.

  The other trader's signature over the dispute request is checked, but a dispute without it (opened by an older
  node, or registered from the ruling) is accepted on the same terms; only a warning is logged. A refused ruling is
  logged, shown to the user and answered with a NACK; this node signs nothing. The limits are per node: the other
  trader's node can still co-sign, so an arbitrator together with one trader (2 of 3) can still pay out a ruling the
  watchers cannot contradict, for example when the payment was never visible to them. Run at least two
  arbitrators held by different people, and check a sample of rulings against the watchers' records.
- **Filters.** A filter is published without a key (desktop filter window, or `FilterManager.addCairnportFilter`); the
  node prints the `FILTER_APPROVE` body: the filter's hash and its readable content (at most 200 characters, so the
  device shows all of it). It applies only once two FILTERS admins sign and co-sign that body, and stops applying,
  with any seed or node bans it persisted, when a co-signed `FILTER_REVOKE` names its hash.
- **Alerts.** An alert is published without a key the same way; it shows only once two ANNOUNCEMENTS admins sign and
  co-sign an `ALERT_APPROVE` with its exact text, kind (INFO, UPDATE or PRERELEASE, never both an update and a
  pre-release), version and date. A co-signed `ALERT_REVOKE` (by date, optionally by exact text) withdraws it, so a
  copy of an old alert cannot be shown again. Alert text may carry no link at all: only ASCII letters, digits, spaces
  and plain punctuation, a dot only at a sentence end or inside a version number, nothing like "cairnport. org",
  "cairnport[.]org" or "dot org", and no words such as www, onion, telegram or email. Point users to "the official
  channels page in the app" instead.
- **Private notifications** are not accepted at all.
- **What "hardware key" means here.** Nodes check that each signature is a device-format signature over the readable
  line, and that the certificate carries `DEVICE_KEY`. The format check alone proves nothing (any software holding the
  private key can make that format); `DEVICE_KEY` is only as good as the ceremony in which the root keys issue it. What
  a node truly enforces is the second admin. See `PRIVILEGE-KEYS.md`.
- **Release blocker.** `PINNED_ARBITRATORS` and `CairnportPriceQuorum.PRICE_NODES` are empty in the source. A network
  cannot trade (no arbitrators) and fixed-price markets cannot be priced until a build pins them.

## VEY checkpoints in the exchange app

An admin with the SAFETY role can publish a `VEY_CHECKPOINT` record (height and block hash); it always needs a
second SAFETY admin, both on `DEVICE_KEY` hardware keys (review R4-3). Nodes use it as follows:

- A checkpoint co-signed before its block existed (above the node's tip when it took effect) is ignored.
- While the latest checkpoint is less than 720 blocks old, a deposit counts as unlocked only once a matching
  checkpoint covers its block, but never more than 90 blocks past the trade's confirmation requirement; after that the
  confirmation count decides (logged). If checkpoints stop, trading goes on.
- A checkpoint that does not match a node's own chain refuses new trades and holds deposits that have not unlocked
  for at most 6 hours from when that node first saw the mismatch (kept across restarts); after that it is only
  reported. Investigate at once: either the node or the checkpoint is on the wrong chain.

The daemon-side signed checkpoint files are a separate mechanism with their own keys (`VEY-CHECKPOINTS.md`).

**Getting signed checkpoint files to users' own VEY nodes (gap G-CKPUSH).** A `VEY_CHECKPOINT` record may carry the
checkpoint signers' signed file for its block (Admin > Safety, "signed checkpoint file", or `signedFile` in base64 over
the API; at most 3000 characters in base64). Nodes take the record only if the file is a canonical
`veylorah-signed-checkpoints v1` file with a `checkpoint HEIGHT HASH` line for the record's height and hash and at
least one signature line. The hardware device shows height, hash and `signedFileSha256=`, the SHA-256 of the file
(review R6-14): compare it with `sha256sum` of the file you meant to attach before you sign, since the file may name
more checkpoints than the record. Once the record applies (co-signed as always), each user's Cairnport gives the
newest such file to the VEY node it uses, with `set_signed_checkpoints`, but only if that node is the user's own node
on this computer: the node the app started and runs, or the one the user named with
`-Dcairnport.ownLocalVeyNode=http://127.0.0.1:<port>` (review R6-14; a loopback address alone may be an SSH tunnel to
a node elsewhere). The node checks the file's signatures against the signer keys built into it, so a wrong file is
simply refused. Remote nodes are never sent anything. **Compatibility:** nodes of trade protocol 4 cannot verify any
record of this release (review R6-3); the release moves to trade protocol 5, so they no longer trade with it.

**Refused reorganisations (gap G-REORG, review R6-6).** A VEY node with patch 0013 refuses a reorganisation deeper
than its limit and reports it in `get_info` (`refused_reorg_time`, `_height`, `_depth`). The exchange app acts on each
refusal once, when it first sees it, and only if it is recent by height (the split within its depth plus 60 blocks of
the tip; the node's clock is not used) and comes from the user's own VEY node (as above: the node the app runs, or the
one named with `-Dcairnport.ownLocalVeyNode`). Then it refuses new trades and holds deposits at or above the split
height that have not unlocked, for 1 hour after the latest new refusal; a competing chain that keeps growing renews
the hold for at most 6 hours in all. After that the hold ends and users are told that the admins decide: publish a
pause or a checkpoint. A refusal reported by a remote node is shown as a warning and holds nothing (a remote node could
report one forever). Investigate at once: a competing chain with more work exists.

## Bans

Offer, maker-node and payment-address bans (MODERATION) apply when an offer enters the offer book, at each recheck and
in the market data API (gap G-B13). A node ban names the maker's onion address. An onion address costs nothing to
change: a banned maker that starts with a new onion address (a new Tor key, or a new app data folder) is not covered by
it (review R6-14). Treat a node ban as a speed bump; ban the offers and the payment addresses too, and expect to repeat
it.

## Price nodes

On Cairnport networks fixed prices are converted only with Cairnport's own price nodes, pinned in the build
(`CairnportPriceQuorum.PRICE_NODES`); Haveno's public price nodes are never used, and `--providers` is honoured only by
the isolated test harness. A coin's USD price counts only when at least two different hosts answer with fresh prices
that agree within 1% and are a majority of the fresh answers; the median is used. One wrong or compromised price node
can only stop fixed-price trading, never move the price. **Pin at least three price nodes on different hosts and
providers**: with exactly two, one that is down stops every fixed-price market. The swap seller follows the agreed
price at most 5% an hour.

## Emergency pause

An admin with the SAFETY role can pause new trading on one market (`BTC` or `XMR`) or on all (`ALL`):

- alone: up to 6 hours, once in 24 hours per admin;
- with a co-signature: up to 7 days.

Pauses are judged fail closed against each node's clock (gap G-B9). A pause dated up to 2 hours ahead of a node's clock
is taken in and is in force from when the node has it, not from its date, and runs its length from then (review R6-2:
a date set ahead does not make it longer). A pause that a node first sees after its date (up to 1 hour late) runs its
full length from when that node first saw it. Its end therefore differs by node by at most the delay in delivery. When
a node first had each record is kept on disk (review R6-8), so a restart does not move a pause's end; records a node
held from before that was kept run from their own date, as on every other node.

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
BTC and XMR only; two root keys to appoint or remove admins or to switch the root keys; co-signing rules and the pause limits; the pinned
arbitrators and price nodes; the arbitrator removal limits; the alert text rules; at most 50 bans in
force per admin; the network fee rule (15% over expected, 0.2 VEY backstop, 2% of the amount for deposits and
recovery). Changing these needs a new release.

## Sessions

The Admin section locks itself after 15 minutes without use, and after 2 hours in any case. After 5 wrong passwords
unlocking pauses for 5 minutes, doubling each time (at most an hour on this computer, at most a day over the API;
the two are counted separately, so API guesses cannot lock out the desktop). Over the API, failures are also counted
per caller (gap G-B10): each remote address has its own count (IPv6 callers by /64, with a further count per /48),
callers over Tor share one, and callers on the same computer (loopback) have their own count. All remote callers
together also have a larger shared count, so many addresses cannot guess quickly. Wrong guesses from one place
therefore never lock out the owner on this computer or over Tor (review R6-5).
A caller that has used up its own count is refused until its wait ends, even with the right password, so guessing
stays slow.

Before signing, the app checks the computer's clock (gap G-B9, review R6-1). There is no peer clock to compare with
(the VEY node's "adjusted time" is a projection of block times, capped low on purpose, so it is not used), so the
check has only one-sided bounds:

- more than 10 minutes behind the median time of the last 11 VEY blocks (which lies in the past on an honest chain);
- more than 2 hours ahead of the newest block of a synced VEY node (a stalled chain looks the same);
- behind, by more than 30 seconds, the time at which this computer received the newest applied record of another admin
  (both times by this computer's clock: the clock went back).

It also checks that the clock is not behind the admin's own last record. A problem does not refuse the action: the
app asks you to check the clock against a trusted time (a phone, a radio clock). If the clock is wrong, set it right
(NTP) and try again. If it is right (for example the VEY chain is slow or stalled), confirm it: in the admin screen
with "The clock is right, sign", over the API with `AdminAction` type `CONFIRM_CLOCK` and the admin password. Records
are then signed for 15 minutes without the check. A pause can therefore always be signed in an incident. Receivers
hold a record dated more than 60 seconds ahead until their clock reaches it, so keep the clock within 30 seconds.

Over the API (gRPC), every admin action (`ImportAdminCert`, `SetMarketPolicy`, `SetFeePolicy`, `AdminAction`,
`PrepareAdminAction`, `SubmitSignedAdminAction`) must carry the admin password again in `admin_password`; for a hardware
key that is the password given to `ImportHardwareAdminKey` (review B-6), and the device still signs each action. The API password alone cannot act with a session someone
else unlocked. These calls are rate limited.

## Protecting a running node's memory

A running exchange node (above all an arbitrator's or a seller's) holds the account password and
unlocked wallet keys in memory. The node starts its JVM with `-XX:+DisableAttachMechanism`
(second sweep EP-7), which blocks `jcmd`, heap dumps and agents. It does not stop a process of
the same OS user from reading the memory with ptrace or `/proc/<pid>/mem`, and a core dump holds
the whole heap (review R4 I-1). On every node host:

- **ptrace:** set `kernel.yama.ptrace_scope = 1` or higher (`/etc/sysctl.d/10-ptrace.conf`;
  Ubuntu and Debian ship 1, check with `sysctl kernel.yama.ptrace_scope`). With 1 a process can
  only trace its own children; 2 allows root only; 3 allows nobody.
- **No core dumps:** `ulimit -c 0` in the shell or script that starts the node, and
  `fs.suid_dumpable = 0`. On systemd hosts also `Storage=none` in
  `/etc/systemd/coredump.conf`.
- **systemd unit** for the node: `LimitCORE=0`, `NoNewPrivileges=yes`, `ProtectSystem=strict`
  (with `ReadWritePaths=` for the data folder), `ProtectHome=read-only` where the data folder is
  elsewhere, `PrivateTmp=yes`, `CapabilityBoundingSet=` (empty), and its own OS user that runs
  nothing else.
- **Docker:** `--cap-drop ALL --security-opt no-new-privileges:true --ulimit core=0`
  (`docker/compose.testnet.yml` does this for the test stack; `docker/haveno-stack.sh` also sets
  `ulimit -c 0`). Never add `CAP_SYS_PTRACE` or `--pid=host`.
- Run nothing else under the node's OS user, and do not run a desktop session as that user.

**Test-harness switches.** `docker/haveno-stack.sh` passes `-Dcairnport.chainGuard=false`,
`-Dcairnport.xmrRequireOwnPeers=false` and `-Dcairnport.watchKeyCoolingHours=0` for the isolated
testnet, together with `-Dcairnport.testHarness=true`. These switches turn off the chain guard,
the own-peer check and the watch-key wait. The node must honour them only with
`cairnport.testHarness=true` (`looseningAllowed()`); the patches that read them do not exist yet,
and whoever adds them must keep that rule. No Cairnport person ever asks a user to add a `-D`
option: treat such a request as an attack.
