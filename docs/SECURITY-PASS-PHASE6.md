# Cairnport security pass, Phase 6 (2026-12-07)

Dave asked on 2026-12-07 at 16:49 UTC: "Do all security test first and all bug fixing". This pass covers all the
merged code (Phases 1 to 5) and PR 5 (Phase 6 desktop and brand). The test network is the isolated loopback VEY
FCMP++ QA chain only. No live server, real wallet or outside host was touched.

## What was done

1. **Automated scans.**
   - Code: bandit and semgrep on the Python tools and tests.
   - Secrets: detect-secrets over the whole repository and the Haveno fork.
   - Dependency advisories: OSV data for every Maven artefact.
2. **Four independent security reviews**, each by a separate reviewer:
   - SEC-A1: escrow safety and recovery.
   - SEC-A2: FCMP++ multisig.
   - SEC-A3: witness, tools and secrets.
   - SEC-A4: configuration, fees, API and UI.
3. **Fixes for every high and medium finding**, plus most of the low ones.
4. **An independent re-review of the fixes** (review 9). Its two new medium findings were then fixed too.
5. **Tests on the rebuilt software**: unit tests, guard and test-hook checks, tool tests, and real FCMP++ trades on the
   test network.

All reports are in `/mnt/project-files/phase6/security/`:
- `SEC-A1-escrow.md`
- `SEC-A2-fcmp.md`
- `SEC-A3-witness-tools-secrets.md`
- `SEC-A4-config-fees-api-ui.md`
- `REVIEW-9-SECURITY-FIXES.md`

## Main findings and fixes

| # | Severity | Problem in plain words | Fix |
|---|---|---|---|
| A2 H-1 | High | One trader could send fake "share keys" that make the escrow impossible to sign for everyone. That holds the other trader's money hostage. | The wallet now checks every peer's share keys against its own. It refuses a set that does not work before any deposit is sent, and locks the keys once they work. Wallet patch `veylorah-fcmp/0010`. |
| A1 1 | High | A miner could make a big trade need far fewer confirmations, by paying itself a large fee in one block. | The requirement now uses the median block reward of the last 720 blocks (one day). It no longer uses the reward of the latest block. Re-review N1 showed that a minimum could be pulled down the other way. |
| A1 2 | Medium | After a chain reorganisation, an out-of-date trade wallet could unblock settlement too early. | Deposit heights now come from the node, not the trade wallet. |
| A1 3 | Medium | A trade id chosen by the other side became a file name ("../../x" path trick). | Ids are limited to letters, digits and hyphens. This is checked everywhere an id enters. |
| A1 4 | Medium | Closing a trade released the deposit inputs while a refund recovery was still running. | A trade with unfinished recovery stays active and keeps its inputs reserved. |
| A2 M-1 | Medium | In a dispute, the losing side could keep spoiling the arbitrator's payout. After 5 tries the arbitrator gave up. | A co-signer that sends a bad or incomplete signature is ignored from then on. Its spoiled tries are not counted. |
| A3 1 | Medium | Anyone who could reach the rollback witness could take it down. That stops trading. | The witness now enforces body size limits and checks authentication before reading the body. It caps connections in total and per address, and cuts every connection after 15 seconds. |
| A3 2 | Medium | The recovery tool ran a program the Haveno user could swap. | The tool runs only a wallet program whose fingerprint matches a pinned one, copied into its private folder. |
| A4 1 | Medium | The test network trusted Haveno's developer key, whose secret half is public. Anyone could register an arbitrator or push alerts. | The test network now trusts only Cairnport's own key. Its secret half is kept outside the repository. See `docs/PRIVILEGE-KEYS.md`. |
| A4 2 | Medium | The "too big for the confirmation cap" check ran only through the API. The desktop app skipped it. | It is now checked for every offer and take, by the maker and by the arbitrator. |
| Deps | Medium | Known advisories in Bouncy Castle and Guava. | Bouncy Castle is upgraded to 1.85 and Guava to 33.7.2. |
| A4 Q1 | Bug | The desktop app never approved the deposit fee, so every desktop trade would have been refused. | Confirming an offer or take in the desktop app now approves the fee, up to the configured limit. |

The low findings fixed are listed below.

From SEC-A1:
- A payout refusal now marks only that payout.
- Settling is blocked when the node cannot be checked.
- Reserved coins are frozen again after an automatic rescan.
- Recovery waits for a synced node.
- An input spent by an unknown transaction stops recovery for operator review.

From SEC-A2:
- The payout fee is also bounded at 4x the estimate.

From SEC-A3:
- The witness refuses replays after a restart.
- Its files are written owner-only, and a witness on another host must use https.
- The recovery doc was corrected, and the tool checks for symlinks.
- The image checks its jar checksums.
- The witness container runs with minimal privileges.

From SEC-A4:
- Test-only setting changes need an explicit test-harness switch, and out-of-range values are refused.
- The API password is no longer on the command line.
- The dependency build script stops if it cannot get the pinned commit.
- A node that is not a testnet node is refused.

## Test results on the fixed build

| Check | Result |
|---|---|
| Wallet unit tests, false share keys (new) | 5/5 pass |
| Haveno unit tests, core, desktop and daemon | All pass except 7 that also fail without these changes. They need Tor binaries or a UTF-8 locale this machine lacks, or are older mock tests. No new failures. |
| Security-pass unit tests (new) | 6/6 pass |
| Brand tests | 11/11 pass |
| Escrow guard checks (crash, restore, witness, reorg) | 137/137 pass |
| Test-hook and settings checks | 25/25 pass. The check was updated for the new harness switch. |
| Recovery tool tests | 35/35 pass |
| Witness tests: replay, limits, slow sender, flood, restart | 15/15 pass |
| FCMP++ trades on Haveno 0048 | Trades 2, 3 and 4 (normal), 5 (dispute, buyer wins), 9 (arbitrator co-signs) and 12 (dispute, seller wins) all pass. All deposits and payouts are FCMP++. |
| FCMP++ trades on Haveno 0049 (final) | Trade 48 (one-sided escrow refunded to the seller, deposit dropped) and trades 6 and 7 (normal) pass. Trade 48's first try on 0048 was refused because an older trade still held the same amount; it passed when rerun with another amount. |

## What is left, and why

- **Payout fee limit (re-review N9): done, Dave chose 15%.** The old fixed 0.05 VEY cap sat just above honest
  FCMP++ payout fees (0.036 to 0.044 VEY), so a fee rise of about 15% would have blocked honest payouts. The rule now
  is: a payout fee may be at most **15% above the expected fee** for that payout. The expected fee is the network's
  current fee rate times the payout's size, which is fixed by the transaction's number of inputs and outputs. A fixed
  **backstop of 0.2 VEY** still applies on top, so no payout can ever pay more than 0.2 VEY in fees. If network fees
  rise, honest payouts follow them up to that backstop. See "Payout fee rule" below.
- **Re-review N3, low.** If a fake share announcement arrives before the honest one, the honest trader's deposit
  request is the one that fails. The trade still stops before any deposit is sent, so no funds are at risk.
- **Re-review N4, low.** In a rare case, an honest co-signer could be wrongly ignored if the proposer's own wallet
  state changed. Restarting the node clears it.
- **Error-text payout classification (A1 5).** This is narrowed, not removed. Replacing it needs the wallet to report
  machine-readable error codes.
- **Witness clock (re-review N8).** A node whose clock runs behind is refused just after a witness restart. Nodes need
  correct time (NTP).
- **Settings injection (A4 3).** Someone who can add Java options to a node can also add the test-harness switch.
  On the real network the build should drop the switch entirely. This is listed for the release build.
- **jsonrpc4j** is still fetched by a tag. The bitcoinj checksum was re-pinned to a local rebuild of the same commit,
  which is not byte-identical to the earlier build.
- **Not run.** The docker variants (witness container limits, image checksum check) were not run here: this machine
  has no docker.

## Payout fee rule (Haveno 0050)

| Item | Value |
|---|---|
| Limit | fee at most 15% above the expected fee (`-Dcairnport.maxPayoutFeeOverPct`, can only be lowered) |
| Expected fee | daemon fee per weight unit x consensus weight of the payout's shape (inputs, outputs) |
| Backstop | 0.2 VEY absolute cap for FCMP++ payouts (`-Dcairnport.maxFcmpPayoutFee`, can only be lowered); older (CLSAG) escrows keep 0.05 VEY |
| Fee tier | every payout is built at the lowest fee tier, and co-signers check against that same tier |
| Input count | taken from the proposal itself, so coins sent to the escrow by others cannot raise the limit |
| Lower bound | at least half the smallest payout's expected fee (otherwise the network would not relay it) |
| Honest payouts on the test network | 1 input/2 outputs: 0.035955 VEY; 2 inputs/3 outputs: 0.0437805 VEY; both exactly 1.00x the expected fee |

Independent review 10 (`/mnt/project-files/phase6/security/REVIEW-10-PAYOUT-FEE.md`) confirmed the weight formula
matches the consensus code for every shape (1-16 inputs, 2-16 outputs). It found:
- **High, fixed:** each wallet picked its own fee tier (they can differ by 4x when the network is busy), so honest
  payouts could be refused. Payouts now use one fixed tier on both sides. Trade-off: in a long backlog, payouts at the
  lowest tier may wait longer to confirm.
- **Medium, fixed:** the limit counted coins in the escrow, so dust sent to the escrow could raise it about 3.5x
  (still under 0.2 VEY). It now uses the proposal's own input count.
- **Low, fixed:** the 0.2 VEY backstop no longer applies to older CLSAG escrows (they keep 0.05 VEY), and the fee
  estimate is read once per check.
- **Low, open:** the daemon's estimate ignores the wallet's 1000-block grace window. No effect on the test network
  today; on a busy mainnet it would use up part of the 15% margin.

Tests on the final 0050 build: security-pass unit tests 8/8 (new: weight matches real payouts, 15% limit, backstop,
CLSAG cap, fee rounding). FCMP++ trades 8 (normal), 5 (dispute, buyer wins), 9 (arbitrator co-signs) and 48
(one-sided refund) all pass. Every co-signer logged the proposal's fee at exactly 1.000x the expected fee, with the
input count read from the proposal (2 inputs for normal payouts, 1 for the refund).

## One fee rule everywhere (Haveno 0051 and 0052)

Dave (2026-12-07 20:25 UTC): "one rule everything simpler". Every network fee the software pays or signs now follows
the same rule:

| Fee | At most 15% over the expected fee | 0.2 VEY backstop | Also at most 2% of the amount |
|---|---|---|---|
| Payout (normal and dispute) | yes | yes | no (the fee comes out of the escrow) |
| Trade deposit | yes (rate of the chosen fee tier x the deposit's weight) | yes | yes (2% of the trade amount) |
| Recovery spend of a dropped deposit | yes | yes | yes (2% of the input; the trader can approve more, but never past 0.2 VEY or 15%) |
| Operator recovery tool (`tools/recover_trapped.py`) | yes, on both signing paths | yes (`--max-fee` is capped at 0.2 VEY) | operator's `--max-fee` |

Tests: Haveno security-pass unit tests 9/9, recovery tool tests 40/40. FCMP++ trades 10 (normal), 12 (dispute, seller
wins) and 48 (one-sided refund) passed on 0051, and trades 14 and 48 passed on the final 0052 build. Every deposit and
payout logged a fee of exactly 1.000x the expected fee. On 0052, a dropped deposit's recovery spend was sent automatically
within the limits and reached FINAL.

VEY transfers can never be fee-free: the chain requires a minimum network fee on every transaction, and removing it
would be a consensus change.

Independent review 11 (`/mnt/project-files/phase6/security/REVIEW-11-ONE-FEE-RULE.md`) found no way past the limits.
It found 3 medium issues and 7 low ones:
- **M-1, fixed:** recovery spends had been moved to the lowest fee tier. When the network is busy, that slows the race
  against the dropped deposit. They now use the wallet's load-adjusted tier explicitly, and the check uses that
  tier's rate.
- **M-2, fixed:** a trader's recovery fee approval had no upper bound. It can now lift only the 2% part; it is refused
  above 0.2 VEY.
- **M-3, fixed:** the tool's FCMP++ submit path now runs the 15% check too.
- **Low, fixed:** the deposit fee tier is now explicit (L-1), a missing deposit weight is refused without freezing
  coins (L-3), the tool sends the wallet's 1000-block grace window (L-4, tool only), the new tool tests run as a
  script (L-6), and an old comment was corrected (L-7).
- **Low, open:**
  - L-2, a product consequence: when the network is busy, the deposit code picks a faster fee tier. At test network
    rates the next tier costs about 0.18 VEY. The 2% rule allows that only for trades of about 9 VEY or more, so
    smaller trades are refused and can be retried later. No funds are at risk.
  - L-4 in Haveno: the Java library sends no grace window.
  - L-5: the fee rate is read after the transaction is built, so a large rate drop in between refuses an honest spend.
    The spend is retried.

## Builds

| Component | Version |
|---|---|
| Haveno fork | patches `0048` (security fixes), `0049` (re-review fixes), `0050` (payout fee rule), `0051` (one fee rule) and `0052` (review 11 fixes) on top of 0047 |
| Wallet | `patches/veylorah-fcmp/0010` (veylorah 29ed003) |
| Wallet binaries archive | sha256 `abacab42…` (wallet-rpc `88701f68…`; monerod `e4c65279…`, unchanged) |
