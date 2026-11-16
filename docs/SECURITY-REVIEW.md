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
| L3 | Wallet RPC is unauthenticated on the isolated network. | Accepted for disposable testnet wallets. **Production must use rpc-login, bind to loopback or a socket, and restrict RPC.** Carried to Phase 4/8. | n/a |
| L4 | The fee split between recipients wasn't pinned, so a proposer could push the whole fee onto the other party. | `verify_payout` recomputes the exact split wallet2 uses (`get_adjusted_dsts`) and requires exact amounts. | `verify-payout: fee pushed onto …` rows. The old Phase 3 checker accepted these. |
| L5 | `RUN_ID` went unquoted into `sh -c`. | `RUN_ID` must match `[A-Za-z0-9_]{1,32}`. | Code. |
| L6 | The checksum list lived in the tree it protects, and unlisted files weren't caught. | `build-image.sh` pins the checksum list's SHA-256 (the copy published at `veylorah-wallet@732625c`), checks every file, and fails on unlisted files. | Ran locally: 3,977 files pass; an added dummy file makes it fail. Still in-repo, so it doesn't stop someone who can change both. A signed list is a Phase 9 item. |

Areas the reviewer found clean: secrets in committed files and evidence (no
keys, seeds or passwords), exception text, build secret handling, base image
pinning, non-root runtime, network isolation apart from M5/L2, and volume
cleanup.
