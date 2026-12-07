# AppSec review 1 of PHASE5-FCMP-PAYOUT-DESIGN.md (agency-agents "AppSec Engineer", read-only)

Verdict: roles stay inside 2-of-3; Haveno cannot make the wallet reuse a nonce (worst case is liveness). The design as
written does not work without the fixes below. Status column is filled in as fixes land.

| # | Sev | Finding | Status |
|---|---|---|---|
| 1 | Blocker | Arbitrator idles and closes its wallet (also Windows backup, proxy change, deep reorg, unresponsive wallet), wiping a dispute proposal nonce; nothing re-proposes | Open (dispute phase): pin wallet while PROPOSED, re-proposal driver |
| 2 | High | Phase 4 freshness rule blocks P completion and loops Q | Fixed in first cut: FCMP++ sets skip the CLSAG freshness rule; witness/allocation/recovery/suspension kept |
| 3 | High | Q partial stored as signed payout; seller resends a dead proposal after restart | Fixed in first cut: partial kept separately (ProcessModel), never submitted; seller renews on start / nonce loss |
| 4 | High | Supersede rule: a COSIGNED NORMAL record blocks a later ruling | Open (dispute phase) |
| 5 | Medium | Failure table: tampered/late partials also give "nonce not available"; retry-the-same errors; misbehaving-signer grief | Partly: renew only when the proposal is not live in this process; rest open |
| 6 | Medium | describe_transfer does not verify complete sets | Fixed: Q refuses a set that already has a hash; P refuses a "partial" that is complete |
| 7 | Medium | Fee-estimate payout at Q runs after signing and changes state | Fixed for FCMP++: fee cap and daemon-estimate check before signing, no estimate payout |
| 8 | Low | Q can make many partials for one proposal (safe) | Kept partial is resent instead of re-signing |
| 9 | Low | Error strings; empty tx_hash_list | Handled (empty == absent) |
| 10 | Info | Nonce safety holds; COSIGNED must count as live until the escrow is spent; wallet persists seeds in its cache | Noted for Veylorah review before mainnet |
| 11 | Info | Arbitrator co-signs NORMAL only with the buyer's PaymentSentMessage (keep) | Kept (existing check) |
