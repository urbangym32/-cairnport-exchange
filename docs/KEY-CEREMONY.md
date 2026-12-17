# Key ceremony and admin process

Second sweep P-8 (and the process half of EP-6 and N-1). `ADMIN-GUIDE.md` says what each key can
do. This document says how the keys are made, who holds them, how requests are checked, and what
to do when something goes wrong. Each rule below is there because the same trick worked against
someone else.

## The keys

| Key | How many | Needed together | Kept on |
|---|---|---|---|
| Root keys (appoint and remove admins) | 3 | 2 | hardware wallet, one per holder |
| Admin keys (pricing, fees, safety, ...) | one per admin | 2 for high-risk changes | hardware wallet |
| Admin keys with governance roles (ARBITRATORS, FILTERS, ANNOUNCEMENTS; SAFETY for checkpoints) | at least 2 per role, different people | 2 for every governance record | hardware wallet, key generated on the device, certificate with `DEVICE_KEY` |
| Old testnet privilege key | 1, being retired | - | offline; destroy as in `PRIVILEGE-KEYS.md` |
| VEY checkpoint signer keys | 3 | 2 | offline machine per signer (`VEY-CHECKPOINTS.md`) |
| Release signing keys (installers, `SHA256SUMS`) | 1-2 | - | GitHub "release" environment secret; offline backup |
| Commit and tag signing keys | one per maintainer | - | hardware security key (FIDO2 / OpenPGP card) |
| Onion service keys (seed nodes, arbitrators, Electrum, market API) | one per service | - | the server; one offline backup |

### The first mainnet root key set (17 Dec 2026)

The build pins the first `VEY_MAINNET` root key set (Haveno 0226, `CairnportAdminRules.VEY_MAINNET_ROOT_PUB_KEYS`).
It is any 2 of these 3 keys:

| Key | Public key | Kept in |
|---|---|---|
| root 1 | `02c2f311d2405be98a0a56def1e9c5eefe29fd6cfa2827a71e7b77f428fa37b7ef` | Electrum wallet `cairnport-root-1`, PC 1 |
| root 2 | `029de2ab012cc98bdb363c7c647e015c0b91197e2d1840fda90a3627865e5aa0b4` | Electrum wallet `cairnport-root-2`, PC 2 |
| root 3 | `03dca3f2d11908461f2b1bef02ae4b9de0777b3022cd8f99ad5079ce95eb0b95da` | Electrum wallet `cairnport-root-3`, PC 3 |

Each key proved it holds its private key by signing the message `Cairnport VEY_MAINNET root key N`
(N = 1, 2, 3), and each signature was checked against its public key before pinning. Each wallet's
seed words are on paper, kept apart from its PC.

This first set does not yet meet the table above: the keys sit in software wallets, not hardware
wallets, and they are not yet held by three different people. Close that gap with a root key switch
(`ADMIN-GUIDE.md`, "Switching the root keys"). Two of these keys sign a `ROOT_ROTATE` to a set of
hardware keys held by different people, and no new release is needed. Until then, keep the three
PCs apart, keep the wallets encrypted, and use the keys only for root records.

Note: the single privilege key is replaced by co-signed admin records (second sweep N-3/EP-1/P-1,
review R4). Nodes from before that change still trust the old testnet key, so retire it in a
recorded ceremony (`PRIVILEGE-KEYS.md`): one last, watched use to set a minimum version, then
destruction of every copy. Until then treat it like a root key: offline, its own holder, and
every use checked by a second person.

## Who does what

Write this table down, with real names, before mainnet, and keep it in the offline folder:

- Root key holders (3): different people.
- Checkpoint signers (3): different people; at most one of them is also a root key holder.
- Admins: by role (`ADMIN-GUIDE.md`).
- Tor-release watcher: subscribes to tor-announce, starts a repin within a day (`TOR.md`).
- Incident lead and deputy: who decides during an attack (see "Incidents").

## Holders: different people, different places

- Every key that needs "2 of N" is held by **different people**. One person holding two root keys
  turns 2-of-3 into 1-of-3 for anyone who robs, threatens or phishes that person.
- The holders live or work in different places. **Never travel with two devices** that together
  meet a threshold, and never keep them in the same building.
- Each holder keeps their seed backup (metal or paper) in a different secure place from their
  device, and tells no one else where.
- **Duress plan:** a holder who is threatened gives up their one device. That alone cannot
  change anything, which is the point. Afterwards they tell the incident lead, and the other
  holders revoke that key and appoint a new one. Agree a duress word for calls (see "Checking a
  request") that means "I am not free to talk".

## Hardware devices

- Buy hardware wallets and security keys **only from the maker's own shop** (or the maker's
  listed resellers), shipped to the holder. Never second-hand, never from a marketplace, never a
  device someone gives you. Counterfeit Ledger devices that steal the seed are sold online.
- On arrival: check the packaging seal, run the maker's genuineness check (for example Ledger
  Live's "genuine check"), install firmware only from the maker's app, and **create the seed on
  the device**. A device that arrives with a seed, a PIN or a "recovery sheet" already filled in
  is compromised: send it back.
- Use a **dedicated device and seed for Cairnport keys only**. No personal coins, no other apps.
- **One network per key: never reuse a key across networks.** A root, admin, device or checkpoint
  key made for the test network is never used on mainnet (or any other network), and the other
  way round. Make new keys, on their own seed or at least their own derivation account, for each
  network. Admin certificates and records name their network in what is signed (gap G-B11), so a
  testnet signature never counts on mainnet. That does not make reuse safe: test machines and
  test procedures are looser, so a key handled there must be treated as exposed, and checkpoint
  files of the VEY daemon name the network but other signed data may not.
- The device only signs what its own screen shows. Never sign a request to "verify ownership",
  "sign in", "claim an airdrop" or any message you did not prepare yourself with Cairnport's
  tools. Phishing pages ask for exactly that.
- Read the device screen before confirming, every time (`ADMIN-GUIDE.md`, "Hardware keys").

## Making a key (the ceremony)

For root keys and checkpoint signer keys:

1. The holder sets up their device (or offline machine) at home, alone, as above.
2. The holder reads out the **full public key** (all 66 or 64 hex characters, in groups of four)
   on a video call with at least one other holder, who writes it down. Not a screenshot, not a
   copy-paste in chat: those are the channel an attacker would change.
3. The key goes into the code (`CairnportAdminRules` for root keys, `cairnport_vey_network.h`
   for checkpoint keys) in a signed commit, or, for a root key after launch, into a root key switch
   (`ADMIN-GUIDE.md`, "Switching the root keys"). A second holder compares the committed key with
   what they wrote down, character by character, and approves the change.
4. Record the date, the key's first and last 8 characters, and who checked it in the offline
   folder.

## Device-key certificates (`DEVICE_KEY`)

Governance records (arbitrators, filters, alerts, exchange-app VEY checkpoints) count only from
admin keys whose certificate carries `DEVICE_KEY`. A node cannot tell a hardware key from a
software key: a signature in the device format can be made by any software that holds the
private key. `DEVICE_KEY` is the root holders' word that the key was made on the device and never
left it, so the root holders give it only when they know that:

1. The new admin sets up a new, dedicated device as under "Hardware devices", with the seed
   created on the device.
2. On a video call with a root holder (or in person), the admin derives the admin key on the
   device and reads the public key **from the device screen**. The root holder writes it down.
   A key imported from a seed made elsewhere, or a key ever held in a file, never gets
   `DEVICE_KEY`.
3. Both root holders who sign the certificate check that the summary on their own device shows
   `DEVICE_KEY` among the roles and the same `key=<16 hex>` as the key they wrote down.
4. Record in the offline folder who watched the key being made, when, and on which device
   (model and serial number).

If a `DEVICE_KEY` admin's seed backup or device may have been exposed, revoke the key at once
(`ADMIN-GUIDE.md`, "Removing an admin"): the second admin is then the only barrier left.

## Appointing an admin (hand-over)

`ADMIN-GUIDE.md` step 1 has the new admin send their public key to a root holder. That message
is the weak point: whoever swaps it gets a certificate for their own key.

- The root holder takes the new admin's key only from the new admin, and checks the **full key
  by voice or in person** directly with the new admin (not via a third person, not in the same
  chat the key came in).
- The second root holder does the same check **on their own**, directly with the new admin,
  before approving. The device shows only `key=<16 hex>`: compare those 16 characters with the
  full key you checked by voice, not with what the first holder sent you.
- Write the check into the change ticket (below): who called whom, when, on which number.

## Co-sign requests

A stolen PRICING or FEES key can create a PENDING change and then message another admin: "Dave
here, please co-sign the fee fix, urgent". The device shows the true change, but people confirm
what they were told to expect.

- **No ticket, no signature.** Every change that needs a co-signature has a written change ticket
  first (what, why, the exact values), in the operator's ticket place. The co-signer compares the
  device screen with the ticket, value by value.
- **Call back.** A co-sign request counts only after the co-signer calls the requester back on the
  number in the offline contact list (not a number from the request). If the requester cannot be
  reached, do not sign.
- **Urgency is a warning sign.** "Urgent", "the others are offline", "just this once", a new
  phone number or a new chat account: stop and call back.
- The same applies to checkpoint signing: sign only a block hash your own node shows at that
  height.

## Accounts

A SIM swap or a takeover of email, the domain registrar, GitHub or Telegram lets an attacker speak
as Cairnport: fake update notices, a swapped support link, a changed download page (the July 2024
Squarespace DNS hijacks of crypto front ends worked this way).

- **FIDO2 security keys** (two per person, one kept as a spare) on every operator account: email,
  registrar, DNS, hosting, GitHub, chat. No SMS codes, no SMS recovery, no recovery by email to
  an address on the same domain.
- Registrar: a registrar that supports hardware-key 2FA, with **registrar lock** (and registry
  lock where offered) on every Cairnport domain, and auto-renew on.
- GitHub: branch protection, required review from code owners, signed commits and tags
  (`RELEASE-SIGNING.md`). Repository admin only for the people who push release tags.
- The release signing key fingerprint and the official channels are published in **at least two
  places that do not share an account** (for example the website and a signed release note in the
  repository), see `USER-SAFETY.md`.
- Check the shipped app's support link (`Config.java`, brand support URL) at every release: it
  must point to the official channel list.

## Incidents

Write the contact tree before mainnet and keep a printed copy:

- **Contact list:** for each person, two phone numbers and one secure messenger account, checked
  in person. Kept offline (printed and in each holder's password manager), never only in a chat
  group.
- **First call:** whoever sees something wrong calls the incident lead (or the deputy) by voice.
- **Emergency pause:** any SAFETY admin may pause for up to 6 hours on their own; that is cheap and
  safe, so do it first when in doubt. Ending a co-signed pause or another admin's pause needs a
  co-signature, and that co-signature follows "Co-sign requests" above: a call-back and a ticket.
  A fake "all clear" is the dangerous message, not a fake "pause".
- **Key stolen or device lost:** revoke the admin key at its last good record (`ADMIN-GUIDE.md`,
  "Removing an admin"); for a checkpoint key, ship a node release without it; for the old
  privilege key, follow `PRIVILEGE-KEYS.md` (force old versions off, destroy every copy); for a root key, the other two root holders appoint a
  replacement and every certificate signed only with the lost key is re-issued.
- **Account taken over:** lock it with the provider's emergency process, post a notice through
  the official channels that are still under control, and rotate every secret that account could
  read.
- **Afterwards:** a short written account of what happened and what changes.

## Rotation

- Admin certificates: at most 90 days (the tool allows 400; use 90). Revoke on renewal.
- Root and checkpoint keys: replace when a holder leaves, when a device is lost or may have been
  tampered with, and otherwise every two years. Root keys are replaced without a release by a root key switch
  signed by two keys of the set in force (`ADMIN-GUIDE.md`, "Switching the root keys"); each new key goes through
  the ceremony above (read out by voice, written down by a second holder) before anyone signs the switch.
- Release signing keys: every two years, or at once on any sign of exposure. Publish the new
  fingerprint through two channels before the first release signed with it.
- Onion keys: only when exposed (an onion address change needs an app release).
- Practise the incident steps once a year on the test network (revoke an admin, replace a root
  key, ship a checkpoint key change).
- **Network-bound signatures (gap G-B11).** Certificates and records signed before signatures named
  the network keep counting on `VEY_TESTNET` only. Re-issue each testnet admin certificate
  (`CairnportAdminTool issue-cert --network VEY_TESTNET`, then `approve-cert`) at its next renewal,
  and have admins sign new records with an updated app. On any other network only network-bound
  signatures ever count.

## The VEY mainnet burn address (17 Dec 2026)

The burn address has no key ceremony, because no key is ever made. Its spend and view keys are
hash-to-point images of public labels, so nobody can spend from it. `scripts/vey-burn-address/` rebuilds it
from the VEY source, and the README there explains how to check it.
