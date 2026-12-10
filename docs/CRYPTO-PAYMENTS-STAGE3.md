# Crypto payments, stage 3: automatic Monero payments at both ends

Isolated test network only (Monero v0.18.5.5 regtest with two nodes, VEY FCMP++ testnet). No mainnet.

Inside Cairnport, Monero as a payment coin has the internal code `XMRM` and is shown as XMR. VEY keeps the
internal code `XMR`.

## What happens now

1. **Seller setup (once):**
   - The seller makes a view-only copy of their Monero wallet. A view-only wallet can see payments but cannot spend.
   - They run it under Monero's own `monero-wallet-rpc`, twice: one copy on each of two Monero nodes they run
     themselves. Use Monero's binary, not VEY's binary of the same name.
   - Both wallets need an RPC login.
   - The payment account's entry in `<data dir>/cairnport-payment-watch.json` is
     `"xmr-view:<primary address>"`, or `"xmr-view:<primary address>#N"` to pick wallet account N (1 to 49,
     default 21).
   - Account 0, the wallet's everyday account, is never used.
   - Saving the watch address in the app (Account, crypto accounts) needs three things (second sweep P-5, gap
     G-P5XMR): the wallet's spend-key signature of the message the app shows; this node's own view wallet must belong
     to the address; and either this node's Monero buyer wallet (`cairnport.xmrBuyerWalletRpc`) is that same wallet
     and can spend, or the seller types the last 8 characters of the address of wallet account N as their own wallet
     shows it under its accounts. The app never shows that address, so someone who sends the seller an address and a
     signature (a "support" scam) cannot also send what the seller must read from their own wallet.
2. **Fresh subaddress per trade:** when a trade starts, the seller's node checks four things:
   - both wallets belong to that address;
   - both wallets really are view-only, checked by asking for a spend signature that must not verify;
   - each wallet runs on its own synced Monero node;
   - the new subaddress has no payments yet.

   It then puts a new subaddress of the Cairnport account into the contract and records the chain height. Payments
   mined before that height never count.
3. **Buyer:**
   - The buyer pays from their own Monero wallet.
   - If the buyer's node is connected to that wallet (`-Dcairnport.xmrBuyerWalletRpc`), it marks the payment sent by
     itself once the payment has 1 confirmation.
   - It sends the txid and a signed payment proof (`get_tx_proof`, bound to the seller's subaddress and the trade id).
   - Only payments sent from the buyer's own wallet count.
   - A time-locked payment is never used.
4. **Seller release:** once the buyer's "payment sent" message has arrived and both view wallets show the full
   amount with 10 confirmations, the seller's node runs a strict check right before release:
   - both wallets are bound to their own node again;
   - both wallets are still view-only;
   - only the wallet's own received outputs count, each output key once;
   - every counted transaction must be in the same block on every node, with 10+ confirmations by that node's own
     height, no time lock, and no duplicate output keys;
   - answers that a node forwards from a "bootstrap" node elsewhere are refused.

   Only then does it confirm receipt, which releases the VEY. Less than the full amount releases nothing. A node
   that is down or behind also releases nothing.
5. **Dispute:** the arbitrator's node checks the buyer's signed proof with `check_tx_proof`, then reads the
   transaction from its own Monero node and checks:
   - the time lock;
   - the output keys;
   - that it was mined after the trade started.

   The verdict is PASS or FAIL. It is UNVERIFIED if the arbitrator has no synced node set.

## Settings (JVM system properties)

| Setting | Default | Meaning |
| --- | --- | --- |
| `cairnport.xmrWatchRpc` | none | Seller: the view-only wallets, comma-separated, 127.0.0.1 only. Two or more required. |
| `cairnport.xmrWatchDaemon` | none | Seller: one Monero node per view wallet, same order, 127.0.0.1 only, all different. Cairnport binds each wallet to its node (`set_daemon`, untrusted). |
| `cairnport.xmrAllowSingleWatch` | false | Test only: allow one view wallet. |
| `cairnport.xmrRpcUser`, `cairnport.xmrRpcPasswordFile` | `cairnport`, none | Wallet RPC login (HTTP digest). A wallet that answers without asking for a login is refused. |
| `cairnport.xmrBuyerWalletRpc` | none | Buyer: their own wallet, 127.0.0.1 only. |
| `cairnport.xmrBuyerRpcUser`, `cairnport.xmrBuyerRpcPasswordFile` | as above | A separate login for the buyer's spending wallet. |
| `cairnport.xmrCheckRpc`, `cairnport.xmrCheckDaemon` | none | Arbitrator: a wallet for `check_tx_proof` and the arbitrator's own Monero node. |
| `cairnport.xmrDaemonUser`, `cairnport.xmrDaemonPasswordFile` | none | Optional Monero node RPC login. |
| `cairnport.xmrPaidConfirmations` | 1 | Buyer side. |
| `cairnport.xmrReleaseConfirmations` | 10 (minimum 10) | Seller side. |

A broken Monero setting turns off Monero watching only. Bitcoin watching keeps working, and the other way round.

Rules for the operator and seller:
- Each view wallet must run against its own fully synced local `monerod`.
- Do not run that `monerod` with `--bootstrap-daemon-address`; Cairnport refuses its answers.
- Do not use `--trusted-daemon` against a public node.
- Do not run a wallet with `--disable-rpc-login`.

## Code (Haveno patches, branch cairnport-crypto)

- `CairnportXmrRpc` (new): a minimal client for Monero's `monero-wallet-rpc` and `monerod`. It does the digest
  login (plain MD5 challenge) and serialises calls per wallet. It refuses URLs with a path or a user name in them,
  and refuses wallets without a login. It also does the view-only check.
- `CairnportPaymentWatcher`: Monero part added. Fresh subaddresses, buyer and seller automation, node binding and
  sync checks, the strict release check and the arbitrator's check.
- `ProcessPaymentSentMessage`: for Monero trades it accepts a payment proof of up to 2300 characters in the
  `OutProofV2` format. Anything else is dropped and logged.
- `DisputeManager`: runs the arbitrator's Monero check after the buyer's message signature is verified.
- Unit tests in `CairnportSecurityPassTest`:
  - wallet without a login is refused;
  - MD5 challenge picked;
  - bad URLs refused;
  - time lock and duplicate output keys read from a node transaction;
  - bootstrap node answers refused.

## Reviews

| Review | Verdict | Outcome |
| --- | --- | --- |
| 5 (`/mnt/project-files/crypto1/reviews/REVIEW-5-STAGE3-XMR.md`) | not ready | H-1 wallet RPC without login; H-2 subaddress from the everyday account (older payments could count). M-1 to M-4. All addressed. |
| 6 (`REVIEW-6-STAGE3-FIXES.md`) | much better, not ready for mainnet | No remaining way to release VEY without payment in the intended setup. N-1 to N-12 fixed (wallet without login, arbitrator PASS ignoring time locks, one node behind two wallets, sync, digest, locks, per-coin errors, account bound, proof limit, old entries, tests). |
| 7 (`REVIEW-7-STAGE3-REVIEW6-FIXES.md`) | nearly ready | No path to release without full, final, unlocked payment. Medium R7-1 (a node forwarding to a bootstrap node) fixed. R7-4 fixed. Lows R7-2, R7-3, R7-5, R7-6 below. |

## Results

Evidence: `evidence/crypto1/results.jsonl` (cases `c3-*`). Final build = Haveno 0093 (jar sha256 6473f395…), run
08 Dec 02:05-02:48 UTC: 56 checks pass. One check failed because the test expected the wrong thing (see c3-prepaid);
the test was corrected and the case passed on re-run. `c3-short` last ran on the 0092 build.

| Case | What it shows | Result |
| --- | --- | --- |
| c3-xmr-* | VEY/XMR trades with nobody pressing "paid" or "received". The buyer's signed proof verifies for this trade id and fails for any other. | 2 of 2 on the final build (plus one finished open trade); 5 of 5 on earlier builds |
| c3-short | 0.0001 XMR short: nothing happens until the rest is paid, then it completes | pass (0092 build) |
| c3-nodedown | second Monero node stopped: no release on one node's word; release once it is back | pass |
| c3-thirdparty | someone else pays the trade subaddress: the buyer's node does not claim it | pass |
| c3-timelock | Monero's own wallet (v0.18.5.5) refuses to make a time-locked payment, and nothing is marked paid. A hand-built time-locked payment is caught by the node check (unit test). | pass |
| c3-prepaid | a subaddress paid before the trade is never given to a trade. Monero's wallet adds a paid subaddress to the account by itself, so the trade gets the next clean one; the earlier payment is never counted. | pass (the first run expected a refusal instead) |
| c3-distinct | every Monero trade got its own subaddress | 22 of 22 |
| unit | `CairnportSecurityPassTest` (wallet login, MD5 challenge, URLs, time lock, duplicate keys, bootstrap node) | 15 of 15 |

Problems the test runs found and fixed:
- **Wallet start script:** it dropped an empty password argument.
- **Seller out of test VEY:** the seller had too little VEY to fund new offers, so it was topped up.
- **Monero chain lost:** the cloud machine restarted and the Monero regtest chain was gone. The wallets were rescanned
  and refunded.
- **Two trades left stuck on the testnet:**
  - HIC1Y is an older-version trade that now needs a manual release.
  - 84983's payment was on the lost Monero chain.

  Haveno's own ambiguous-payment guard refused new trades of the same amounts while these two were open. That guard
  worked as intended.

Nothing released VEY early in any run.

## Known limits

- **Arbitrator proof covers one transaction.** The buyer's node proves only its largest transaction. A payment split
  over several transactions still releases automatically on the seller's side. In a dispute, though, the arbitrator
  sees FAIL for the proven part and needs the seller's view.
- **Burned outputs in the arbitrator's check.** The arbitrator's node check finds duplicate output keys inside the
  proven transaction, but not a key reused from an earlier transaction. With a fresh subaddress per trade, such a
  reuse can only copy an earlier payment for the same trade, so it gains the buyer nothing. The seller side counts
  each output key once.
- **Two nodes are compared by host and port text only (R7-2).** Two different ports on one machine pointing at the
  same chain data would pass. This is for the operator to set up correctly.
- **Node login is not passed to the wallets (R7-3).** If the seller's `monerod` needs an RPC login, start each view
  wallet with `--daemon-login` as well.
- **Slow wallets can hold up polling (R7-5, R7-6).** The watcher refreshes each wallet once per open trade per
  poll. A slow wallet can delay polling of other trades, but nothing is released early.
- **The view-only check is not perfect.** A hardware or multisig wallet file also gives a spend signature that does
  not verify, so it passes the view-only check. Such wallets cannot spend without the device or co-signers, so the
  risk is low.
- **No UI or gRPC yet.** There is no screen or gRPC call for the watch key and payment status; that is planned for
  stage 5. The proof and txid are not in the gRPC trade info either.
