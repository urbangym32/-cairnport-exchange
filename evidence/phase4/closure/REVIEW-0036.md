# Final reviews of Haveno 0036 (1911e50) and what was done

The reviewers were the msitarzewski/agency-agents "Code Reviewer" (CR) and "AppSec Engineer" (AS). Both reviews were read-only. Their inputs were:
- the 3e00820..1911e50 diff and the Cairnport classes and call sites;
- `witness.py` and `recover_trapped.py`;
- the closure evidence and the `*-final0036` rows.

**Verdicts (both):**
- Ready for Phase 5 isolated-testnet testing: YES, with conditions (listed below).
- Not cleared for mainnet.
- Nothing was weakened. Fee code is untouched, and the conflicting-payout check is strictly tighter than in 0035.

| ID | Sev | Finding | Disposition |
| --- | --- | --- | --- |
| CR-F1 / AS-F1 | minor / low | REJECTED_PERMANENTLY frees the escrow for any ruling (DISPUTE) payout, without evidence or ruling order. The docs called this fixed. It needs write access to both guard files (the K2 threat model), and it is not a regression from 0035. | Wording corrected in B3, K2, REVIEW-0035 R1 and PHASE4-RESULTS. `guard-checks-0036b.txt` (140/140, same jar) adds two checks: the REJECTED edit is not refused for a ruling payout (this documents K2), and the LIVE baseline is refused. The code was not changed in Phase 4, because a rejection cannot be verified locally (a ruling date in the same files is just as editable). Hardening is listed under K2 for Phase 5, and the real fix (countersigned rulings and status) is K2 in Phase 6. |
| CR-F2 / AS-F3 | minor | The s10c and s15 payoutevict outcomes were pending. | Rerun; see PHASE4-RESULTS. |
| CR-F3 | minor | The trade blamed for the s15-small 0.26 FAIL was not named or settled. | The leftovers were named and settled with `tests/phase4/settle_leftovers.py`, run `p4-leftovers-final0036`: 71372 (0.26) and ugwui (10.97), maker deposit missing, refunded to the buyer by dispute; 44782 (12.97), an earlier payoutevict attempt, finished normally. See PHASE4-RESULTS. |
| CR-F4 / AS-F2 | minor / low | The maker, republish and arbitrator policy paths are not run live. | T14 is accepted by both reviewers. A Phase 5 entry test is added (backlog K17). |
| CR-F5 / AS-F5 | nit / info | The arbitrator refuses without a NACK. | Backlog K18. |
| CR-F6 | info | SETTLED can never free the escrow, because the on-chain spend check refuses first. | Fails closed, which is intended. No change. |
| CR-F7 | info | The `review.<id>` entry is not dropped on other exits. | Backlog K18. |
| AS-F4 | info | The hook scan misses names built from non-constant parts. | Covered by K4: hooks are compiled out before mainnet. |
| AS-F6 | info | The tool check files have no header. | D5 wording narrowed. |
