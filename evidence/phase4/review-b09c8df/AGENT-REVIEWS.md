# Agent reviews for the review of b09c8df (s8b fix, Haveno 0034)

Agents: msitarzewski/agency-agents "Code Reviewer" (engineering/engineering-code-reviewer.md) and "AppSec Engineer"
(security/security-appsec-engineer.md). Read-only: no edits, builds, runs or network. Three passes each, every pass
on the then-current build, the last one on the final 0034c (haveno 19fb9a6) with the live testnet evidence and docs.

| Pass | Build | Found | Fixed in |
| --- | --- | --- | --- |
| 1 | first cut (60fbc61) | Both: M1, the digest covered payouts only, so an old backup or clone with no payouts yet could take the live copy's witness state (shown: backup signs, live copy locked out). Code Reviewer m1-m6, i1-i4; AppSec M2, M3, L1-L3, I1, I2 | 0034b (a7f1add): per-save random id in the digest; tests for fork, catch-up, payout-record crashes; cap re-read; halt after the 409 re-PUT |
| 2 | 0034b | Code Reviewer N1: in-flight 0033 trades would stop in recovery on upgrade (digest format). AppSec L4, L5, I3 | 0034c (19fb9a6): legacy digest for files without a save id; upgrade check; cap re-read rate-limited; jar hashes in evidence |
| 3 | 0034c + live evidence + docs | No code blocker. Doc corrections D1-D4 (placeholders, overstated "never matches", missing limitations, "failed runs kept" wording) | Docs corrected |

Verdicts (final): Code Reviewer: approve for continued isolated-testnet testing. AppSec: 0034c does not weaken any
protection 0033 had; it fixes s8b at its confirmed cause and adds one (no signing of a witnessed trade without the
witness). Both: mainnet stays on hold; M2 and M3 before any mainnet consideration.

Full reports: `CODE-REVIEW-FINAL.md`, `APPSEC-REVIEW-FINAL.md` (each has a table of every finding from all passes
with its final status).
