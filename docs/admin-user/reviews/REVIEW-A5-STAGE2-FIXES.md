# REVIEW A5: Stage 2 fixes for A4 (patch 0067) and watch-key settings (patch 0110)

Reviewer: independent AppSec re-review (A5)
Scope: branch `cairnport-stage2-e2e` in /home/claude/up/haveno. Commit 725735d29 (0067, fixes for REVIEW-A4-STAGE2) and commit 0167cc6cc (0110, watch-key settings on the payment account screen, which calls `CairnportPaymentWatcher.getWatchKey` / `setWatchKey` / `setXmrWatchKey` from 47261c7ba). Main files: `core/.../cairnport/swaps/CairnportSwapUserService.java`, `CairnportSwapAdminService.java`, `CairnportSwapSellerClient.java`, `desktop/.../funds/swap/SwapView.java`, `desktop/.../cryptoaccounts/CryptoAccountsView.java`.
Method: manual review, plus proof-of-concept tests in a scratch copy (`/tmp/a5/core/src/test/java/haveno/core/cairnport/admin/A5PocTest.java`, fake seller `/tmp/a5poc/fake-seller.py`). The A4 PoCs were re-run against the fixed code. The full `haveno.core.cairnport.admin.*` suite passes (41 tests: 35 project tests and 6 PoCs). Nothing in /home/claude/up/haveno was changed. Line numbers are at 0167cc6cc. `CairnportSwapUserService.java` is the same at 725735d29.
Accepted limit (not re-raised): the M5 local-attacker port race is only reduced, because the swap engine has no challenge-response or Unix-socket option. N3 below is about the reduction itself not holding. It is not about the race.

## Status of A4 findings

| ID | A4 title (short) | Status | Evidence |
|----|------------------|--------|----------|
| H1 | Stop after BTC lock ends the swap | **Fixed** (small residual, N5) | `stop` reads events before and after the kill (`:263`, `:278`). Every state after `WaitingForBtcDeposit` counts as locked (`:92`, `:736`). Stop never ends a locked swap (`:279-284`). PoC A5-P1: Stop right after `BtcLockTxInMempool` is refused. Result: `finished=false btcLocked=true needsApp=true`. |
| H2 | Adopted buyer never watched | **Fixed** (new issue N1) | The tick resumes any unfinished swap whose program is not running (`:616-631`). It watches adopted pids (`:632-637`). PoC A5-P4a: the adopted buyer is killed, and a `resume` runs about 10 s later (`resumes=1`). |
| H3 | Route XMR seller not supervised | **Partly fixed** | Done: one saved password, restart when the seller stops, Stop refused while leg 1 is active (`:265`), supervision after leg 2 ends (`:783`). Not done: a seller that is slow to answer is orphaned and a second one is started (N2, PoC). An adopted seller is never stopped. `leg1Active` can be stale (N7). |
| M1 | Events reader stalls on long line | **Fixed** | Skips to the line end. Sets `eventsUncertain` (`:688-693`, `:703-706`). PoC A5-P2: a 4.1 MB line and a 100 KB line, then a lock line. Offset reaches the file end, and `btcLocked=true uncertain=true`. |
| M2 | No timeout on reply body | **Fixed** (see N4) | One 20 s deadline for headers and body. The size cap applies while reading (`CairnportSwapSellerClient.java:93-109`, `:144-185`). PoC A5-P3: a trickling body fails after 20,004 ms. Route RPC now has its own thread, but `startOrAdoptXmrSeller` brings RPC back under the main lock (N4). |
| M3 | 10x guard per poll | **Mostly fixed** (see N9) | Each automatic change must stay within ±20% of a saved anchor, at most once every 10 min (`CairnportSwapAdminService.java:344-381`). A push by hand shows target, current and BTC price, and sends only the confirmed price (`AdminView.java:621-627`). Still open: first use with no anchor, sticking, and feed freshness. |
| M4 | XMR address before BTC linked | **Fixed** | `payTo()` returns the XMR address only while `linkOk` (`:143-147`). The link is checked every 3 s (`:843-853`). The screen uses `payTo()` everywhere (`SwapView.java:182`, `:190`, `:245`). The withdraw path for the leg-1 wallet is only partly done (N7). |
| M5 | Fixed port, no identity check | **Partly fixed (accepted limit)**, see N3 | The port is random and the peer ID is pinned. But the saved port is probed with the saved password before any check. The password is reused. The address pin applies to one route only. PoC A5-N3b: an impostor on the saved port is adopted, and its XMR address is shown. |
| L1 | Resume cap never resets | **Fixed** (see N6) | Back-off resets on progress, with no limit once locked (`:617`, `:679`). But the pre-lock cap is now almost never reached (N6). |
| L2 | Unchecked `swap_id` | **Fixed** | UUID check, and lines without an ID are ignored once the ID is known (`:715-721`). jobs.json is re-checked on load (`:921-942`). Small gap: `xmrMinPrice` is not re-checked on load, and it goes into the TOML template (`:430`). Info only, because the file is 0600. |
| L3 | `putSeller` network calls under lock | **Fixed** (admin side) | RPC checks run before `synchronized (this)` (`CairnportSwapAdminService.java:184-191`). The user side has the same problem again (N4). |
| L4 | Manual price: note first, sequence race | **Fixed** | NOTE says "requested". A second NOTE is published on refusal. `priceLock` serialises changes. `nextSeq` checks the range (`:261-275`, `:428-432`). |
| L5 | `withdrawBtc` can hang | **Partly fixed** | Output goes to a file, and there is a real 10-minute `waitFor` (`:322-331`). The "no running swap" check is racy (N8). |
| I1 | User gRPC rate limit; raw error text | **Partly fixed** | Rate meters were added (`GrpcCairnportUserService.java:110-119`, `GrpcServer.java:106`). The `ERROR:` tail is still shown raw (`CairnportPaymentStatus.java:66`). |
| I2 | `localhost` resolved twice | **Fixed** | Stored as `127.0.0.1` (`CairnportSwapSellerClient.java:77`). |
| I3 | Plain-text passwords; folder modes | **Partly fixed** | Folder modes are fixed on every write. Logs are created 0600. Seller passwords are still plain text, and so is the route seller's password in `swap/xmr-seller/seller.json`. |
| I4 | FIXED to MARKET leaves old price | **Not fixed** | Same status text as before (`CairnportSwapAdminService.java:327-330`). Nothing on the screen says the seller keeps the old fixed price. |
| I5 | Fresh address before confirm, on UI thread | **Partly fixed** | The address is now taken after confirming (`SwapView.java:140`, `:170`). It is still taken on the JavaFX thread. |

## Verdict

- **0065 (admin pricing, seller client): approve.** M2 and M3 are fixed well enough. N9 lists the leftovers (Low).
- **0066 + 0067 (user swaps): approve after N1, N2 and N3 are fixed.** H1, H2, M1, M2 and M4 are properly fixed. The PoCs confirm it. The three new Medium findings are all in the supervision and adoption code the fixes added. N1 can run two programs on one locked swap. N2 can leave the user's XMR seller running unsupervised beside a second copy. N3 can show the user an attacker's XMR address (local attacker). N4 to N8 are Low and can follow.
- **0110 (watch-key settings): approve.** Private keys are refused before any network call, and no input is echoed in errors. N10 has minor UI points.

---

## New findings

| ID | Severity | Title |
|----|----------|-------|
| N1 | Medium | A live adopted buyer is not recognised when its path differs, so a second `resume` runs the same swap |
| N2 | Medium | A route seller that is slow to answer is orphaned (not stopped) and a second seller is started on the same data folder |
| N3 | Medium (local attacker) | The saved seller port gets the saved password before any check, the password is reused, and the address pin covers one route only. An impostor is adopted |
| N4 | Low | Network calls and a 15 s process wait run under the user service lock, partly on the JavaFX thread |
| N5 | Low | H1 residual: Stop does not wait for an adopted or force-killed buyer, and its exit is then ignored |
| N6 | Low | Resume counter resets on any event, so the pre-lock cap never triggers. Unlisted states can lock or loop |
| N7 | Low | Route: one shared seller, per-job decisions. An old route can stop the new route's seller. An adopted seller is never stopped. Stop uses a stale `leg1Active` |
| N8 | Low | `withdrawBtc`: check-then-act race with the resume tick |
| N9 | Low | Price anchor: no guard on first use, stuck after a 20% BTC move with only a status line, anchor kept after seller removal |
| N10 | Low | 0110: node RPC on the JavaFX thread. "Remove" has no confirm and no error handling |

### N1: Adopted buyer not recognised when its path differs, so the same swap runs twice (Medium)

- **Where:** `CairnportSwapUserService.isOurs` (`:558-567`), used by `isRunning` (`:551-555`) and the tick (`:616-627`).
- **Problem:** a buyer from an earlier run is "ours" only if `ProcessHandle.info().command()` equals `binDir()/cairnport-swap` exactly. On Linux, `command()` is read from `/proc/<pid>/exe`. Symlinks are resolved there, and a replaced binary shows as `"... (deleted)"`. `binDir()` uses `getAbsoluteFile()`, not the real path. So the check fails when the bin folder is a symlink (common for versioned installs and AppImage mounts), after an app update that replaced or moved the binary, or on macOS `/var` vs `/private/var`. That buyer is still alive. The tick then thinks nothing is running and starts `resume --swap-id` beside it. Stop also misses it (`:272`), marks the job finished (`:285-287`), and leaves the live program running unwatched.
- **PoC:** `A5PocTest.adoptedBuyer` part (b). The bin folder is a symlink to `app-1.0/`. A live buyer reports `command=/tmp/.../app-1.0/cairnport-swap`. Within 4 s the service launched a second program for the same swap (`second program launched=true`) while the first was still alive.
- **Impact:** two engines run one swap on one wallet and database. If the engine does not lock its database per swap, both drive the protocol (double broadcasts, conflicting state writes). Even if the second one fails at once, it is retried with back-off forever, because BTC is locked. Meanwhile the first one is unwatched: when it dies, nothing notices except this same loop.
- **Fix:** compare real paths (`toRealPath()` on `binDir`) and strip a trailing `" (deleted)"`. Also accept a match on `info.arguments()` containing this job's `--swap-id` or events file. If the start time matches but the path does not, do not launch: treat the swap as running, and show "check". Confirm whether `cairnport-swap` refuses a second process on the same swap. If it does, this drops to Low.

### N2: Route seller orphaned, second seller on the same data folder (Medium)

- **Where:** `routeStep` (`:794-816`). `xmrSellerRestartAt` starts at 0 and is not set by `startOrAdoptXmrSeller` (`:400-450`).
- **Problem:** "alive" is decided by `check_connection`, not by the process. A failed call overrides `xmrSeller.isAlive()` (`:796-802`). The restart branch then sets `xmrSeller = null` without stopping that process, and starts a new seller on a new random port with the same `--config` and data folder. A real seller needs several seconds to open its RPC port (opening the Monero wallet, Tor). The first route tick, 2-3 s after starting, finds it not answering yet and replaces it at once. The same happens whenever a busy seller misses one 20 s reply, including in the middle of a leg-1 swap.
- **PoC:** `A5PocTest.routeSellerSlowStartIsDuplicated`. The fake seller opens its port after 8 s. After 16 s: `seller starts=[12595 36043, 12605 40307] alive=2`, and the app talks only to the second one. In the N3 run, even a seller that starts at once was launched twice (`new seller started=[12838 45637, 12847 35179]`).
- **Impact:** two copies of the user's seller on one wallet and swap database. If the engine locks the database, the second exits. The app then restarts a new one every 30 s, never finds the original (its port is no longer saved), never links the redeem address, and never shows the XMR address. The original keeps running unsupervised, and Stop cannot reach it. If the engine does not lock, two sellers may act on the same leg-1 swap with the user's XMR locked.
- **Fix:** restart only when the tracked process has exited (`!xmrSeller.isAlive()`). If it is alive but not answering, report it and wait. Give a start-up grace period (for example 120 s) before the first probe, and set `xmrSellerRestartAt` when starting. If a hung seller must be replaced, `destroy()` it and `waitFor` its exit first (off the lock). Record the seller's pid and start time in `seller.json`, so an adopted seller can be identified and stopped (see N3 and N7).

### N3: Saved port gets the password first, the password is reused, and an impostor is adopted (Medium, local attacker)

- **Where:** `startOrAdoptXmrSeller` (`:405-418`, `:419-424`, `:435`), `routeStep` (`:822-841`), `stopXmrSeller` after each route (`:871-874`).
- **Problem:** the M5 mitigation (random port, pinned peer ID and address) is weaker than the commit says.
  1. On every app start and every restart, the client sends `Authorization: Bearer <saved password>` to the **saved** port before any identity check. Routes end by stopping the seller (`:873`), so the saved port is free between routes, and any local user can see it in `ss -ltn` while the seller runs.
  2. The same password is written into every new `rpc-auth.txt` (`:435`). A password captured once works on every later seller. With it, a local process can call `set_external_bitcoin_redeem_address` or `withdraw_btc` on the real seller, which it can find by scanning loopback.
  3. Adoption needs only `peer_id` to match. A libp2p peer ID is public: the liquidity bot and rendezvous see it. The XMR address pin is per job (`j.xmrDepositAddress`, `:835`), so a new route accepts any address.
- **PoC:**
  - `A5PocTest.routeSellerPasswordGoesToPortHolder`: an HTTP server on the saved port records `Bearer 01234567...`. The seller then started has an `rpc-auth.txt` that accepts that same password (`accepts leaked password=true`).
  - `A5PocTest.routeImpostorOnSavedPortIsAdopted`: the impostor answers with the saved peer ID and its own `monero_address`, and echoes the redeem address. No real seller is started, and the route shows `payTo=4AttackerAddress` with `linkOk=true`.
- **Impact:** the user is told to send XMR to the attacker's address (the original M5 impact). This works through a predictable port, not a lucky race.
- **Fix:** do not send the password to a port until the listener is known to be ours. Adopt only a process whose pid, start time and real path were saved at launch (as for buyers). On Linux, also check that the listening socket's inode belongs to that pid (`/proc/net/tcp` and `/proc/<pid>/fd`). Make a new password for every fresh start. Pin the seller wallet's primary XMR address in `seller.json` (it never changes for one data folder), and refuse a different one on any route.

### N4: Blocking work under the user service lock, partly on the JavaFX thread (Low)

- **Where:** `startOrAdoptXmrSeller` is `synchronized` and makes up to two RPC calls of up to 20 s each (`:400-418`). It is called from `routeStep` inside `synchronized (this)` (`:808-816`) and from `routeXmrToVey`, which `SwapView` runs on the JavaFX thread (`SwapView.java:170`, `:311-321`). `stop` waits up to 15 s for the process inside the lock (`:271`), also on the JavaFX thread (`SwapView.java:196-198`).
- **Problem:** while the lock is held, the 2 s tick (event reading and resumes) and every table refresh (`jobsSnapshot`, `:237`, called from `SwapView.refresh`) wait. A hung old seller on the saved port causes about 20 s of blocking on every 30 s restart attempt.
- **PoC:** in `routeSellerPasswordGoesToPortHolder`, the impostor takes 6 s per reply. `routeXmrToVey` took 12,715 ms, and a parallel `jobsSnapshot()` was blocked for 11,216 ms.
- **Impact:** the UI freezes for up to about 40 s. Resumes are delayed but not stopped (timelocks are hours), so there is no direct fund risk.
- **Fix:** do the adoption probe without the lock and take the lock only to publish the result. Run `stop`, `resume`, `buyVey` and `routeXmrToVey` off the JavaFX thread. In `stop`, release the lock while waiting for the process (mark the job "stopping" first, so the tick does not resume it).

### N5: H1 residual: Stop does not wait for an adopted or force-killed buyer (Low)

- **Where:** `stop` (`:269-287`), `exited` (`:529-531`).
- **Problem:** for an adopted buyer, `stop` calls `ProcessHandle.destroy()` and does not wait. After a 15 s timeout it calls `destroyForcibly()` and does not wait either. It then reads the events once, sets `pid = 0` and `finished = true`. When the program really exits, `exited` returns at once because `j.pid != pid`. The tick skips finished jobs. So a lock event written during the program's shutdown is never read, and the swap is never resumed.
- **Impact:** a narrow window (Stop pressed during the step into swap setup, on a buyer from an earlier run, and the engine finishes the setup during graceful shutdown). The outcome is the A4 H1 outcome.
- **Fix:** wait for the exit in every path (`ProcessHandle.onExit().get(timeout)`) before the second read. Keep the pid until the exit callback has run, and do the final read and the decision in `exited`. Never set `finished` before the program is known to be gone.

### N6: Resume counter and state list (Low)

- **Where:** `readEvents` (`:677-680`), `applyEvent` (`:736`, `:754-775`), tick (`:617`).
- **Problem:**
  1. `resumes` resets on any applied event, including `Released`, `TimelockChange`, or the first state a resume writes. A program that writes one line and then fails never reaches `MAX_PRELOCK_RESUMES`. It is restarted every 10 s forever.
  2. Locked is "not in the PRE_LOCK list". If the engine emits other pre-lock types with a swap ID (upstream has `RequestingQuote` and `Resuming`), a swap that never got BTC is marked locked. Stop is then refused for good.
  3. Final states are an allow-list. A final state not in the list (for example upstream `BtcEarlyRefunded`) is resumed forever, with the "keep open" notice.
- **Fix:** reset the counter only when the state moves forward. Before each automatic resume, and whenever a type is unknown, ask the engine (`cairnport-swap --json history`) for the swap's real state. List every type the engine emits in SWAP-API.md, and test against that list.

### N7: Route supervision is per job but the seller is shared (Low)

- **Where:** `routeTick` and `routeStep` (`:783`, `:871-874`), `stopXmrSeller` (`:452-456`), `stop` (`:265`), `withdrawRouteBtc` (`:358-368`).
- **Problem:**
  1. An earlier finished route whose `leg1Done` is still false (for example, the seller was not answering when it ended) calls `stopXmrSeller()` on the seller that a newer route is using.
  2. `stopXmrSeller` only stops a process started in this run. An adopted seller keeps running after its route ends. This is A4 H3 point 4 ("Stop cannot stop the old process").
  3. `stop` trusts `leg1Active`, which is up to 3 s old and is not updated while the seller is not answering. It should call `get_swaps` itself.
  4. `withdrawRouteBtc` needs the seller running. Once the route ends, the seller is stopped and the route is skipped. So BTC or XMR left in the leg-1 wallet can only be reached by starting a new route. There is no XMR withdraw at all.
- **Fix:** supervise the seller once (not per job), with its own saved state. Read `get_swaps` fresh in `stop`. Add a "start the XMR swap wallet to withdraw" action, with BTC and XMR withdraw.

### N8: `withdrawBtc` races the resume tick (Low)

- **Where:** `withdrawBtc` (`:314-327`).
- **Problem:** the "no running swap" check is done under the lock, but the withdraw runs after the lock is released. A swap waiting for its next resume is "not running" at that moment and passes the check. The tick can then resume a buyer on the same wallet folder while `withdraw-btc` runs. This is the clash L5 was about.
- **Fix:** set a "withdraw in progress" flag under the lock, and have the tick skip resumes while it is set. Or refuse while any unfinished job has a swap ID.

### N9: Price anchor leftovers (Low)

- **Where:** `CairnportSwapAdminService.follow` (`:344-381`), `removeSeller` (`:210-216`).
- **Can the feed bypass it?** Not within one policy. Every automatic price stays within ±20% of the anchor, which stays fixed for that policy (`:376`). A new policy record allows a 10x move from the old anchor and re-anchors at whatever the feed says at that moment. That needs a signed admin action, so it is acceptable.
- **Remaining points:**
  1. First use, with no anchor: `base = curSat` from the seller. If the seller reports 0, `withinAutoStep(0, x)` is true, so any price is sent and becomes the anchor.
  2. **It can get stuck.** Once BTC moves more than 20% from the anchor, automatic following stops until someone pushes by hand. The only sign is the status line. If BTC falls, the seller keeps selling VEY at the old, lower sat price. Publish a NOTE or show an alert, and say so on the admin screen.
  3. `removeSeller` keeps the anchor. A new seller added under the same name inherits it.
  4. A4 M3 point 3 (feed freshness, USD and BTC entries from the same moment) is not addressed.
  5. The push by hand is refused if the feed moved more than 0.5% since the preview. On a busy feed the admin may need several tries. This is minor.
- **Fix:** if there is no anchor and `curSat <= 0`, require a push by hand. Alert on "outside band". Clear the anchor in `removeSeller`. Check feed timestamps.

### N10: 0110 watch-key screen (Low)

- **Where:** `CryptoAccountsView.addCairnportWatchKeyRows` (`CryptoAccountsView.java:247-310`), `CairnportPaymentWatcher.setWatchKey` / `setXmrWatchKey` / `getWatchKey` (`:426-467`).
- **Checked, no finding:**
  - Bitcoin: `requirePublicDescriptor` refuses every base58 token of 40 or more characters that is not an xpub/tpub-family key. This includes WIF and xprv keys. The check runs locally, before the node call. `checkedDescriptor` also refuses a descriptor the node reports as private (`CairnportBtcRpc.java:125`).
  - Monero: only a valid primary address (prefix 18) and an account from 1 to 49 are stored. A seed or spend key fails the address check.
  - The refusal messages do not echo the input. The key field is cleared after a save.
  - Removing a key does not affect open trades (each trade keeps its own descriptor in the state file).
- **Points:**
  1. Save runs `checkedDescriptor` (a Bitcoin node RPC) on the JavaFX thread. A slow node freezes the screen.
  2. "Remove watch key" has no confirm and no try/catch (`:299-303`). A file write error is thrown on the JavaFX thread.
  3. A refused entry stays in the text field. If a user pasted a private key by mistake, it stays on screen. Clear the field on refusal too.
  4. Error popups show the node error text (`:296`), which can include the node URL. This is the user's own screen, so Info only.
  5. Info (pre-existing, made reachable by 0110): the legacy fallback at `CairnportPaymentWatcher.java:598` uses `readKeys().values().iterator().next()`. If the first stored key is now an `xmr-view:` entry, or all keys were removed, old BTC trades without a stored descriptor fail that check on every pass.

---

## PoC results (A5PocTest, at 0167cc6cc)

| Test | Result |
|------|--------|
| a4StopAfterLock (A4 P1) | Stop refused: "Your BTC is locked in this swap". `finished=false needsApp=true` |
| a4HugeLine (A4 P2) | `offset=4200338/4200338 btcLocked=true uncertain=true` |
| a4SlowBody (A4 P3) | Fails after 20,004 ms: "The seller did not answer within 20 s" |
| adoptedBuyer (a) (A4 P4) | Adopted pid 12851. After the kill, a resume ran (`resumes=1`, log present) |
| adoptedBuyer (b) (N1) | Live buyer via a symlinked bin folder. A second program was launched for the same swap |
| routeSellerSlowStartIsDuplicated (N2) | 2 sellers alive on one data folder. The app talks only to the second |
| routeSellerPasswordGoesToPortHolder (N3, N4) | Impostor got the Bearer password. The new seller accepts it. `routeXmrToVey` 12.7 s, `jobsSnapshot` blocked 11.2 s |
| routeImpostorOnSavedPortIsAdopted (N3) | No real seller started. `linkOk=true payTo=4AttackerAddress` |
