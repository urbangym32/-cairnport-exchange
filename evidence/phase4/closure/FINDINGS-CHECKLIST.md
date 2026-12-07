# Phase 4 closure: consolidated findings checklist

**Final build:** Haveno v1.13.0 `6af6f0bd` plus `patches/haveno/0001..0036`. 0035 = `3e00820`, 0036 = `1911e50`.
- daemon.jar `a82f5dacd2ac63c1ad9781d10aed3a74f32cc843f0643502f42c88afc059b69f`
- seednode.jar `5795644ec4985dc283720d780068ba90b2ea218ad7b8e0e35ce9f5e132552eb3`

These are the same hashes as in the haveno container, which the suite printed at its start.

**Sources.** The reviews of b09c8df, f6b3f44 and 8972622 (Code Reviewer and AppSec), the "Remaining limitations" section of `docs/FEE-REVIEW.md`, and the reviews of 0035 (`REVIEW-0035.md`). Duplicates are merged, and every source ID is kept in brackets.

**What an ID's "Fixed in" means.** 0035 fixed the items found before closure. 0036 fixed what the reviews of 0035 found.

Architectural limitations are in `BACKLOG.md`. No bug was moved there.

## A. Bugs

| ID | Finding [sources] | Fix | Verified by | Status |
| --- | --- | --- | --- | --- |
| B1 | **Witness enforcement was a per-trade local flag.** [AppSec M2, CR m5, AppSec P2, CR R2] | Node policy (0035): offer, take, sign, record and operator recovery all refuse without a witness and this node's key. 0036 adds the same check when the maker accepts a take, when the arbitrator joins a trade or signs an offer, and before open offers are republished. | Guard checks: policy x5. Hook checks: a jar bytecode check that the three 0036 call sites call the policy. Live `p4-s20-nowitness-final0036` PASS. | Fixed |
| B2 | **The witness was not authenticated or pinned.** The bearer token travelled in plain HTTP, and shared-token mode let nodes write each other's records. [AppSec M3, I2] | Per-node HMAC keys on requests and on responses, with a nonce and a time; replay cache; bearer and shared modes removed. The URL and key fingerprint are pinned per trade. | `p4-s13-final0036` 14/14. Guard checks: a fake witness, the same witness under another URL, and a changed key are all refused. | Fixed. Residual K1 in the backlog: the witness proves itself with the node's own key. |
| B3 | **Acknowledgement integrity.** The acknowledged digest was not compared, a 404 after use was accepted, the witness let a write drop payout records, and a consistent edit could mark a payout record resolved. [AppSec L1, P1, P9; CR i1, R1, R3] | Acknowledged digest persisted and compared (0035). Every witness payout record must be held locally (0035). The witness is append-only (0035). A 404 after use is a mismatch (0035). Since 0036, a record that is not LIVE frees the escrow only with evidence it can check: settled requires the escrow spent on-chain, and superseded requires a recorded newer ruling. A rejected status cannot be checked locally. 0036 only limits it to rulings: it frees the escrow for any arbitrator-ruling payout, with no check on the ruling date (final reviews CR-F1, AS-F1). | Guard checks: dropped record; status edited to each of the three values, and a normal payout is still refused for each; acknowledged 0 after use with a 404 (0034c would sign). `guard-checks-0036b.txt` adds two checks. With the status edited to REJECTED, a ruling payout with another allocation is not refused; this documents K2. With the record LIVE, the same ruling payout is refused. s13 append-only. | Fixed for dropped records, settled and superseded. Residual K2 in the backlog: an edited REJECTED status, or a fabricated ruling record. Both need write access to the node's data, which already includes the wallet. |
| B4 | **Files had the default umask.** A failed save left a `.tmp` holding signed hex, and TRAPPED wrote the hexes once more before purging them. [AppSec F5, I3] | Files created 0600; the `.tmp` is deleted on failure; hexes are purged in the same save that sets TRAPPED. | Guard check "600 600 0". RecordChecks. | Fixed |
| B5 | **Rejection counters were in memory only, and a non-invalid rejection retried forever.** [AppSec N2, CR F6] | Counters persisted. Back-off from 60 s, doubling, up to 6 h; "OPERATOR ATTENTION" from the 5th rejection. The identical spend keeps being retried, because re-sending it is harmless. Counters are dropped at FINAL and TRAPPED (0036, CR R9). | RecordChecks. Live `p4-s21-backoff-final0036` PASS: delays 5, 10, 20, 40, 80 and 160 s, attention from the 5th, no replacement. | Fixed (the earlier wording said "operator review"; it is an attention note) |
| B6 | **A relayed hash that differed from the planned one was not stopped.** The planned hex was filed under the relayed hash. [AppSec N3/F4] | The hex stays under the planned hash and the relayed hash becomes a candidate. Recovery stops in OPERATOR_REVIEW, as it now also does at the 3-spends limit. Since 0036 a resume file must be newer than the stop it answers (CR R6). | Live `p4-s21-mismatch-final0036` 7/7. Live `p4-s21-maxspends-final0036c` 8/8. | Fixed |
| B7 | **Locking.** The witness helpers relied on the caller's lock, and fee approval changed records outside the trade lock. [CR i4] | Helpers synchronized; approval runs under the trade lock. | Code review (both reviewers). | Fixed |
| B8 | **Safety settings could be loosened on any network.** [AppSec N5, P5; CR F9, R5] | They can only be tightened off VEY_TESTNET (0035), and never before Config is constructed (0036). | Hook checks: the settings check (before Config, testnet, stagenet, mainnet). | Fixed |
| B9 | **Recovery tool.** It defaulted to the password "password", did not check the password file mode, and did not bound ring size or dummy outputs. [AppSec I3, F3, F5] | No default password; the password file must be 0600; `ring_size == 16`; `dummy_outputs <= 1`. | `tool-unit-tests-0035.txt` 29/29. Live identity check (user 8/8, root 3/3) and auth check `-final0036` ok. | Fixed |
| B10 | **The hook scan read source only.** [CR F9, AppSec N4, P6] | Bytecode scan of the jar under test. 0036 also checks every `cairnport.test.` constant in the constant pool, including concatenation recipes. | `hook-checks-0036.txt` 24/24. | Fixed |

## B. Missing tests

| ID | Test [sources] | Outcome |
| --- | --- | --- |
| T1 | Invalid rejections: two rejections, then a replacement; the 3-spends stop [CR F5] | `p4-s21-invalid-final0036b` 8/8 PASS. The stop at 3 spends: `p4-s21-maxspends-final0036c` 8/8 PASS, including a stale resume file set aside. The earlier `-final0036b` FAIL is kept; it was caused by the harness not mining during the review. |
| T2 | s18 tamper with sources [CR F8] | `p4_s18_tamper_final0036` 12/12. Every tampered construction set is refused, including the sources case, where wallet-rpc refuses it with "global index mismatch". |
| T3 | Ack-saved crash right after a payout record [CR m1] | Guard checks PASS. |
| T4 | Witness-offer cap [CR m4] | Guard checks PASS: at the cap the skip is logged once, the guard writes again when the witness is back, and a copy taken at the cap stays blocked. 0035 also clears the list when the witness holds exactly the acknowledged state. A deadlock at the cap was suspected, but the same run on 0034c also signs (`before-fix-0034c.txt`), so it is not counted as a reproduced bug. |
| T5 | Crash on the 409 re-PUT [CR m6] | Guard checks PASS: halt at `witness-accepted-retry`. |
| T6 | Assert the witness-mismatch reason [AppSec L5, CR R4] | Every such check now asserts `guard_state_does_not_match_the_external_witness`. |
| T7 | Witness-policy negative tests [AppSec M2] | Guard checks x5. Live s20 nowitness PASS. The maker side is covered by a static check only; see T14. |
| T8 | Witness authentication and append-only | s13 14/14, plus the guard identity checks. |
| T9 | IPv6 identity [CR F11] | Unit tests on synthetic `/proc/net/tcp6`. Live: not possible, the kernel has no IPv6 (backlog K16). |
| T10 | Identity and hook checks on the final build [AppSec F6, I4] | `tool-identity-user-final0036.txt` 8/8, `-root` 3/3, `tool-auth-final0036.txt` ok, hook checks 24/24. |
| T11 | UNECONOMIC | `p4-s21-uneconomic-final0036` 7/7. |
| T12 | Recovery file modes, mismatch stop, persisted counters | RecordChecks; live mismatch and backoff. |
| T13 | Full suite on one pinned build | Done; see CLOSURE-REPORT for every run. |
| T14 | Maker accepting a take without the witness [new for 0036] | `p4-s20-makerpolicy-final0036` FAIL is kept: its check required a refusal line from the republish path. That path is never reached on this testnet, because Haveno waits for an external price feed before republishing and the isolated network has none (bob's log: "Exhausted price provider list"). Without republishing, a stopped maker's offer leaves the book, so the take failed with "offer not found" and no trade was created. The code path is verified by a bytecode check of the jar. It is reviewed by both reviewers, and not exercised live. |

## C. Documentation corrections

| ID | Correction [sources] | Done |
| --- | --- | --- |
| D1 | "another copy of the same snapshot never matches" was overstated [AppSec D1] | PHASE4-RESULTS 0034 section (corrected in 0034) |
| D2 | Witness limits were not stated next to the claim [AppSec D2, CR D2] | PHASE4-RESULTS closure section and Limitations |
| D3 | Placeholders, and "failed runs kept" without rows [AppSec D3, CR D1, D3] | PHASE4-RESULTS (0034 round) |
| D4 | s19 and s16 still listed as blocked [CR D4] | PHASE4-RESULTS (0034 round) |
| D5 | Evidence headers lacked commit and jar hash [AppSec L4] | Guard and hook check files have them. The tool check files (`tool-*-final0036.txt`) have no header: the chain that wrote them printed the jar hash first, and their run id names the build (final review AS-F6). |
| D6 | No-downgrade note [CR F10] | TESTNET.md |
| D7 | `node-tokens.json` described as "only token hashes", although those hashes are the MAC keys [AppSec P3, CR R8] | compose.testnet.yml, TESTNET.md |
| D8 | B5 wording: an attention note, not a review state [both reviewers] | This checklist, PHASE4-RESULTS |

## D. Operations

| ID | Item | Outcome |
| --- | --- | --- |
| O1 | Recover the 0033 s8b trade `fnYvAOkm` | Done (`p4-o1-recover-s8b-0035`, `-0035b`): operator recovery with the escrow proven unspent. Payout `ec6590b4…` was mined at block 60617, and the amounts equal the agreed terms. The records stayed LIVE after the payout (backlog K14). |
