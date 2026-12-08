# Admin and user sections: stages 2 and 3 results

Date: 8 December 2026. Network: isolated VEY testnet on loopback only. Mainnet was not touched.

## What was built

**Stage 2** (Haveno patches 0065 to 0068, 0110, 0111):

- Payment status (automatic BTC/XMR payment watching) on the trade, dispute and admin screens, and in the API
  (`GetPaymentStatus`).
- Swaps admin screen: the seller's fixed swap price (`set_fixed_price`), with the rising-sequence rule.
- User Swap screen: buy VEY with BTC, and the guided XMR to BTC to VEY route. The swap program is supervised so a
  running swap is never left without it.
- Watch-key settings for BTC (xpub) and XMR (view key) payment accounts.

**Stage 3** (Haveno patch 0070), from Dave's request for hardware-key multisig admin keys and an emergency pause:

- **Two of three root keys.** An admin certificate counts only once a second root key has approved it, and only for
  records after that approval. A revocation counts only when two root keys back it.
- **Hardware keys.** Root and admin keys can stay on a hardware wallet that signs Bitcoin messages. The node keeps
  only the public key.
- **Co-signing.** Fee changes, fixed/market switches, first or lowered confirmation tiers, long pauses and ending
  someone else's pause wait for a second admin's co-signature within 72 hours.
- **Emergency pause** (new SAFETY role): one admin up to 6 hours, once a day; up to 7 days with a co-signature. It stops
  new offers and takes on a market or on all markets, and ends by itself.
- **Confirmation tiers** as signed records, which the payments code (patch 0100) uses for value-scaled
  confirmations.
- At most 50 bans in force per admin.

How to use it: [ADMIN-GUIDE.md](ADMIN-GUIDE.md).

## Reviews

| Review | Scope | Result |
| --- | --- | --- |
| A4 | Stage 2 | Rejected the swap screen until the swap program is kept running; fixed in 0067 |
| A5 | Stage 2 fixes | Approved with fixes; fixed in 0068 and 0111 |
| A6 | Stage 3 | Rejected (one admin could set the first fixed price, one root key could undo changes, and more); fixed |
| A7 | A6 fixes | Rejected (a fork could undo co-signed work; one root key could suspend both signers); fixed |
| A8 | Redesign | Rejected the "suspension" design; suspension was removed, revocation needs two root keys |
| A9 | A8 fixes | Rejected (certificate renewal on forks, ban flood); fixed |
| A10 | Final | Accepts against all three hard rules; its one finding (back-dated bans) fixed with the 50-ban cap |

Reviews are in [admin-user/reviews](admin-user/reviews/).

## Tests

- Unit tests: `CairnportAdminTest` 51/51. With the payments patches up to 0100 applied: `CairnportSecurityPassTest`
  20/20 and `CairnportFcmpTest` 4/4.
- The whole patch series (0001 to 0111, including payments 0094 to 0100) applies in number order with plain `git am`
  on Haveno v1.13.0, and core, desktop and daemon compile.
- Live P2P test on three nodes (seed, alice, bob): `tests/admin/live_stage3.py`, **26/26 pass**
  ([run](../evidence/admin/live-stage3-run.txt)). It covers: one root key refused, import after the second root
  approval; a hardware-key admin (`tests/admin/HwSign.java` stands in for the device); a signature from the wrong key
  refused; fee, first fixed price and first tiers pending then applied after a co-signature on both nodes; a 60-minute
  BTC pause seen on the other node; a second pause within 24 hours refused; another admin cannot end the pause alone;
  identical audit logs on both nodes; one root key cannot revoke; two root keys revoke and the revoked admin's
  co-signature stops counting.
- Payment status captured during the payments thread's stage 4/5 testnet trades:
  [evidence/admin/stage2-payment-status](../evidence/admin/stage2-payment-status/).

## Known limits (accepted, documented)

- A second key holder can co-sign a back-dated record and revive a lapsed proposal (needs two keys).
- If a forked admin's price is dropped, a later honest price can fail the 10x step check against the older price.
- A stolen MODERATION key can keep up to 50 bans in force until two root keys revoke it.
- One root key alone can end one-admin pauses (by a revocation waiting for a second root key).
- The hardware device shows only a hash. Check the action in the app before signing.
- Release holds during a pause come from the payments patch 0100. The pause itself does not stop running trades.

## Upgrading the testnet

Nodes running stage 3 need two root approvals for every certificate. Certificates issued before stage 3 need a
`ROOT_APPROVE_CERT` record from a second root key (`CairnportAdminTool approve-cert`) before their admins can act
again. Mixed old and new nodes will disagree on pending records, so upgrade all nodes together.
