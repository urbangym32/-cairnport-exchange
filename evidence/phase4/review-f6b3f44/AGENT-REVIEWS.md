# Agent reviews for the review of f6b3f44 (Haveno 0033, tools/recover_trapped.py)

Agents: msitarzewski/agency-agents "Code Reviewer" (engineering/engineering-code-reviewer.md) and "AppSec Engineer"
(security/security-appsec-engineer.md). Both were read-only: no edits, builds, runs or network.

1. First pass, on the first cut of 0033 and the tool: `CODE-REVIEW-first.md` (F1-F11), `APPSEC-REVIEW-first.md`
   (N1-N5, I1-I4). Fixed before the final build: F1 F2 F3 F4 F7 F8 F9 (final depth raise-only), N1 N2 N3 N4 (TESTNET
   only), I1 I3.
2. Second pass, on the final tool and final 0033, including every change after the first pass (ctkey source check,
   duplicate extra fields, tamper raw save, s19 harness changes): `CODE-REVIEW-FINAL.md`, `APPSEC-REVIEW-FINAL.md`.

Verdict of both: no blocker and no path that loses funds; every remaining path fails closed (inputs stay reserved, or
a replacement spends the same key image). Fit for continued isolated-testnet piloting, not for mainnet.

Open after the second pass (not fixed in this round; listed in docs/FEE-REVIEW.md "Remaining limitations"):
- Code Reviewer: F5 (invalid-rejection and 3-spend paths untested live), F6 (non-invalid rejection retried forever),
  F8 partly (no cd-sources tamper mode), F9 partly (literal-only hook scan of the source tree), F10 (no downgrade),
  F11 (IPv6 case skipped), new N1 (first-cut `spendhex.*` keys unreadable; no such file on this testnet, checked),
  N2 (records changed outside the class lock), N3 (rejection counter not reset).
- AppSec: N4 partly (hooks gated, not compiled out), N5 (other `cairnport.*` safety settings not network-gated),
  F1 (as a normal user the listener is proven by uid, not process), F2/F4 (info), F3 (dummy outputs, ring size),
  F5 (state file umask, `.tmp` left on failure, default wallet password accepted). AppSec F6 (no recorded identity or
  hook results): recorded in `evidence/review-fixes/tool-identity-*-fee0033.txt` and
  `haveno-test-hook-checks-fee0033.txt` (the review packet did not include them).
