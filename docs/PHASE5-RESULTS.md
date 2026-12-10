# Phase 5 results: 50-trade pilot on Veylorah FCMP++ (isolated testnet)

Status: complete on the isolated FCMP++ QA testnet (loopback only, rule set 18 from height 140). Not production
ready; nothing here touched mainnet, the public testnet, live Veylorah servers, real wallets or real funds.

## What was tested

Two traders (alice = buyer/taker, bob = seller/maker) and one arbitrator, each a Haveno daemon (v1.13.0 + Cairnport
patches 0001-0043), against one isolated Veylorah FCMP++ node pair on 127.0.0.1 (node A 38081, node B 38181,
exclusive peers, fixed difficulty 1). Wallets: veylorah-wallet-rpc built from Veylorahlab/veylorah main 806e8a8 plus
Cairnport patches veylorah-fcmp 0001-0009 (pinned tarball, `evidence/phase5/wallet-bins-SHA256SUMS`).
That was the base for this pilot only. The current base is Veylorah 56207ef (upstream's testnet code with its
security fixes since 806e8a8: 7a53cd2, b0586e0, bc201d6, d0d33ea, abf6a47) plus veylorah-fcmp 0001-0018, which
apply to it unchanged (gap G-VEYBASE); the pilot was not rerun on it.

Trade 1 was the compatibility gate: every deposit and payout had to be FCMP++ in the transaction data (rct type 7,
an FCMP++ proof, no CLSAG, no ring members, Carrot outputs), else the pilot stopped (FORMAT_STOP). It never fired
on a real transaction (one false stop in trade 6 was a test race, see below).

Kinds (fixed schedule in `tests/phase5/pilot.py`): 37 clean; arbitrator co-sign with the buyer offline (9, 24, 40);
dispute ruled for the buyer (5, 20, 36) or the seller (12, 28, 44); timeout with the seller offline (16, 32);
one-sided deposits refunded by dispute (48 seller only, 49 buyer only).

## Result

All 50 trades completed. Every deposit and every payout checked is FCMP++. Each trade used a distinct amount
(Haveno refuses a second open offer at the same amount); trade 48 completed on a rerun at 10.311 VEY because the
first attempt's trade stays open in dispute. Evidence: `evidence/phase5/results.jsonl`
(550 PASS, 19 OBSERVED, 11 FAIL, 1 EXPECTED_REFUSAL rows at the time of writing; every failed row is kept).

| Trade | Kind | Amount (VEY) | Trade id | Deposits FCMP++ | Payout FCMP++ | Payout tx | Checks | Fail/observed rows | Result |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | clean (compat gate) | 10.41 | 23595-ac | 6/6 | 1/1 | 8cdefb133133ff08 | 34 pass | 3 | completed |
| 2 | clean | 2.346 | f5iu7agd | 2/2 | 1/1 | b5380a45a792a1fa | 9 pass | 0 | completed |
| 3 | clean | 2.519 | HTVuk-3d | 2/2 | 1/1 | 70e62b8b64e2d6fe | 9 pass | 0 | completed |
| 4 | clean | 2.692 | HWTQKSFU | 2/2 | 1/1 | cdb066b46012ba5d | 9 pass | 0 | completed |
| 5 | dispute-buyer | 2.865 | 2iero1if | 2/2 | 1/1 | c5db337816422d64 | 11 pass | 0 | completed |
| 6 | clean | 3.038 | QXSTFK-2 | 2/2 | 1/1 | 7c454e83cc559a7b | 9 pass | 4 | completed |
| 7 | clean | 3.211 | iejlpj-5 | 2/2 | 1/1 | 54a51b5780331c44 | 9 pass | 0 | completed |
| 8 | clean | 3.384 | qnZIGWy- | 2/2 | 1/1 | 5000105f832ae95f | 9 pass | 0 | completed |
| 9 | arb-cosign | 3.557 | bicdr-ad | 2/2 | 1/1 | dd5abe3865160d48 | 11 pass | 2 | completed |
| 10 | clean | 3.73 | WiVCfR-0 | 2/2 | 1/1 | aa76dc0d7c7c9aa7 | 9 pass | 0 | completed |
| 11 | clean | 3.903 | jvfufq-2 | 2/2 | 1/1 | 28ec094e3fb3ab0c | 9 pass | 0 | completed |
| 12 | dispute-seller | 4.076 | jH3pvVCo | 2/2 | 1/1 | 3d9f737f3c99c39b | 11 pass | 0 | completed |
| 13 | clean | 4.249 | OXQ9LEOM | 2/2 | 1/1 | 4fe8afa8b890ef89 | 9 pass | 0 | completed |
| 14 | clean | 4.422 | h7oyxnf- | 2/2 | 1/1 | fd4885e325bd059b | 9 pass | 0 | completed |
| 15 | clean | 4.595 | lQYKD-04 | 2/2 | 1/1 | 7be29da23122b894 | 9 pass | 0 | completed |
| 16 | timeout | 4.768 | ujwuuf-1 | 2/2 | 1/1 | 43875efd8a209b09 | 13 pass | 2 | completed |
| 17 | clean | 4.941 | 9h97woez | 2/2 | 1/1 | 72ec29669e9245c9 | 9 pass | 0 | completed |
| 18 | clean | 5.114 | RheKPUrq | 2/2 | 1/1 | 930382a6dadbd366 | 9 pass | 0 | completed |
| 19 | clean | 5.287 | 561702-f | 2/2 | 1/1 | f24a74c93aae4825 | 9 pass | 0 | completed |
| 20 | dispute-buyer | 5.46 | ZGLQR-98 | 2/2 | 1/1 | 4010fcde2ef140d2 | 11 pass | 0 | completed |
| 21 | clean | 5.633 | MxvIP-fc | 2/2 | 1/1 | 18f02cbc5de55206 | 9 pass | 0 | completed |
| 22 | clean | 5.806 | B231GTC- | 2/2 | 1/1 | 63b8877dd062e87c | 9 pass | 0 | completed |
| 23 | clean | 5.979 | MQ8gb62z | 2/2 | 1/1 | 19595a4e85c5ced2 | 9 pass | 0 | completed |
| 24 | arb-cosign | 6.152 | 34941623 | 2/2 | 1/1 | 1dd4894b6bbe0ff3 | 11 pass | 0 | completed |
| 25 | clean | 6.325 | t6IqM-e7 | 2/2 | 1/1 | 391ca52abe733463 | 9 pass | 0 | completed |
| 26 | clean | 6.498 | dechdne- | 2/2 | 1/1 | 74062b5320b70ed1 | 9 pass | 2 | completed |
| 27 | clean | 6.671 | BHXFPTPV | 2/2 | 1/1 | 745da2ef8822405e | 9 pass | 0 | completed |
| 28 | dispute-seller | 6.844 | 5MNj9Qp- | 2/2 | 1/1 | caa366c5db20aec7 | 11 pass | 0 | completed |
| 29 | clean | 7.017 | IWjxX-72 | 2/2 | 1/1 | c8fbb22b1b197117 | 9 pass | 0 | completed |
| 30 | clean | 7.19 | 5760013- | 2/2 | 1/1 | 2e7b341ff5eff139 | 9 pass | 0 | completed |
| 31 | clean | 7.363 | UCIUAZ-3 | 2/2 | 1/1 | 444edb2cf2d0787d | 9 pass | 0 | completed |
| 32 | timeout | 7.536 | OSCAGQDA | 2/2 | 1/1 | 91ab0175847a6877 | 13 pass | 0 | completed |
| 33 | clean | 7.709 | iyueqt-a | 2/2 | 1/1 | 5034c742eb18b4ef | 9 pass | 0 | completed |
| 34 | clean | 7.882 | PQMJHGGN | 2/2 | 1/1 | dda742117cf6ff6f | 9 pass | 0 | completed |
| 35 | clean | 8.055 | 84506102 | 2/2 | 1/1 | fc3507b286c9d7bf | 9 pass | 0 | completed |
| 36 | dispute-buyer | 8.228 | SIfoBid- | 2/2 | 1/1 | e21375ccaf30574d | 11 pass | 0 | completed |
| 37 | clean | 8.401 | 6903818- | 2/2 | 1/1 | d3d6b6c388cab609 | 9 pass | 0 | completed |
| 38 | clean | 8.574 | 08vt8tL- | 2/2 | 1/1 | 7e0e3e2b16e3cc7d | 9 pass | 2 | completed |
| 39 | clean | 8.747 | 90712076 | 2/2 | 1/1 | 4e0ed65097527743 | 9 pass | 0 | completed |
| 40 | arb-cosign | 8.92 | 89678-43 | 2/2 | 1/1 | 3d4935370dadeffb | 11 pass | 0 | completed |
| 41 | clean | 9.093 | 0978531- | 2/2 | 1/1 | 65c0c32f267c6eeb | 9 pass | 0 | completed |
| 42 | clean | 9.266 | VLOW7D-5 | 2/2 | 1/1 | ed4ba51051b3ea2d | 9 pass | 0 | completed |
| 43 | clean | 9.439 | KDYHP-7b | 2/2 | 1/1 | 3ccdb42e971545cf | 9 pass | 0 | completed |
| 44 | dispute-seller | 9.612 | DBMJL-b0 | 2/2 | 1/1 | 0adad814b6c93c56 | 11 pass | 0 | completed |
| 45 | clean | 9.785 | 36890-72 | 2/2 | 1/1 | 98c1c9d47cdbe3c0 | 9 pass | 0 | completed |
| 46 | clean | 9.958 | 9569131- | 2/2 | 1/1 | cdeee22b034aaa59 | 9 pass | 0 | completed |
| 47 | clean | 10.131 | 59016-1d | 2/2 | 1/1 | 91581e4abe52e57f | 9 pass | 0 | completed |
| 48 | one-sided-s | 10.304 | 7pJ3ZM-a | 1/1 | 1/1 | 7d7958d748eb2e46 | 12 pass | 4 | completed |
| 49 | one-sided-b | 10.477 | QMTZM-51 | 1/1 | 1/1 | 55f7607ac46d9b10 | 10 pass | 0 | completed |
| 50 | clean | 10.65 | jDnrxzxY | 2/2 | 1/1 | 270722eac6e5992a | 9 pass | 0 | completed |

Payout tx = first 16 hex digits of the payout (or refund) transaction hash; full hashes are in results.jsonl.

## Findings and fixes (in order)

| Trade | What happened | Cause | Fix |
| --- | --- | --- | --- |
| 5 | Dispute winner waited 28 min for the payout | trader idled while the arbitrator's FCMP++ payout needed its co-signature | Haveno 0039: not idle while a dispute payout is pending; 30-min co-signer polling |
| 6 | Honest complete payout refused; then a false FORMAT_STOP | wallet 0008 first build hashed a parsed tx; test read the payout id before it was set | veylorah 0008 uses the signable FCMP++ hash; pilot waits for the id |
| 9 | Test lost its connection to restarted alice | test client's gRPC subchannel pool | per-node pool, readiness checked from a new process |
| 16 | Seller never saw the payout after restart | "multisig import still needed" blocked polling after an FCMP++ payout | Haveno 0041 (+0043 L-4): a spent escrow no longer blocks payout detection |
| 26 | Buyer's "payment sent" refused | sent before the seller's payment details arrived (test timing) | pilot waits for the details |
| 38 | Seller's confirm refused | test node B dropped node A for a few minutes ("wrong miner tx in block"), Haveno treats a peerless node as offline | pilot retries; test-network issue, recorded |
| 48 | **Refund after a one-sided deposit could not be signed** | an FCMP++ (FROST) wallet needs every signer's share announcement; the absent trader never sent one | **Haveno 0042 + 0043**: shares sent with DepositRequest/DepositResponse, persisted, retried |

Trade 48 is the one protocol-level finding: without 0042 a one-sided trade on FCMP++ leaves the honest trader's
deposit locked until both other parties act outside Haveno. The first attempt (trade JuZv5F) stays in dispute on
the testnet as evidence.

## Extra cases (after the pilot, on the final build 0043)

| Case | Result |
| --- | --- |
| e1 offer post reserves funds, cancel releases them, a cancelled offer cannot be taken | PASS |
| e2 delayed confirmations: 4 min without blocks, deposits stay locked, buyer cannot mark payment sent early, trade completes | PASS (first try at 1.937 VEY was refused by the 2% deposit-fee cap before any deposit: expected refusal) |
| e3 restarts: seller after deposits published, buyer after payment sent, seller right after confirming receipt | PASS (payout completed; the seller made a new proposal after its restart) |
| regression: one-sided buyer-only refund and a clean trade on 0043 | PASS |

## Independent reviews

Reviews 3, 4 and 5 (`/mnt/project-files/phase5/reviews/`). Review 5 (0041, 0042, recovery tool): no High findings;
M-1, M-2, L-1 to L-4, L-6, L-7 fixed (Haveno 0043, recovery tool). Open: review 5 L-5 (the spent-escrow waiver also
covers a later TRAPPED deposit; its recovery goes through the operator tool), review 3 M-1 (2-output provable
self-payment change visible to the arbitrator), review 4 L-6 (unbounded idling rule). BP+ and membership proofs
are left to the daemon (documented in veylorah 0009).

## Runbook drill: TRAPPED deposit recovery on FCMP++

See `docs/TRAPPED-RECOVERY.md` ("After the FCMP++ fork") and `tests/phase5/drill_trapped.py`.

Claude-run drill on a fresh FCMP++ 2-of-3 escrow holding a 3 VEY late deposit: PASS on the third run.

- Message 1 (trader `create`) produced an FCMP++ set and kept waiting; message 2 (arbitrator `cosign`) checked it
  and signed without submitting; message 3 (the same trader process) completed and submitted. The recovery
  transaction is FCMP++ and the trader received 3 VEY minus a 0.035955 VEY fee.
- Refusals checked: the older one-step `sign-submit` refuses an FCMP++ set; `cosign` refuses a set paying another
  address and a fee above `--max-fee`.
- Run 1 stopped at "share keys missing from 1 signer": a fresh escrow whose third signer never exported. A Haveno
  escrow always has every share (0042); the tool now takes several `--import` files for other cases.
- Run 2: the fee-refusal case was set up wrong (refused by the `--min-amount` rule instead); FAIL row kept, test fixed.

Operator drill (case `drill-trapped-fcmp-human`): Dave, playing the arbitrator's operator, decided from the
description alone to co-sign (7 Dec 2026 14:37 UTC). The trader's first waiting `create` had been lost in a container
restart, so the trader ran `create` again; the new set paid the same address, amount and fee, the arbitrator's
`cosign` checks passed, and the trader's process submitted refund 80e26cb3… (FCMP++, rct type 7). The trader received
2.964045 VEY, the whole 3 VEY late deposit minus the 0.035955 VEY fee. PASS.

## Reproduce

    tests/phase5/stack.sh all                       # witness, seed, arbitrator, alice, bob on loopback
    python3 tests/phase5/setup5.py                  # accounts, funding, arbitrator registration
    python3 tests/phase5/trade1.py                  # compatibility gate
    python3 tests/phase5/pilot.py 2 50              # the pilot (stops on the first error for inspection)
    python3 tests/phase5/extras.py e1 e2 e3
    python3 tests/phase5/drill_trapped.py
    python3 tests/phase5/pilot_table.py             # the table above

Node start: `/home/claude/p5/t1/start-node-a.sh` style flags (see TESTNET.md); node A needs
`--rpc-max-connections-per-private-ip 400` because every process shares 127.0.0.1.

## Not covered here

Payment-method behaviour with real fiat (simulated only), mainnet builds, the public FCMP++ testnet (blocked from
this environment; Dave's own check passed), Haveno desktop UI (Phase 6), and further operator drills with other people
(Dave's drill passed).
