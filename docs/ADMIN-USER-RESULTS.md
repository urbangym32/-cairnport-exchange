# Admin and user sections: stage 1 results

Date: 8 December 2026. Network: isolated VEY testnet on loopback only. Mainnet was not touched.

## What was built

Haveno patches 0060 to 0064 (in `patches/haveno/`), applied on top of the crypto-payments patches (0053 to 0055).

**Admin section** (desktop **Admin** screen and the `CairnportAdmin` API):

- Admin power is a signature, not a login. An offline root key signs a certificate for each admin, which lists the
  admin's roles: Pricing, Fees, Disputes, Moderation, Recovery, Auditor.
- Every admin action is a signed record that every node keeps. These records form the audit log: they are numbered,
  chained by hash, and can never be edited or deleted.
- Screens: markets and prices (fixed USD price and the fixed-or-market switch), trading fees, the network fee rule
  (read only), disputes, recovery, users and offers (bans), admins, audit log (filter and CSV export), and swaps
  (placeholder until the swap service is connected).
- Revoking an admin names their last trusted record. Everything that admin signed after that record stops counting
  on every node.
- Limits no admin can change: a price may move at most 10 times up or down within an hour, fees must be between
  0% and 2%, the only markets are BTC and XMR, and the network fee rule is fixed in the release.
- How to appoint and remove admins: [ADMIN-GUIDE.md](ADMIN-GUIDE.md).

**User section:**

- A not-UK-resident declaration at start. Until it is accepted, the node cannot post, take or accept offers, and
  its own offers are taken off the offer book. There is no IP blocking.
- Only BTC and XMR receive accounts can be added. Bank and fiat accounts are hidden.
- On a fixed-price market, the seller chooses only the quantity: the price fields are locked and show the USD price.

## Testing

- **Unit tests:** 24 out of 24 pass (`CairnportAdminTest`). They cover signatures, roles, certificates, chain gaps
  and forks, revocation, the price step, determinism whatever order records arrive in, text checks, and the key
  store.
- **Live network run:** a seed node and two daemons (alice and bob). The test is `tests/admin/live_admin.py` and the
  results are in `evidence/admin/live-admin-results.json`. **18 out of 18 checks pass:**
  - alice becomes an admin with a root certificate.
  - A wrong admin password is refused over the API.
  - alice publishes a fixed price, a fee policy and an address ban.
  - A price jump of more than 10 times is refused.
  - bob shows the same price, fee, ban and audit log.
  - bob, who is not an admin, is refused.
  - A root revocation at alice's price record keeps the price, voids her later fee and ban on both nodes, and
    blocks her from acting again.
- **The live run found three bugs, all fixed in 0064:**
  - The services could not start because the data folder was not wired in.
  - A node recounted admin records only after full start-up.
  - The root tool mixed log lines into the certificate it printed.

## Security reviews

Three independent reviews are in `docs/admin-user/reviews/`:

| Review | Scope | Verdict | Outcome |
| --- | --- | --- | --- |
| A1 | Admin authentication and records | Reject until fixed (1 critical, 3 high) | Fixed in 0062 |
| A2 | User section and desktop | Changes required | Fixed in 0062. A2-01 and A2-02 are left to payments stage 4 (see below) |
| A3 | Re-review of the 0062 fixes | Approve with fixes (3 medium, 5 low) | Fixed in 0063 |

## Open items

1. **Owned by the payments thread (stage 4):**
   - Pricing trades from the admin's USD price (A2-01).
   - Checking the fixed-price policy on the taker and arbitrator side (A2-02, A1 M4).
   - Expiring open offers when a market's policy changes. The admin screen says this honestly for now.
2. **Expired certificates** (A1 H1, accepted limit): with no central server, nodes cannot prove when a record was
   really signed. Someone holding an expired but unrevoked admin key could still sign records dated inside its old
   validity window. Rule: always revoke a key when its certificate expires or the person leaves. The Admins tab
   flags expired keys that have not been revoked.
3. **Smaller items from review A3:**
   - Records from revoked admins are still stored.
   - The audit log API has no pages.
   - Offers cannot be cloned or edited across a fee change.
   - Publishing still runs on the desktop's screen thread.
   - The Admin button is checked once at start.
   - Upgrading from 0060 or 0061 drops old-format revocations (testnet only).
4. **Before release:**
   - A lawyer reviews the declaration wording.
   - Choose who holds the root key and how many admins there are.
   - Set the launch trading fee.
   - Provide a Cairnport support link.
5. **Later stages:**
   - Payment-watcher status on the trade, dispute and admin screens.
   - The swaps admin screen (it calls the swap seller's `set_fixed_price` when the VEY/BTC policy changes).
   - An end-to-end testnet trade on a fixed-price market.
