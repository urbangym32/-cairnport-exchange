# Reviews of Haveno 0035 (3e00820) and what was done

Reviewers:
- msitarzewski/agency-agents "Code Reviewer"
- msitarzewski/agency-agents "AppSec Engineer" (`security/security-appsec-engineer.md`)

Both reviews were read-only. Their inputs were the 0034c..0035 diff, the full Cairnport classes, `witness.py`, `recover_trapped.py`, the tests, and the closure evidence on jar `2009a144…`.

**Verdicts (both):**
- No weakening relative to 0034c.
- No path that loses funds or signs without the witness.
- Fit to continue on the isolated testnet.
- Not cleared for mainnet.

Two findings were partial fixes of in-scope bugs: R1/P1 and R2/P2. Both were fixed in 0036 (`1911e50`).

## Findings and dispositions

| ID | Sev | Finding (short) | Disposition |
| --- | --- | --- | --- |
| R1 / P1 | minor / low | A consistent edit of the guard files that changes a payout record's status (SETTLED, SUPERSEDED, REJECTED) without removing it still passed the payout containment check, so a conflicting allocation could be signed. | **Fixed in 0036 for SETTLED and SUPERSEDED.** A record with either status frees the escrow only with evidence it can check: the escrow spent on-chain, or a recorded superseding ruling. REJECTED is only limited to ruling payouts. Neither the ruling's date nor any evidence is checked (final reviews CR-F1, AS-F1). Guard checks show that a normal payout is refused for each status, and `guard-checks-0036b` documents the REJECTED case. Remaining risk (an edited REJECTED status, a fabricated ruling record) is backlog K2. |
| R2 / P2 | minor / low | The witness policy was not checked when the maker accepts a take, when the arbitrator joins a trade, or when offers are republished. | **Fixed in 0036** in TradeManager (maker and arbitrator), handleSignOfferRequest, and preventedFromPublishing. Covered by a jar bytecode check. Live reachability is limited by the missing price feed (T14). |
| R3 | minor (test) | The "witness lost the record" check did not reach the new 404-after-use branch. | **Fixed:** a new guard check sets acknowledged 0 after use and has the witness answer 404. 0034c would sign. |
| R4 | minor (test) | Assertions accepted any `recovery_required`. | **Fixed:** they assert the witness-mismatch reason. |
| R5 / P5 | minor / info | Settings could be loosened before Config was constructed. | **Fixed in 0036**, with a settings check in the hook checks. |
| R6 | minor | A resume file was not tied to the review stop it answers. | **Fixed in 0036:** a file older than the stop is set aside as `.stale-<time>`. s21 now writes the resume file while the node is stopped. Live check: `p4-s21-maxspends-final0036c`. |
| R7 | info | Dead branch in the cap path. | Removed (0036). |
| R8 / P3 | info / low | K = SHA-256(token) is the whole key. `node-tokens.json` is therefore secret, and the witness is authenticated with the node's own key. | Docs corrected (compose, TESTNET). Architecture: backlog K1 (witness-held signing key) and K6 (TLS). |
| R9 | nit | Counters never dropped. | Dropped at FINAL and TRAPPED (0036). |
| P4 | info | The `allowNoWitness` hook lifts the policy for never-witnessed trades on the testnet. | By design, gated to the testnet. Backlog K4: compile the hooks out before mainnet. |
| P6 | info | The bytecode scan missed concatenated names. | Fixed: constant-pool check (0036 hook checks). |
| P7 | info | The nonce cache is lost when the witness restarts. | Backlog K12 (harmless under compare-and-set). |
| P8 | info | Token file mode is not checked by the node. | Backlog K8 (testnet nodes share one uid). |
| P9 | info | A null acknowledged digest is accepted (legacy). | Backlog K13. |
| P10 | info | Plain HTTP. | Backlog K6. |
| CR (f6b3f44) N2 | nit | Records encoded by another trade's save. | Backlog K15. |

## Checklist reclassifications from the reviews

- **B3:** "partly fixed" on 0035. Fixed in 0036.
- **B1:** "partly fixed" on 0035. Fixed in 0036.
- **B5:** the wording now says "attention note".
- **T2:** the FAIL row on t0035 came from the harness criterion. The final run passes 12/12.
- **O1:** "records stay LIVE" is recorded as a known cosmetic gap (K14), not as a PASS.
