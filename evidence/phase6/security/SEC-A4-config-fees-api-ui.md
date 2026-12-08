# SEC-A4: network pin, fees, credentials, gRPC API, brand/UI (Cairnport Exchange fork of Haveno)

Reviewer: independent AppSec review, read-only. Repository /home/claude/up/haveno at acfd36f (base 6af6f0b, commits 1-47).
Scope: commits 1-2, 22-26 and 28, 44, 45-47; the account password, backup and wallet-rpc process code; the gRPC daemon as started by tests/phase5/stack.sh.

How this was checked: I read the code and ran three small probes against the compiled classes (core/common build output plus daemon-all.jar on the classpath, read-only). The probes are in /tmp/claude-0/-home-claude/dc66cb0a-abd5-5883-b1c8-9dfb08849cc0/scratchpad/sec-a4/ (probe, probe2, probe3):
- `Config` with mainnet and stagenet given on the command line and in `haveno.properties`;
- `CairnportSettings` after `Config` exists;
- `Res.brandText` on texts that contain addresses.

I also checked file permissions and log contents in the live phase-5 data directory (`ls`/`grep` only; no process was touched). No repository files were changed and nothing was rebuilt.

## Summary

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 0 |
| Medium | 2 |
| Low | 4 |
| Questions (not verified) | 4 |

The mainnet refusal holds. I found no way through the command line, the config file, letter case, or a static default. The wallet-rpc credential handling, the gRPC authentication and the brand-text handling of addresses and amounts are sound.

The two medium findings:
- VEY_TESTNET trusts Haveno's public developer key for arbitrators, filters, alerts and private notifications.
- The confirmation cap from commit 2 is enforced only on two gRPC calls. The desktop app, offer cloning, the maker side and the arbitrator skip it.

---

## Findings

### 1. MEDIUM: VEY_TESTNET accepts the publicly known developer key for arbitrator registration, network filters, alerts and private notifications
- **Where:**
  - `core/src/main/java/haveno/core/support/dispute/arbitration/arbitrator/ArbitratorManager.java:64`
  - `core/src/main/java/haveno/core/filter/FilterManager.java:127`
  - `core/src/main/java/haveno/core/alert/AlertManager.java:101`
  - `core/src/main/java/haveno/core/alert/PrivateNotificationManager.java:104`
  - All four come from commit 1. The private key is at `common/src/main/java/haveno/common/app/DevEnv.java:32`: `DEV_PRIVILEGE_PRIV_KEY = "6ac43ea1…"`, whose public key `027a381b…` is the first entry in every one of these lists.
- **Scenario:**
  1. An attacker runs an unmodified Cairnport daemon on the same P2P network.
  2. They call `RegisterDisputeAgent(arbitrator, registrationKey=<DevEnv private key>)`. `CoreDisputeAgentsService.registerDisputeAgent` → `arbitratorManager.getRegistrationKey(key)` signs with it.
  3. Every other node accepts the registration, because `027a381b…` is in `getPubKeyList()` for VEY_TESTNET whether or not `--useDevPrivilegeKeys` is set.
  4. Takers now pick the attacker as arbitrator for some trades. The arbitrator decides dispute payouts, so it can award the escrow to an accomplice.
  5. With the same key the attacker can also:
     - publish a Filter that bans the real arbitrator, seed node, payment methods or all offers (a network-wide denial of service);
     - publish an Alert, or a PrivateNotification to any user. Its text goes through `Overlay.message()` → `preProcessMessage`, so `[HYPERLINK:https://…]` becomes a clickable link inside an official-looking "update"/notification popup. That allows phishing for seeds or for payments to an attacker address.
- **Why current checks don't stop it:** the only check is "signature by a key in the list", and the list holds a key whose private half ships in the source. The commit comment says "isolated test network only". That is true today only because P2P is loopback-only (`vey_testnet.seednodes` = `localhost:2002`) and the Tor binaries are placeholders. Nothing in the code ties these keys to that isolation.
- **Impact today:** none outside one host. As soon as a second party can join the network (shared testnet, installer handed to testers), this becomes a high: arbitrator takeover and operator impersonation.
- **Fix:**
  - Generate Cairnport-owned privilege keys, keep the private halves offline, and list only their public keys for VEY_TESTNET in all four managers.
  - Make `--useDevPrivilegeKeys` refuse to start unless `useLocalhostForP2P` is also set.
  - Add a unit test asserting that `DevEnv.DEV_PRIVILEGE_PUB_KEY` is not in any VEY_TESTNET list.

### 2. MEDIUM: The confirmation cap (commit 2, R9) is enforced only on gRPC PostOffer and TakeOffer; the desktop app, offer cloning, the maker side and the arbitrator never check it
- **Where:**
  - The check is called only at `core/src/main/java/haveno/core/api/CoreOffersService.java:256` (postOffer) and `core/src/main/java/haveno/core/api/CoreTradesService.java:148` (takeOffer). `grep checkOfferWithinCap` finds no other callers.
  - Paths that skip it:
    - desktop create offer `desktop/.../offer/MutableOfferDataModel.java:318` → `openOfferManager.placeOffer`;
    - desktop clone `desktop/.../portfolio/cloneoffer/CloneOfferDataModel.java:169`;
    - API clone `CoreOffersService.java:318`;
    - desktop take `desktop/.../offer/takeoffer/TakeOfferDataModel.java:277` → `tradeManager.onTakeOffer`;
    - maker-side and arbitrator protocol tasks.
  - Above the cap, `CairnportTradeSafety.getOrSetRequiredConfirmations` (`CairnportTradeSafety.java:1098-1107`) only logs an event ("ABOVE CAP … settlement will not unlock"). It does not refuse.
- **Scenario:**
  1. A user of the branded desktop app (commits 45-47 ship it) creates an offer, or takes one, whose escrow needs more than `MAX_CONFIRMATIONS` (720) confirmations at the current block reward.
  2. No check runs. Both deposits are relayed and the trade's required confirmations are fixed at n > 720.
  3. Both parties' funds stay in escrow for n blocks. `getRequiredDepositConfirmations` returns n, and settlement waits for n.
  4. A malicious maker can also post such an offer with a modified client (or from the desktop). Desktop takers get no protection, because only the local client checks and the arbitrator does not.
  5. `checkOfferWithinCap` also runs `checkWitnessPolicy("offer or take a trade")` (the 0035 M2 node policy). Those same paths therefore also skip the witness-policy refusal.
- **Why current checks don't stop it:** the check sits in the API service layer and not in the shared core (`OpenOfferManager.placeOffer`, `TradeManager.onTakeOffer`, the maker's init-trade handling, and the arbitrator's deposit-request processing).
- **Fix:**
  - Move `checkOfferWithinCap` into `OpenOfferManager.placeOffer` (covers create, clone and API) and `TradeManager.onTakeOffer`.
  - Add a check on the maker when it receives `InitTradeRequest`, and on the arbitrator in `ArbitratorProcessDepositRequest` before relaying. Use the actual escrow: refuse and do not relay.
  - Make `getOrSetRequiredConfirmations` refuse (stop before relay) instead of only logging.
  - Add a test that drives the desktop data-model path.

### 3. LOW: The "only tightened off the testnet" safety-settings policy has no effect, because VEY_TESTNET is the only network that can run; several limits bypass it and none are range-checked
- **Where:**
  - `core/src/main/java/haveno/core/trade/cairnport/CairnportSettings.java:37-45` (`looseningAllowed()` is true whenever `Config` exists and the network is VEY_TESTNET);
  - `common/.../Config.java:828-833` (every other network is refused);
  - raw reads that skip `CairnportSettings`:
    - `CairnportTradeSafety.java:85` `cairnport.maxConfirmations` (`Integer.getInteger`);
    - `CairnportFeePolicy.java:42-43` `depositFeeOnTop`, `depositTopTierUnderLoad`;
    - `CairnportFcmp.java:30` `cairnport.fcmp`.
- **Verified by probe (probe2):**
  - Before `Config`, `looseningAllowed=false`.
  - After `new Config(--appDataDir=…)`, `looseningAllowed=true`, and:
    - `-Dcairnport.maxDepositFee=999000000000000` is honoured;
    - `-Dcairnport.requireDepositFeeApproval=false` is honoured;
    - `-Dcairnport.minConfirmations=1` is honoured;
    - `-Dcairnport.maxPayoutFee=-5` is returned unchanged (a negative cap).
  - The JVM also reads `-D` values from the `JAVA_TOOL_OPTIONS` environment variable (shown by the probe output itself), and from `JDK_JAVA_OPTIONS` and the jpackage launcher's `.cfg`.
- **Scenario:**
  1. Someone who can influence the user's environment or launcher config (a shared shell profile, a "performance tuning" tip, a repackaged installer) adds `-Dcairnport.requireDepositFeeApproval=false -Dcairnport.maxDepositFee=… -Dcairnport.maxConfirmations=100000 -Dcairnport.minConfirmations=1`.
  2. Every fee and confirmation protection from commits 1-2, 22-28 and 35 is silently loosened. The `log.error` in `refuse()` never fires on this network.
  3. `-Dcairnport.test.*` fault-injection hooks are also live on this network (`CairnportTestHooks.enabled` only needs VEY_TESTNET plus a daemon that reports TESTNET).
  4. A negative or zero value turns into a denial of service: every deposit or offer is refused.
- **Why current checks don't stop it:** the policy keys "may loosen" on the network name, and the only allowed network is the one where loosening is allowed. The documentation ("a hostile startup flag can only make the node stricter") does not hold for the product as built.
- **Fix:**
  - Key loosening on an explicit test switch (for example `--cairnportTestHarness=true`) that the harness passes and the installer never does, not on the network.
  - Route all `cairnport.*` reads through `CairnportSettings`.
  - Reject values outside a sane range (fees > 0, confirmations ≥ 1, cap ≥ min) at startup.
  - Log the effective values at startup.

### 4. LOW: The test harness's API configuration: fixed password on the command line, a 0.0.0.0 bind in the docker variant, and a shared lockout counter that any local process can trip
- **Where:**
  - `/home/claude/-cairnport-exchange/tests/phase5/stack.sh:37` (`--apiPassword=apitest … --apiBindAddress=127.0.0.1 --passwordRequired=false`);
  - `/home/claude/-cairnport-exchange/docker/haveno-stack.sh:17` (same password, `--apiBindAddress=0.0.0.0`);
  - `daemon/.../grpc/interceptor/PasswordAuthInterceptor.java:52,64-66` (one `GrpcCallRateMeter(5, MINUTES)` for all callers; upstream code).
- **Scenario:**
  1. On a multi-user host, any local user reads the password from `/proc/<pid>/cmdline` (or simply knows `apitest`). They can then call the full gRPC API on 127.0.0.1:9998-10000: withdraw funds, confirm payment, open disputes.
  2. In the docker stack, every container on `vey-isolated` (the four wallet containers and the tester) can do the same over the network.
  3. Without knowing the password, any local process can send 5 wrong passwords a minute. The global counter then answers RESOURCE_EXHAUSTED to the legitimate client as well, keeping the trader's API locked out for as long as it continues.
- **Why it matters:** testnet coins only, and the docs do not tell end users to run the daemon. But the harness is the only documented daemon recipe, and it would be copied.
- **Fix:**
  - Generate a random API password per node.
  - Pass it through `--configFile`/`haveno.properties` with 0600 permissions (Config already reads that file) instead of argv.
  - Keep `127.0.0.1` in the docker variant, or use a per-container network.
  - Key the failed-auth meter per remote address, so one local process cannot lock out everyone.

### 5. LOW: The dependency rebuild script can silently build a different commit than the one pinned, and the verification metadata then pins whatever was built
- **Where:** `/home/claude/-cairnport-exchange/scripts/build-jitpack-deps.sh:19-24`. `fetch()` runs `git fetch --depth 1 origin "$2" || git fetch origin`, then `git checkout --detach "$2" || git checkout --detach FETCH_HEAD`. jsonrpc4j is fetched by the tag `1.6.0.bisq.1`, which can be moved. `gradle/verification-metadata.xml` was regenerated from these local builds (origin "Cairnport: rebuilt from pinned source commit").
- **Scenario:**
  1. A maintainer rebuilds on a fresh machine.
  2. A pinned commit is no longer fetchable (force-push, deleted branch), or the tag was moved.
  3. The script builds the branch tip or the new tag target without failing. `SOURCES.txt` records the real HEAD, but nothing compares it with the pin.
  4. Gradle then fails on the hash mismatch. A maintainer who "regenerates verification metadata" to fix the build now pins unreviewed code.
- **Why current checks don't stop it:** the hash pin protects later builds, not the generation step. The script has no `rev-parse HEAD == $2` check.
- **Fix:**
  - Drop both fallbacks.
  - Pin jsonrpc4j by commit hash.
  - After checkout, assert `git rev-parse HEAD` equals the pinned hash.
  - Add a `compare-clean-builds.sh` step that rebuilds and compares the hashes with `verification-metadata.xml` before anyone updates it.
- **Observed in the working tree (not committed, not made by this review):**
  - `git diff` in /home/claude/up/haveno shows `gradle/verification-metadata.xml` re-pinning `com.github.bisq-network:bitcoinj:23ce3ee…` from `204e25ae…` to `12dd3fa5…`. The coordinate and the "rebuilt from pinned source commit" note are unchanged.
  - The same diff bumps bc 1.84→1.85 and guava 33.6.0→33.7.2 in `libs.versions.toml`.
  - A changed hash for the same source commit is exactly the case this finding describes. Whoever made that change should record why the rebuilt jar differs (toolchain, timestamp, a different source) before committing.
- **Also checked:**
  - `monero-java` (`build-monero-java.sh`) fetches an exact commit and fails if it cannot.
  - The wallet-bins archive is SHA-256-pinned in `build.gradle` and is never downloaded.
  - `exclusiveContent` in `build.gradle` keeps these groups off Maven Central and jitpack (no dependency confusion).
  - Dependency verification runs in strict mode (no lenient override in `gradle.properties`).

### 6. LOW: Nothing checks that the connected daemon is a Veylorah testnet daemon; Veylorah mainnet exists
- **Where:**
  - `core/src/main/java/haveno/core/api/XmrConnectionService.java:1507`: the daemon's reported network type is read only to switch test hooks off.
  - The patched monero-java maps `MAINNET(124,125,126)` and `TESTNET(121,122,123)` to Veylorah prefixes (`patches/monero-java/0001`), so a real Veylorah mainnet exists.
- **Scenario:** a user points `--xmrNode`, or the API/desktop connection settings when not fixed, at a Veylorah mainnet daemon. The only remaining barrier is that wallet-rpc runs with `--testnet` (`XmrWalletService.java:2369-2371`).
- **Why it is only low:** testnet-prefix addresses cannot receive mainnet coins, and wallet2's genesis check should stop a testnet wallet from syncing against a mainnet chain. I did not run this (see Q3). The "network pin" therefore rests on one flag in an external binary, not on a Cairnport check.
- **Fix:** in `XmrConnectionService`, refuse (do not set) any connection whose `getInfo().getNetworkType()` is not `TESTNET` while on VEY_TESTNET. Show a clear error. Add a unit test.

---

## Questions (not verified)
- **Q1. Desktop deposits always refused?** The desktop UI never calls `CairnportFeePolicy.approveOffer/approveTake` (grep of `desktop/src/main`: none). `REQUIRE_APPROVAL` is on by default, so `checkDepositFee` throws for every desktop deposit. This fails closed (no funds risk) but would block desktop trading. Is that intended until a desktop approval dialog exists?
- **Q2. Above-cap trades: long wait or never?** The event text says "settlement will not unlock", but `Trade.getRequiredDepositConfirmations()` returns n, and I found no other cap check. Do above-cap trades (reachable via finding 2) wait n blocks, or never settle?
- **Q3. Testnet wallet against a mainnet daemon:** does `veylorah-wallet-rpc --testnet` refuse to sync against a Veylorah mainnet daemon (genesis mismatch)? Not run; this needs a mainnet daemon, which is out of scope here.
- **Q4. Backlog after relay:** the relay-time check (commit 28) protects only the moment of relay. A backlog that builds after relay (Monero has no fee bump) can still leave both deposits unconfirmed until the pool expires them. The cost to an attacker is real fees on a full block or more of transactions. Confirm this is an accepted, documented limitation.

---

## Checked and fine
- **Mainnet refusal (commit 1):**
  - `Config` throws for every network but VEY_TESTNET. It is checked before the static network is assigned (`Config.java:828-833`, `976-977`).
  - Probe 3: `baseCurrencyNetwork=XMR_MAINNET` and `xmr_mainnet` in `haveno.properties`, and `--baseCurrencyNetwork=XMR_STAGENET`, were all refused. `vey_testnet` was accepted.
  - `Config` reads no environment variables for this. The gRPC API cannot change it. `Version.setBaseCryptoNetworkId` only takes the constructed value.
  - `CairnportSettings` fails closed before `Config` exists.
  - The local node is started with `--testnet` for VEY_TESTNET (`XmrLocalNode.java:88-89`).
  - Address validation uses Veylorah testnet prefixes, so Monero and Veylorah mainnet addresses are rejected.
- **Fee commits 22-26 and 28: who can make the user overpay?** A peer or pool flooder can push the tier up. The fee actually paid is capped by:
  - `min(user approval, 0.05 VEY, 2 % of trade amount)` (`CairnportFeePolicy.checkDepositFee`), checked before anything is relayed;
  - a taker approval used once, with a 600 s TTL;
  - a maker approval consumed only when its deposit is committed and revoked on cancel;
  - expiry, which also rejects timestamps set in the future.

  The price provider has no input into deposit fees.
- **Fee commits: underpaying.**
  - The arbitrator rejects fees below its own default estimate (`XmrWalletService.verifyTradeTx`).
  - Right before relaying it re-reads both deposits from the pool, requires the fee recorded at verification (`depositFromPool`), and refuses either deposit if it is below the clearing rate (`checkRelay`).
  - Pool txs without fee or weight are ignored. The arbitrator's own unrelayed deposits are excluded.
  - Fee on top (the default) keeps the escrow amount exact.
- **Fee quote (commit 26):** a dry run to this wallet's own address, never relayed. It is authenticated through the gRPC password. Error text is put into JSON with quotes and backslashes neutralised.
- **Commit 44:** after reopen, the fixed node comes back from `config.xmrNode` and its credentials. `isFixedConnection()` still blocks API `setConnection` (`XmrConnectionService.java:594`). No credential is persisted by this path.
- **wallet-rpc process manager (`MoneroWalletRpcManager.java:79-129`):**
  - A random 32-byte RPC login and the daemon login are written to a 0600 (or owner-only ACL) temp config file, which is deleted after start, never put on argv.
  - wallet-rpc binds `127.0.0.1`.
  - `MoneroRpcConnection.toString()` masks passwords. 311 `password=` occurrences in the live `alice/haveno.log` are all `null` or masked.
  - No seed, view or spend key, witness token or API password was found in that log.
- **Account password, backup and restore (`CoreAccountService`):** the fork's changes are wording only.
  - Backup excludes the binaries and the API hidden-service keys.
  - Restore refuses an existing account, rejects zip entries outside the data dir (`ZipUtils.unzipToDir` normalise + `startsWith`), and skips installation files, config, Tor runtime and non-ASCII root names.
  - Password-change errors name docs, not secrets.
- **File permissions in the live data dir:**
  - `.keys` files, `cairnport-deposit-recovery.properties`, trade-safety and anchor JSON, and the secrets dir are 0600/0700.
  - `cairnport-fee-approvals.properties` (fee ceilings only) and the logs are 0644 in 0755 directories. That is readable but not writable by other users, and holds no secrets. Hardening option: create the data dir 0700.
- **gRPC daemon:**
  - Refuses to start with an empty `apiPassword` (`HavenoDaemonMain.java:80`, `GrpcServer.java:80`).
  - Defaults to `127.0.0.1`.
  - Compares SHA-256 digests in constant time.
  - The fork's new calls (deposit fee quote, Cairnport status, recovery-fee approval) are behind the same interceptor, rate-limited, and limited to this node's own trades.
- **Brand texts and display code (commits 45-47), funds-relevant:**
  - Probe: `Res.brandText` left `MH1BFXMRpS2jHavenoX…` unchanged. Only the whole word "Haveno" changes, never inside an address or identifier.
  - The currency substitution `XMR→VEY` / `Monero→Veylorah` runs only on bundle templates, before `MessageFormat` arguments (addresses, amounts) are inserted.
  - `brandText` no longer touches plain URLs.
  - Amounts keep their numbers; only the code suffix changes. `formatCompactXmr` strips both codes.
  - Offers, JSON dumps and the API use the internal "XMR" code (review 8 confirmed, and I spot-checked `getBaseCurrencyDisplayCode` callers in core: display only).
  - Minor: the whole word "Haveno" inside peer-supplied text shown in a popup (for example a reference field) is rewritten to the brand name. Cosmetic, and it cannot alter an address or amount.
- **Config-driven URLs:** `brandWebUrl`/`brandSupportUrl`/`brandSourceUrl` must be `https://`, at most 200 characters, with a valid host and port, no user info, no quotes, braces or `]` (`Config.java:1126-1140`). They are opened only through `GUIUtil.openWebPage`, behind the "open in browser?" popup. `brandUrl` rewrites only Haveno's exact hosts. Under a brand, an update alert opens the operator's download page, never Haveno's downloader.
- **Resources from config:** `brandTheme` must match `none|[a-z0-9][a-z0-9-]{0,31}` and the resource must exist. Brand images take a fixed resource prefix. There is no path traversal.
- **Installer (commit 47):** the network is pinned to `--baseCurrencyNetwork=VEY_TESTNET`. `--license-file` is shipped. Names are quoted. `brandAppName` is a build-time property only. The Tor jars are empty placeholders, so a build for a real network fails closed (no Tor) rather than leaking traffic; `build-jitpack-deps.sh` documents that genuine artifacts are required.
- **Secrets in exceptions and logs (fork diff):** no new log or exception text includes a password, token, key or seed. The witness token is read from a file and only its hash is logged or used. Exception texts name files and docs only.
