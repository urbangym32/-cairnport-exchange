# SEC-A1: escrow safety, reorgs, one-sided escrow and deposit recovery

Scope: Cairnport commits 1-13, 16, 18-21, 27, 29-33 and 36 of `/home/claude/up/haveno` (base `6af6f0b`, HEAD `acfd36f`). I read the diffs and the upstream code they touch. The review was read-only: no repository file was changed, no outside host was contacted and the testnet processes were not touched. Line numbers are at HEAD. Earlier findings listed as fixed in `docs/SECURITY-REVIEW.md` and `docs/REVIEW-FIXES.md` are not repeated.

**Summary: 0 critical, 1 high, 3 medium, 6 low, plus 3 open questions.**

---

## Findings

### 1. HIGH: the required confirmations use the tip block's coinbase, which includes fees, so a miner can lower the R9 requirement

- `core/src/main/java/haveno/core/trade/Trade.java:4865` (`getOrSetRequiredConfirmations(escrow, getLastBlockHeader().getReward())`)
- `core/src/main/java/haveno/core/trade/cairnport/CairnportTradeSafety.java:1068-1073`, `:1090`
- Daemon side: `vendor/veylorah-core/src/rpc/core_rpc_server.cpp:2344-2352`. `get_block_reward` sums every miner-tx output, so the value is the base reward plus that block's fees.

**Scenario**
1. Rule 3 (R9) sets `required = max(10, ceil(2 × escrow / reward))`. `reward` is read once from the current tip, at the moment the node first sees both deposits. It is then stored for the life of the trade.
2. The attacker is a trader who plans to reverse their own deposit with a reorg. That is the attacker R9 is meant to stop, so they already have hash power.
3. The attacker mines a block, without relaying it, that contains their own transaction with a fee of about escrow/5. The fee goes back to them in that block's coinbase.
4. They release the block just before the arbitrator relays the deposits. They control this timing, because they send their own DepositRequest.
5. Each counterparty node computes `required = max(10, 2·escrow/(base+escrow/5)) ≈ 10` and stores it. For example, a trade that needed 200 confirmations now needs 10.
6. The attacker reorgs out their deposit after 10 confirmations. The buyer has already seen "unlocked" and sent fiat.

**Cost to the attacker:** only the time value of the fee capital. It is locked for the coinbase maturity period (60 blocks) and then returned.

**Why the existing guards don't stop it:** nothing checks the reward's source or its stability. `checkOfferWithinCap` has the same problem: an inflated reward lets an oversized offer pass the cap. The cap is not a safety boundary by itself.

**Fix**
- Use the base (emission) reward, not the coinbase total. Either compute it from the emission formula, or use `reward − Σ fees of the block's txs`.
- Take a conservative statistic over many blocks, such as the minimum base reward of the last 720 blocks.
- Better still, derive the requirement from a node setting: a hash-rate or price model, with the reward used only as an upper bound.
- Fix the requirement from the agreed trade terms (amount plus security deposits from the contract), not from wallet-observed amounts.

### 2. MEDIUM: the wallet-based deposit watch mixes the stale wallet's height with the daemon's block hash, and clears a reorg suspension it should keep

- `Trade.java:4871-4878` (`updateCairnportWatch`)
- `Trade.java:4741-4744` (daemon check trusts the recorded pair)
- `CairnportTradeSafety.java:1118-1139`, `:1152-1160`

**Background:** trade wallets do not auto-refresh: `stopSyncing` is called at `XmrWalletService.java:2251/2287` and `XmrWalletBase.java:541`. A trade wallet is synced only when `walletHeight < targetHeight − 1` (`Trade.java:4680-4682`).

**Scenario** (the attacker releases a competing chain exactly one block longer, or of equal length and more work, after the deposits reached the requirement but before the 30-block "finalized" state):
1. Next poll, `checkCairnportDepositsOnDaemon` runs first. It sees the recorded block hash at height h changed, reads the deposit from the daemon (now unconfirmed or removed) and calls `watchDeposit(null)`. Settlement is suspended and the recorded hash is cleared. So far this is correct.
2. `doPollWallet` → `updateWalletAux`. The wallet is not "behind", so it is not synced. `getTxs(false)` returns the cached deposit, still "confirmed at h" with the old confirmation count.
3. `updateCairnportWatch` calls `watchDeposit(hash, h, daemonHashAt(h), conf)`. The recorded hash is null, so this is not counted as a reorg. The pair `(h, <new chain's block at h>)` is recorded, even though the deposit is not in that block.
4. In the same call, `maybeResume(min conf)` runs with the stale wallet's confirmation count (≥ required), so settlement resumes.
5. Every later daemon check (`Trade.java:4741`) finds the main-chain hash at h equal to the recorded one. It treats the deposit as still in that block, counts `chainHeight − h` confirmations, and never calls `getTx`.
6. `isCairnportBlockingSettlement()` therefore returns false. The buyer's "payment sent" and the seller's signing are allowed while a deposit is not in the chain (double-spent).
7. The state self-corrects only after the next block, when the wallet finally syncs.

The same mix-up after a move (deposit re-mined at h2) resumes settlement before the deposit has `required` confirmations in the new chain.

**Why the existing guards don't stop it:** the daemon check trusts whatever pair is recorded, and the wallet path can record a pair that the daemon never confirmed for this transaction. The `confirmations` argument of `watchDeposit` is ignored.

**Fix**
- In `updateCairnportWatch`, take the deposit's height and confirmations from the daemon (`monerod.getTx(hash)`), never from the trade wallet. Alternatively, record a wallet-supplied height only when the daemon's tx reports the same height.
- In the daemon check, verify with `getTx` that the transaction's height equals the recorded height, not only that the block hash at that height is unchanged.
- Never call `maybeResume` with wallet-derived confirmation counts.

### 3. MEDIUM: a peer-chosen trade id is used unsanitised as a file name for the guard's anchor and mirror (path traversal, overwrites any `*.json` file)

- `CairnportTradeSafety.java:243-244` (`new File(mirrorDir, tradeId + ".json")`, same for the anchor), `:653-674` (`writeAtomic`: `mkdirs` the parent, then an atomic move over the target)
- `CairnportTradeSafety.java:798`
- `Trade.java:1003` (`CairnportTradeSafety.get(getId(), false)` when the trade wallet is created)
- `Trade.getId()` is the offer id (`Trade.java:3815`)

**Scenario**
1. A malicious maker publishes an offer whose id is `../../../<path>/<name>` or `x/../<otherTradeId>`.
2. Neither the arbitrator's offer signing (`OpenOfferManager.java` ~1880-2060) nor `OfferBookService.validateOfferPayload` (`:476`) checks the id's format. I found no check anywhere.
3. When a taker takes the offer, both the taker's node and the arbitrator's node create the trade wallet. They load and save a guard for that id. `writeAtomic` creates the directories and atomically replaces `<anchorDir>/<id>.json` and `<appDataDir>/cairnport/trade-safety/<id>.json`.
4. Result: any file the Haveno user can write, whose name ends in `.json`, is clobbered on the taker's and the arbitrator's hosts with guard JSON.
5. Pointed at another trade's id (one the attacker is also a party to, so they know it), it replaces that trade's anchor and mirror with a consistent fresh state. At the victim's next restart that trade is stuck in recovery, because the witness holds payout records the files no longer have. That is a denial of service on a live escrow. Without a witness (testnet hook), it would be a silent wipe of the R5b history.

**Why the existing guards don't stop it:** upstream only ever uses `getShortId()` in wallet names. The Cairnport guard is the first component to use the full peer-supplied id in a path.

**Fix**
- Validate trade and offer ids everywhere they enter the node: maker-side, when the arbitrator signs, in `validateOfferPayload`, and when an InitTradeRequest arrives. Use a strict pattern such as `^[A-Za-z0-9-]{1,64}$`.
- In `CairnportTradeSafety`, and anywhere a trade id builds a path, also resolve the canonical path and require it to stay inside its directory.

### 4. MEDIUM: recovery reservations and the recovery loop depend on the trade staying "open"; closing the trade releases the deposit inputs early

- `XmrWalletService.java:984-990` (only `getOpenTrades()` contributes reserved key images)
- `TradeManager.java:1253-1263` (`onTradeCompleted` removes the trade from the open list)
- `CoreTradesService.java:198-206` (API `CloseTrade`), `desktop/.../BuyerStep4View.java:123`
- `Trade.java:976-980` and `:808` (`setCompleted` / payout finalized → `clearAndShutDown`, after which no more `step()` calls happen)
- `CairnportDepositRecovery.java:298-311`

**Scenario**
1. The trader whose deposit never reached escrow sees the dispute closed and the payout confirmed. They press "complete" / "move to history" (or call `CloseTrade`). Nothing checks the recovery state.
2. The trade leaves `getOpenTrades()`. The next `fixReservedOutputs()` runs (a step's `walletUpdate`, a trade or offer event, startup). It now thaws every deposit input, whether recovery is PENDING, FEE_APPROVAL_NEEDED, UNECONOMIC, SWEEP_SENT or OPERATOR_REVIEW.
3. The wallet shows these funds as spendable before the recovery spend is buried, which is exactly what commits 29 and 32 forbid.
4. Once the payout reaches finalization (720 blocks), `clearAndShutDown` stops `step()` for good. Any record not yet FINAL stays unfinished. A late deposit mined after that is never reported as TRAPPED. The deposit's funds then sit in a 2-of-3 escrow that the other trader and the arbitrator can sign out together.

**Why the existing guards don't stop it:** `excludesReservation` only ever removes reservations. Nothing adds the inputs of a trade under recovery when that trade is no longer open. The recovery loop is driven only by the trade's pollers.

**Fix**
- In `getReservedKeyImages`, add the deposit inputs of every trade (open or closed) whose recovery record exists and is not RELEASED, FINAL or TRAPPED.
- Refuse to complete a trade while its recovery is unfinished, or keep stepping recovery records from a service that does not depend on the trade being initialized.

### 5. LOW: submit-failure classification frees allocations based on error text, which contradicts rule 2; the dispute path marks every live record

- `CairnportTradeSafety.java:1008-1011`, `:1022-1029`
- `Trade.java:2379` (`onSubmitFailure(e, chain, null)`)
- `Trade.java:1820-1823`

**Problem:** the class comment (lines 64-67) and SPEC R8 say only an escrow spent on-chain by another transaction is a permanent rejection. The code also classifies as permanent any message containing "invalid input", "signature", "sanity check", "failed to parse", "overspend", "not enough signers" or "stale data".

**Scenario**
1. Right after a reorg, the daemon rejects a valid payout whose ring now references missing outputs ("invalid input").
2. The record becomes REJECTED_PERMANENTLY. The seller drops its signed hex (`setPayoutTxHex(null)`, line 1822).
3. For DISPUTE kinds, `resolvedWithEvidence` now lets a different (even older) ruling be signed, even though the first signed payout can become valid again when the chain switches back.
4. In the dispute path, `payoutTxHash` is null, so every LIVE record is marked, including records unrelated to the failed transaction.

**Impact:** limited, because a newer ruling supersedes earlier ones anyway and the arbitrator holds one key. Still, it is a fail-open move from "live" to "resolved" based on attacker-influencable text.

**Fix**
- Mark a record REJECTED_PERMANENTLY only with chain evidence: a conflicting spend confirmed, which `onEscrowChainState` already handles.
- Pass the real transaction hash in the dispute path, and match records by hash only.

### 6. LOW: the daemon-only reorg check fails open

`Trade.java:4727-4764`: the method returns early when `getMonerod()==null` and catches and logs every exception (lines 4761-4763). `isCairnportBlockingSettlement()` (lines 4712-4717) then answers from the stored flag.

**Scenario:** the daemon becomes unreachable, or a `getBlockHeaderByHeight` or `getTx` call errors, at the moment the buyer confirms payment sent. The reorg check is silently skipped and the confirm proceeds on the last stored state. That is acceptable on the pinned local daemon; with remote nodes, an unreliable node can suppress the check.

**Fix:** in `isCairnportBlockingSettlement`, treat a failed daemon check as blocking (refuse the confirm and ask the user to retry).

### 7. LOW: the automatic main-wallet rescan after a deep reorg drops every frozen (reserved) output

- `XmrWalletService.java:2943-2955` (commit 18)
- wallet2: `rescan_blockchain` → `clear_soft` → `m_transfers.clear()` (`vendor/veylorah-core/src/wallet/wallet2.cpp:4570-4573`). The frozen flag lives in each transfer.
- monero-java sends `rescan_blockchain` with no parameters (`MoneroWalletRpc.java:786-788`).

**Scenario:** after the rescan and `forceRestartMainWallet`, nothing calls `fixReservedOutputs()` (callers are only in TradeManager init and remove paths). The inputs of open offers' reserve txs, of in-flight deposits and of deposits under recovery are spendable. A withdrawal can then break offers or trades, or release recovery inputs early (see finding 4).

**Fix:** call `fixReservedOutputs()` after every rescan or reopen of the main wallet, before it can be used for new transactions.

### 8. LOW: recovery starts on one daemon's word that the deposit is unknown, without checking that the daemon is synced

`CairnportDepositRecovery.java:419-427` and `:574-608`.

**Scenario:** this can happen after a connection switch to a node that is still syncing (not possible while the pin holds; possible on mainnet without it).
1. `getTx(deposit)` returns null and the input key images read as NOT_SPENT, so a record is created.
2. `rescanSpent` (local nodes are trusted) marks outputs unspent that are in fact spent.
3. A recovery spend is relayed to the lagging node.
4. Once the node catches up, the deposit is confirmed and the trade is put into terminal TRAPPED with an error telling the user their funds are trapped. That is false. The spurious spend is invalid on the real chain, so no funds are lost.

**Fix:** require `xmrConnectionService.isSyncedWithinTolerance()` and a recent target height before creating a record or spending. Prefer a second source (for example, the main wallet's own view of the deposit) before concluding the deposit was never mined.

### 9. LOW: an input spent by an unknown transaction leaves recovery stuck for good, with the remaining inputs reserved

`CairnportDepositRecovery.java:574-579`.

**Scenario:** the arbitrator holds the trader's signed reserve tx. If the arbitrator publishes it (the penalty path) and it shares inputs with the deposit, the deposit can never be mined. Yet every step throws "spent by an unknown transaction". Any deposit input not in the reserve tx stays frozen while the trade is open. Nothing moves the record to OPERATOR_REVIEW, so no resume path exists.

**Fix:** when an input is spent on-chain by a confirmed transaction other than the deposit, treat the deposit as invalid. Then either release after `need` confirmations of that spend (same reorg watch), or move to OPERATOR_REVIEW so `.resume-recovery` applies.

### 10. LOW: the R9 cap is enforced only on the gRPC create and take paths

`CoreOffersService.java:256`, `CoreTradesService.java:148` are the only callers of `checkOfferWithinCap`.

**Problem:** the desktop offer, clone and take paths (`MutableOfferDataModel`, `CloneOfferDataModel`, `TakeOfferDataModel`) and the maker's acceptance of a take (`TradeManager` around line 864) never check the cap. The reward can also change between creation and take.

**Impact:** fails safe. `getRequiredDepositConfirmations` still enforces the uncapped requirement, so the trade simply waits longer than 720 blocks instead of being refused. It contradicts SPEC R9 ("refused").

**Fix:** move the check into `OpenOfferManager.placeOffer` and into the maker-side take handling.

---

## Questions (not verified)

- **Q1.** Is there any P2P or protobuf-level limit on offer-id characters or length that I did not find? If there is, finding 3 shrinks to that limit. I found none in `OfferBookService`, `OpenOfferManager` or `OfferPayload`.
- **Q2.** Finding 2 assumes the poll order (daemon check, then a wallet path that does not sync) inside one poll period. I verified it from the code; I did not reproduce it live. The exposure window is about one block and needs a reorg released at "tip + 1".
- **Q3.** Finding 1 assumes VEY keeps Monero's coinbase semantics (fees go to the miner, 60-block maturity). I checked the RPC `reward` field in the vendored source, not the consensus rules.

---

## Checked and fine

- **Order of checks on sign and create (fix 2/6):** the wallet is opened, the payout validated, then freshness is checked under `walletLock` immediately before `signMultisigTxHex` or `createTx` (`Trade.java:1362-1374`, `:4767-4782`). Every open clears freshness. A sign failure other than "stale data" marks nonces used.
- **Recording before release:** `recordPayout` runs before the signed hex is stored or sent in both sign paths and the dispute path (lines 1760, 2322). `nonceFresh=false` and `saveLocal` happen before the witness call, so a failed witness put fails closed.
- **Guard load:** a corrupt, missing or partial anchor or mirror requires recovery whenever a wallet exists (`CairnportTradeSafety.java:280-315`). The anchor is written before the mirror (a crash reads as a restore). The temp file is fsynced, then renamed. Leftover temp files are removed. Files are 0600.
- **Operator recovery:** applied only with chain state actually read (`known`), no on-chain or pool spend, and a non-empty reason file. The witness's records are merged. Freshness is still required afterwards.
- **R5b one allocation:** a newer ruling supersedes only CREATED or COSIGNED normal records. A non-LIVE status frees an allocation only with checkable evidence (commit 36 `resolvedWithEvidence`). A SETTLED record never frees anything, because a spent escrow is refused first.
- **Fee cap:** the payout fee cap (`atMost`, can only be lowered outside the testnet) is checked before signing. The normal-payout amounts are verified exactly against the contract and the deposits.
- **Deposit finalization (commit 13):** max(30, requirement) everywhere it was 30, and never while suspended. An unknown requirement means never unlock (`Integer.MAX_VALUE`).
- **Seller refusals (commits 7, 8, 10):** recovery, suspension or any `Cairnport:` refusal fails the task instead of sending a payout-less PaymentReceivedMessage. The nack re-export happens only when the last export may have been used (commit 9).
- **Payment-sent re-send (commit 16):** re-sends the unchanged, signed stored message to the seller's known node only. It stops when the payout is published or the trade is completed, and never changes the buyer's state.
- **One-sided escrow ruling (commit 27):** applies only when the winner's deposit alone is present and the balance equals exactly that party's own funds, and never to CUSTOM. The payout is capped at the wallet balance. Otherwise the existing amount checks fail closed.
- **Recovery spend (commits 29-33, 36):**
  - Recorded with its signed hex and fsynced (file and directory) before broadcast. A save failure means no broadcast and the in-memory state is rolled back.
  - Only the identical spend is re-broadcast. A replacement needs two "invalid" answers and stops for review after 3 spends per input.
  - A hash mismatch goes to OPERATOR_REVIEW. A resume file older than the stop is set aside.
  - Release only after the depth is re-read at release time and the spent state is proven from both the daemon and the wallet.
  - A reorg is watched until 100 blocks (configurable only upward). The deposit reappearing in a pool demotes RELEASED.
  - Fee limits are only tightened outside the testnet, and the approval API requires an existing trade.
  - An unreadable state file keeps everything reserved.
- **Payout re-broadcast (commit 29):** only the identical stored signed payout is re-broadcast. The upstream "revert state" path is skipped while a signed hex is held, so no replacement with different amounts is created.
- **Settlement status (commits 30, 31):** read-only; errors are reported as "unavailable".
- **Test hooks (commits 5, 6, 33):** read only through `CairnportTestHooks`, active only on `VEY_TESTNET` with a TESTNET daemon. A mainnet daemon turns them off for good.
- **Settings (commit 36):** values that loosen a limit are refused outside the testnet, and also before Config exists (`Config.appDataDir()` throws NPE). `MAX_CONFIRMATIONS` can be raised freely, but that only allows bigger trades that wait longer.
- **Deep-reorg rescans (commits 18-21):** at most one per wallet per 10 minutes. The trade wallet is reopened, so freshness is cleared and the next signature needs a fresh export. Apart from finding 7, no safety check is skipped.
- **Network pin (commit 1):** `Config` refuses any network other than `VEY_TESTNET`. The mainnet fee address still throws.
