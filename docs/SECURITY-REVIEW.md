# Security review of the Phase 2-3 branch

Date: 16 Nov 2026. The review was read-only. It followed the method of the
AppSec Engineer and Secrets & Credential Engineer agent definitions in
`msitarzewski/agency-agents` (commit `8ae61646`). It covered everything on this
branch except `vendor/` (the unmodified upstream snapshot) and build logs. The
reviewer did not run Docker or contact any host.

No Critical or High findings. Every Medium and Low finding is listed below with
what was done about it. The last column points to the test that shows the fix
working, or says it is not tested.

| ID | Finding | Fix | Verified by |
| --- | --- | --- | --- |
| M1 | The payout checker ignored `unlock_time`, dummy outputs, payment id and `tx_extra`. A payout with the right amounts could still lock the funds for years. | `escrow.verify_payout` refuses a non-zero unlock time, dummy outputs, a payment id and any non-standard `tx_extra` field. | `verify-payout: tx_extra parser` rows. Stock wallet-rpc can't build a non-zero unlock time, so that refusal is **not tested end to end**. |
| M2 | The fee bound was skipped when the wallet didn't report tx weight. | Missing weight is now a refusal. There is also an absolute fee cap (0.01 VEY) on top of the ±25% estimate check. | Code; not tested (current wallets always report weight). |
| M3 | `escrow.sign` signed any tx set without checking it. | `sign()` takes the signer's own agreed terms and runs `verify_payout` first. | `verify-payout` rows. |
| M4 | A backup taken between a sync and a signature can sign a second, different payout: nonce reuse and a conflicting payout. | Rule R5: no signature without a fresh sync since the last signature or since a restore from a backup. `sign()` enforces it in-process; Phase 4 must persist it. R6: store before releasing a signature. | `multisig-conflict` rows: `escrow.sign()` refuses, and the raw wallet call shows the hazard is real. |
| M5 | The isolation check didn't test the host's bridge address (172.31.250.1). | Added probes to the gateway on ports 22, 53, 80, 443, 3128, 8080 and 2375, plus an IPv6 default-route check. | `evidence/isolation-*.txt` (latest run). |
| L1 | An unset `WALLET_PASSWORD` silently gave wallets an empty password. | Wallet create/open/restore now refuses without it. | Code. |
| L2 | Isolation probes reported PASS if `nc` itself failed. | The probe checks that its tools exist, runs a positive control connect to node-b, and treats a docker exec error as FAIL. | `evidence/isolation-*.txt`. |
| L3 | Wallet RPC is unauthenticated on the isolated network. | Harness wallet RPCs (172.31.250.21-24, Phase 2-3 tests only): accepted for disposable testnet wallets. **Haveno's wallet-rpc (Phase 4) is not unauthenticated**, which earlier Phase 4 docs said wrongly: each instance gets a random 32-byte login through a 0600 config file deleted after start, binds to 127.0.0.1 only, and keeps the login out of its arguments. s11 checks this for every running instance (25 processes, 176 PASS): 401 without or with wrong credentials, file gone, not reachable from another host, environment and memory unreadable by another uid. **Residual:** root, or code running as the Haveno user, can read the login from memory and bypass the guard; production must run Haveno under its own uid on a host with no other untrusted code. | `s11_walletrpc_access.py` (p4-s11-run1) |
| L4 | The fee split between recipients wasn't pinned, so a proposer could push the whole fee onto the other party. | `verify_payout` recomputes the exact split wallet2 uses (`get_adjusted_dsts`) and requires exact amounts. | `verify-payout: fee pushed onto …` rows. The old Phase 3 checker accepted these. |
| L5 | `RUN_ID` went unquoted into `sh -c`. | `RUN_ID` must match `[A-Za-z0-9_]{1,32}`. | Code. |
| L6 | The checksum list lived in the tree it protects, and unlisted files weren't caught. | `build-image.sh` pins the checksum list's SHA-256 (the copy published at `veylorah-wallet@732625c`), checks every file, and fails on unlisted files. | Ran locally: 3,977 files pass; an added dummy file makes it fail. Still in-repo, so it doesn't stop someone who can change both. A signed list is a Phase 9 item. |

Areas the reviewer found clean: secrets in committed files and evidence (no
keys, seeds or passwords), exception text, build secret handling, base image
pinning, non-root runtime, network isolation apart from M5/L2, and volume
cleanup.

## Independent review of PR 1 (commit b880922), Phase 4

Six findings from Dave's independent review. Each was fixed in its own commit
with a regression test. Details, raw-result pointers and what each test does
not show are in `docs/REVIEW-FIXES.md`. "Status" reflects what was tested, not
only whether a test row says PASS.

| # | Finding | Fix | Verified by | Status |
| --- | --- | --- | --- | --- |
| R1 | Reorg test did not prove 300 accepted blocks were detached | Records common ancestor, old tip, new tip; asserts ≥ 300 detached; checks deposit and guard recovery. Phase 3d report corrected, evidence kept. In Haveno: the scenario found that the reorg watch did not run while the trade wallet was idle; patches 0011 and 0012 add a daemon-only check on every poll, every block and before each confirm | `review_fixes.py deepreorg` (r4-r6); Haveno `s6_reorg` (runs 4, 8, 9 FAIL kept; run 10 PASS); `guard_checks.sh reorg` | Fixed for the tested depths (300 blocks in the wallet layer, 29 in Haveno). **Wallets stop syncing at reorgs deeper than 100 blocks (wallet2 max-reorg-depth) and need an operator rescan.** A reorg after payment-sent, or racing a payout broadcast, not tested |
| R2 | Freshness checked before `verify_payout`, which can reopen the wallet | Open, validate, then freshness immediately before signing, under one lock (Python and Haveno) | `review_fixes.py switch` (r3, PR 1 control reproduces the defect); `guard_checks.sh reopen` | Fixed. Haveno path tested on the guard class, not in a live switch |
| R3 | Missing guard became an empty history | Escrow index / anchor + mirror; missing or unreadable → recovery required | `guardgone`, `corrupt`, `copy`, `rollback`; `guard_checks.sh` 4 cases; Haveno `s5_backup` | Fixed for missing, corrupt and partial rollback. Full rollback of wallet and all guard copies, and copies on another host: detected through the external witness (patches 0014-0015; 8 guard checks; s12 run3 live). **Only as strong as the witness's independence**: it must be held by another party in production |
| R4 | Crash claim based on RPC exceptions | Halt injected at each guard save stage (3 Python, 6 Haveno) | `savecrash`; `guard_checks.sh` 6 stages | Fixed for the guard writes. wallet2's own file write not instrumented. Earlier claim reworded, evidence kept |
| R5 | `tee` hid build failures; packages unpinned; reproducibility unproven | `pipefail`; failing-build check; package list recorded; two clean builds compared | `check-build-failure.sh`; `compare-clean-builds.sh` | Failure propagation fixed. Two same-day builds identical. apt inputs now pinned to `snapshot.ubuntu.com` at 20261117T000000Z; a --no-cache rebuild from the snapshot gave the same 151 runtime and 160 Haveno packages and byte-identical VEY binaries as the tested images (`evidence/remaining/pinning/`). Not checked on another host |
| R6 | Safeguards were Python helpers only | Ported into Haveno (patches 0001, 0003-0013) and applied at every payout create, sign and submit path; scenarios and an automated PR review found and fixed six integration defects (0007-0013) | Haveno scenarios s1–s10 (run 12 on the final build), guard checks 33/33 | Applied in all paths found. Direct wallet-rpc access refused except to root or the Haveno uid (s11). All scenarios rerun on the 0013 build; s1, s2 SELLER and s12 run with the witness on 0015 |
