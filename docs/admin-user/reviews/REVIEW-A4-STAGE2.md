# REVIEW A4: Admin and user stage 2 (patches 0065 and 0066)

Reviewer: independent AppSec review (A4)
Scope: commits 1a1939b22 (0065) and cce3c7d19 (0066) on `cairnport-main` in /home/claude/up/haveno. Mainly `core/.../cairnport/swaps/*` (`CairnportSwapSellerClient`, `CairnportSwapAdminService`, `CairnportSwapPricing`, `CairnportSwapUserService`), `core/.../cairnport/user/CairnportPaymentStatus.java`, `daemon/.../GrpcCairnportUserService.java`, `desktop/.../funds/swap/SwapView.java`, the Swaps tab in `desktop/.../cairnportadmin/AdminView.java` and `PendingTradesView`. Checked against docs/swaps/SWAP-API.md and TWO-STEP-ROUTE.md.
Method: manual review. Proof-of-concept unit tests ran in a scratch copy (`/tmp/a4/core/src/test/java/haveno/core/cairnport/admin/A4PocTest.java`). All 4 PoCs behaved as described below. Nothing in the tree was changed. Line numbers are at cce3c7d19.

## Summary

| ID | Severity | Title |
|----|----------|-------|
| H1 | High | Stop is accepted after the BTC is locked. The swap is then marked finished and is never resumed |
| H2 | High | A buyer left running by an earlier app run is adopted by pid but never watched. When it dies, nothing resumes it |
| H3 | High | The user's XMR seller (route leg 1) is not supervised: no restart, killed by Stop whatever its state, and broken after an app restart |
| M1 | Medium | One events line over 4 MB stops the events reader for good. Lines over 64 KB are dropped silently |
| M2 | Medium | Seller RPC has no timeout on the reply body. One slow reply freezes polling, the admin screen, and the user's resume thread |
| M3 | Medium | The 10x guard is per poll, so a bad price feed moves the seller price 10x every minute. The manual push skips it with no preview |
| M4 | Medium | The route shows the XMR deposit address before the BTC redeem address is linked |
| M5 | Medium | Fixed RPC port 9965 and no check of who answers it. A local process can show the user its own XMR address |
| L1 | Low | The 20-resume cap is for the life of the swap and never resets |
| L2 | Low | `swap_id` from the events file goes into argv without a check. jobs.json is not re-checked on load |
| L3 | Low | `putSeller` holds the service lock during network calls, and the screen's table refresh waits on that lock |
| L4 | Low | Manual XMR/BTC price: the signed NOTE is published before the seller accepts the price. Sequence is read from the seller and raced |
| L5 | Low | `withdrawBtc` can hang past its 10-minute limit and runs on the same wallet folder as running buyers |
| I1-I5 | Info | Hardening notes |

Verdict: **reject the user swap part (0066) in its current form.** H1, H2 and H3 each break the one rule the swap contract says can lose funds: keep the swap program running until the swap ends. Approve 0066 once H1 to H3 and M1, M2 and M4 are fixed. **0065 (payment status, seller client, admin pricing) is acceptable** once M2 and M3 are fixed or explicitly accepted.

What is done well (checked, no finding): `--max-price` is rounded down (`setScale(8, DOWN)`) and is exactly the number shown in the confirm dialog. The seller URL check refuses non-http, user info, and any host other than 127.0.0.1, localhost or ::1. The client uses no proxy and no redirects and caps the reply at 4 MB. `*_seed` methods are refused in the client and `CAIRNPORT_ALLOW_SEED_RPC` is removed from the child environment. ProcessBuilder gets a list of arguments, never a shell string. The seller peer address, refund address and withdraw address are checked by regex. The TOML template gets only a regex-checked path and a `BigDecimal` string, so there is no TOML injection. The XMR seller's RPC password is random, never on the command line, and only an HMAC verifier is written to disk. Job, config, auth and events files are 0600 in a 0700 folder. Seller passwords are never logged or shown again. Every price change checks the Pricing role. The payment status column and `GetPaymentStatus` are read only and behind the API password. No "Haveno" text is shown to users.

---

## H1: Stop is accepted after the BTC is locked, and the swap is never resumed (High)

- **Where:** `CairnportSwapUserService.java:232-243` (`stop`). It checks `j.btcLocked`, which is only set when the 2-second `tick` (`:465-477`) has read the events file. `stop` does not read the events first.
- **Problem:** there are two gaps.
  1. The BTC lock is broadcast during `SwapSetupInflight`, before the program writes `BtcLockTxInMempool`. Stop is allowed during that whole step.
  2. After `BtcLockTxInMempool` is written, Stop is still allowed until the next tick, up to 2 s later.

  `stop` then kills the process and sets `finished = true` and `outcome = STOPPED`. `onExit` (`:395-413`) reads the last events and sets `btcLocked = true`, but it resumes only when `!j.finished`. `resume` refuses with "This swap has ended". `start` skips finished jobs. So the swap is never run again, and if it stays offline past the punish timelock the seller can keep the BTC. The screen even shows "Your BTC is locked", with no warning, because `needsApp()` is false.
- **PoC:** `A4PocTest.stopAfterBtcLockIsAccepted`. A fake buyer writes `BtcLockTxInMempool`. Stop is called right after. Result: `finished=true outcome=STOPPED btcLocked=true needsApp=false`, and `resume` throws.
- **Fix:**
  1. In `stop`, call `readEvents(j)` under the lock first.
  2. Treat the swap as locked from `SwapSetupInflight` onwards (any state after `WaitingForBtcDeposit`), not only from `BtcLockTxInMempool`. Better still, ask the program: run `cairnport-swap --json history` and allow Stop only if the swap is not in the database or is in a pre-lock state.
  3. Never set `finished` on Stop once `swapId != null`. Use a separate "paused by user" flag, and in `onExit` resume whenever the events show the BTC is locked, whatever the flag.
  4. Add a test for both gaps.

## H2: An adopted buyer is never watched, so it is not resumed when it dies (High)

- **Where:** `start` (`:186-197`), `ensureRunning` (`:415-423`), `isRunning` (`:425-432`).
- **Problem:** the swap processes are left running when the app closes, on purpose. On the next start, `isRunning` finds the old pid alive and adopts it. Nothing then watches it: `onExit` is attached only to processes started in this run, and `tick` never checks whether a process is alive. If the adopted buyer later crashes, the swap stays down until the app is restarted again.

  The pid check is also weak. It accepts any live process whose command ends in `cairnport-swap`. That includes another job's buyer that got the reused pid, or another user's buyer. Then this job is never resumed at all. If `ProcessHandle.info().command()` is empty (allowed by the JDK, common on macOS and Windows for some processes), a live buyer is not recognised, and a second `resume` runs on the same swap.
- **PoC:** `A4PocTest.adoptedBuyerNotResumedWhenItDies`. A job with BTC locked points to a live `cairnport-swap` process. The service starts and adopts it. The process is then killed. 15 s later, no resume was launched (`job pid` is still the dead pid, `needsApp=true`).
- **Fix:**
  1. For an adopted pid, call `ProcessHandle.onExit()` and route it to the same `onExit` logic.
  2. In `tick`, for every unfinished job with a `swapId`, call `ensureRunning` when the process is not alive. This catches every case, including a lost callback.
  3. Identify the process properly: compare the full command path with `binDir()/cairnport-swap`, check the arguments contain this job's `--swap-id` or events file, and compare `startInstant` with a value saved when it was launched. Or have the program write a lock or pid file in its data folder and check that.

## H3: The user's XMR seller (route leg 1) is not supervised (High)

- **Where:** `startXmrSeller` (`:295-325`), `stopXmrSeller` (`:327-331`), `stop` (`:241`), `routeStep` (`:587-628`), `tick` (`:467`).
- **Problem:** TWO-STEP-ROUTE.md says the user is the seller in leg 1, and "the user's seller resumes on restart. If it stays offline past the punish timelock, the bot may take the coins." The code breaks this in four ways.
  1. **No restart.** `routeStep` restarts the seller only when `xmrSellerClient == null`. If the seller process dies, the client stays set and the seller is never started again. The screen shows "not answering".
  2. **Stop kills it whatever its state.** `stop` on a route checks only leg 2's `btcLocked`, then calls `stopXmrSeller()`. If leg 1 has XMR locked in a swap with the liquidity bot, the user's seller goes offline mid-swap. The job is finished, so it is never restarted.
  3. **Finished jobs are skipped.** `tick` skips finished jobs, so once leg 2 ends (done, refunded or stopped), leg 1 is not looked after at all, even if it has a swap in progress.
  4. **App restart.** The old seller process survives the app. On the next run, `startXmrSeller` sees `xmrSeller == null`, overwrites `config.toml` and `rpc-auth.txt` with a new password, and starts a second seller on the same port and data folder. The second one fails to bind or to lock the database. The client then talks to the old seller with the new password and gets 401 forever. The redeem address can no longer be re-linked, and Stop cannot stop the old process.
- **Fix:** supervise leg 1 like leg 2. Keep a separate leg-1 state in the job. Restart the seller from `tick` when it is not alive. Reuse the existing password (store it 0600, or reuse the running process if it answers with the saved password) instead of writing a new one. Refuse Stop while leg 1 has a swap past "XMR locked" (read `get_swaps`). Keep looking after leg 1 until its own swaps have all ended, even after leg 2 is finished.

---

## M1: The events reader stalls on one long line (Medium)

- **Where:** `readEvents` (`:480-509`).
- **Problem:** the reader takes at most 4,000,000 bytes from `eventsOffset`. If those bytes contain no newline, `start` stays 0, the offset does not move, and the next tick reads the same 4 MB again, forever. Every later line is lost, including `BtcLockTxInMempool`, timelock warnings and the final state. With `btcLocked` never set, Stop stays allowed (see H1) and the user never gets the punish warning. Separately, any line over 64 KB is skipped with no log of what it was. A real lock event with a large `content` would be lost.
- **PoC:** `A4PocTest.hugeLineStallsEvents`. One 4.1 MB line, then a `BtcLockTxInMempool` line. After three reads: `offset=0 btcLocked=false`.
- **Fix:** when no newline is found in a full buffer, scan forward to the next newline and skip the line (log it). Log every skipped long line. Treat "events stalled" as unknown state: refuse Stop and keep resuming.

## M2: No timeout on the RPC reply body (Medium)

- **Where:** `CairnportSwapSellerClient.java:87-100`. `HttpRequest.timeout(15 s)` covers only the wait for the response headers. With `BodyHandlers.ofInputStream()`, `readNBytes` blocks for as long as the seller keeps sending bytes slowly.
- **Problem:** a seller is less trusted than the admin key. A stuck or hostile seller (or anything on its port, see M5) can hang:
  - the admin poller, which is one thread for all sellers, so price following stops for every seller;
  - `putSeller`, which holds the service lock, so the admin screen's refresh (`getSellers` takes the same lock) freezes the JavaFX thread (see L3);
  - the user's `cairnport-swap-user` thread. `routeStep` runs on it, and so does every scheduled `ensureRunning`. One hung leg-1 call stops event reading and auto-resume of every swap.
- **PoC:** `A4PocTest.slowBodyHangsClient`. The server sends headers, then one byte a second. `call()` was still blocked after 25 s.
- **Fix:** read the body with an overall deadline. For example use `BodyHandlers.ofByteArray()` with a size check from a limiting subscriber, or `sendAsync(...).get(15, SECONDS)` and cancel on timeout. Also run the route RPC on its own executor so it can never block event reading or resumes.

## M3: The 10x guard does not limit a bad feed (Medium)

- **Where:** `CairnportSwapAdminService.follow` (`:286-306`), `CairnportSwapPricing.withinAutoStep` (`:63-67`), `usdPerBtc(PriceFeedService)` (`:71-77`).
- **Problem:**
  1. The guard compares the new price with the seller's current price, and runs every 60 s. A bad or hostile feed can move the price 9.9x in one poll and 9.9x again in the next, so about 100x in two minutes. The baseline (`curSat`) also comes from the seller. A seller that reports 0 or a different hash removes the guard.
  2. `pushPolicyPrice` (force) skips the guard. The confirm dialog does not show the sat value or the BTC price it will send, so the admin approves a number they have not seen.
  3. Freshness relies on the feed's own timestamps (30 min window). The USD and BTC entries are not checked to be from the same moment.

  The impact is bounded: buyers in the app pass `--max-price` from their own feed. But outside buyers, and the operator's VEY stock, get the wrong price.
- **Fix:** anchor the automatic limit to the signed policy, not to the last pushed price: for example refuse an automatic price outside ±X% (say 20%) of the price at the time the policy was applied, or of a slow average of the feed kept by the app. Limit automatic changes per hour. Show the target sat, the current sat and the BTC price in the force-push dialog. Keep the last price the app sent (and its sequence) locally, and use it as the baseline instead of the seller's report.

## M4: The route shows the XMR address before the BTC is linked (Medium)

- **Where:** `routeStep` (`:603-611`) fetches `xmrDepositAddress` before leg 2 has a deposit address. `SwapView.java:184-186` and `:246` show it as soon as it is known.
- **Problem:** the user is told "Send your XMR to ..." while step 2 still says "preparing". If the XMR is sold before `set_external_bitcoin_redeem_address` succeeds, the BTC goes to the XMR seller's own wallet. The app has no way to withdraw from that wallet (`withdrawBtc` only runs `cairnport-swap`). The funds are not lost but are stranded, and the user does not know.
- **Fix:** show the XMR address only when `redeemLinkedTo != null` and equals the current `depositAddress`. Re-check the link with `get_external_bitcoin_redeem_address` on every tick. Add a withdraw path for the leg-1 seller wallet.

## M5: Fixed port and no identity check for the user's XMR seller (Medium, local attacker)

- **Where:** `startXmrSeller` (`:312`, `:322`).
- **Problem:** the client always talks to `127.0.0.1:9965` (or a system property). Any local process, including another user on a shared machine or a leftover seller (H3), can hold that port first. The client then sends the Bearer password to it and trusts its answers. The XMR deposit address the user is told to pay comes from `monero_address`, so an impostor can show its own address and take the XMR. The redeem-address read-back check does not help, because the impostor echoes it.
- **Fix:** pick a free random port per run, check the started process is alive and is the one holding the port, and have the seller prove it knows the password (for example a challenge answered with HMAC). Or use a Unix socket inside the 0700 folder. Check that `peer_id` matches the seller's data folder.

---

## L1: Resume cap never resets (Low)

- **Where:** `onExit` (`:401-408`).
- **Problem:** `resumes` only ever goes up, and auto-resume stops at 20 for the life of the swap, even if the swap made progress in between. A long swap on a flaky network can run out of resumes while the BTC is locked. Then only a manual Resume or an app restart helps, and the user may be away.
- **Fix:** reset `resumes` when a new event arrives. While `btcLocked`, never stop resuming. Keep a back-off of, say, 5 minutes and show the warning.

## L2: Unchecked `swap_id` goes into argv (Low)

- **Where:** `applyEvent` (`:518-521`), `launchBuyer` (`:372`), `loadJobs` (`:653-661`).
- **Problem:** the first `swap_id` in the events file is stored and later passed as `resume --swap-id <value>`. It is not checked to be a UUID. It cannot inject a shell command (argv list), but a value starting with `-` can be read as an option. Lines without a `swap_id` are also applied. jobs.json fields are trusted on load.
- **Fix:** accept `swap_id` only if it matches a UUID pattern. Ignore lines without one once the swap ID is known. Re-check `seller`, `maxPrice`, `swapId` and `changeAddress` on load.

## L3: Network calls under the service lock (Low)

- **Where:** `CairnportSwapAdminService.putSeller` (`:175-197`) is `synchronized` and makes two RPC calls. `readSellers` (`:347`) uses the same lock and is called from the screen's refresher on the JavaFX thread.
- **Problem:** while an admin adds a slow seller (up to about 40 s, or forever with M2), the whole admin screen freezes.
- **Fix:** do the RPC checks before taking the lock, and take the lock only for the file write.

## L4: Manual price: note first, sequence raced (Low)

- **Where:** `setManualPrice` (`:220-234`), `follow` (`:302`).
- **Problem:** the signed NOTE ("price set to N") is published before `set_fixed_price`. If the seller refuses, the audit log records a change that never happened. The sequence is `seller's sequence + 1`, read just before. The poller and a manual push can read the same value and one of them is refused. A seller that reports a huge sequence makes `+1` overflow.
- **Fix:** publish a second NOTE when the seller refuses (or word the first as "requested"). Serialise price changes per seller. Check the sequence is in a sane range.

## L5: `withdrawBtc` can hang (Low)

- **Where:** `withdrawBtc` (`:255-273`).
- **Problem:** `readNBytes` runs before `waitFor`, so the 10-minute limit never applies if the program keeps stdout open. Output over 64 KB makes the program block on a full pipe. It also runs on the same `--data-base-dir` as running buyers, which can clash on the wallet database.
- **Fix:** redirect output to a file, then `waitFor` with the timeout. Refuse withdraw while a buyer is running, or confirm the program supports concurrent use.

---

## Info (hardening)

- **I1:** `CairnportUser` gRPC is registered with no rate-limit interceptor (`GrpcServer.java:106`). `GetPaymentStatus` with an empty ID walks every open trade. Add the same rate meter as the other services. The `ERROR:` status text includes a raw exception message: make sure it can never contain RPC URLs or credentials.
- **I2:** `checkedUri` resolves `localhost` at check time, and the HTTP client resolves it again on connect. Store `127.0.0.1` or `[::1]` instead of the name.
- **I3:** Seller passwords are stored in plain text (0600). Consider encrypting them with the admin key file's key. `mkdirPrivate` sets 0700 only when it creates the folder. Check and fix the permissions of an existing `swap`, `xmr-seller` and `cairnport-admin` folder. The `.log` files use the default umask.
- **I4:** When the VEY/BTC policy changes from FIXED to MARKET, sellers keep the last fixed price indefinitely. Show this clearly on the admin screen, or clear the price.
- **I5:** `SwapView` takes a fresh wallet address on the JavaFX thread before the confirm dialog, even if the user cancels. Take it after confirming, off the UI thread.
