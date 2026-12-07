# Review 6 / patch 0044: keep the fixed monerod connection when the account is reopened

Commit d19dd06 (haveno), file core/src/main/java/haveno/core/api/XmrConnectionService.java.
The exported patch 0044 is byte-identical to the commit diff (checked).

**Verdict: APPROVE.** The patch is correct and minimal. It affects only fixed-connection nodes. It does not create duplicate pollers, leak connections, double-register listeners or break shutdown, and it adds no security regression. The findings below are Low/Info. None blocks the patch. One finding (F1) says the commit message overstates the password-change case.

## Why the change is needed and correct

- `doInitializeConnections` always clears `connections` (XmrConnectionService.java:1224-1226). Before the patch, a re-run with `isInitialized == true` skipped the fixed branch. `initialConnection` stayed null, and `canSwitchToBestConnection()` is false for fixed nodes (:730). So `setConnection(null, ...)` at :1370 set `monerod = null` and `connectionList.setCurrentConnectionUri(null)` (:516-519). The reported bug is real.
- The only re-entry point is `initialize()` from the `onAccountOpened` listener (:1188-1201). The other two callers of `initializeConnections` do not reach the changed branch:
  - `setNodeSettings` (:336) is guarded by `requireEditableNodes()` (:412-417), which throws when `--xmrNode` is set.
  - `doFallbackToBestConnection` (:984-1001) sets `fallbackApplied = true` first, so `isFixedConnection()` (:1633-1635) is already false and the non-fixed branch runs.
- Nodes without a fixed connection are unaffected. The `else` branch is reached only when `isFixedConnection()` is true (:1283 / :1336). That includes `--xmrNode` set to localhost with the local node ignored, and the state after a fallback, because `isFixedConnection()` is false in both.

## Answers to the review questions

1. **Pollers, leaks, listeners, shutdown.**
   - Pollers: there is a single `monerodPoller` field, and `startPolling` and `updatePolling` always call `stopPolling()` first under `lock` (:1393-1408). No duplicate poller can result.
   - `XmrLocalNode.startPolling()` also stops its previous looper first (XmrLocalNode.java:102-106).
   - Listeners: the account listener (:1187) and the local-node listener (:1229) are still registered only under `!isInitialized`, and the patch does not touch them.
   - Connection objects: the old `MoneroRpcConnection` and `MoneroDaemonRpc` are only dropped references. `setConnection` builds a new `MoneroDaemonRpc` (:522), and `keyImagePoller.setMonerod` re-points the existing poller (:547). An HTTP RPC connection holds no socket or thread to leak.
   - Encrypted connection list: `setConnection` runs `removeConnection(uri)` before `addConnection` (:523-526), so `EncryptedConnectionList.addConnection` does not hit its duplicate check.
   - Shutdown: `shutDown()` (:238-244) is unchanged. `initializeConnections` still bails out on `isShutDownStarted` (:1213, :1361), and `setConnection` still bails out at :490 and :501.
2. **Identity comparisons.**
   - The identity checks `getConnection(uri) != expectedConnection` and `CHECKED_SETTINGS_KEY` (:508-511) apply only when `expectedConnection != null`. Only `connectToNode` passes one (:595), and it throws for fixed nodes (:594).
   - `setConnectionIfCurrent` and `removeCustomNode` are not reachable for fixed nodes, because switching is disabled and node editing is rejected.
   - The poll guard `connection != getConnection()` (:1496) and the `polledDaemon != monerod` guard (:1433, :1445) correctly discard a poll that was started against the old object. That is the intended behaviour.
   - In the wallet, `XmrWalletService.onConnectionChanged(connection, sourceWallet)` (XmrWalletService.java:2017) compares the notified object with `getConnection()`. Both are the new object. The comparisons that follow use `connectionConfigsEqual` / `equals` (HavenoUtils.java:645-649; MoneroRpcConnection.equals covers uri, credentials, proxy and sslVerify). An unchanged config therefore does not restart the wallet.
3. **Other paths that leave the connection null or stale.** Covered in F2-F4. None is introduced by this patch.
4. **Security.**
   - The credentials come from the same `config` values as on first initialisation.
   - `MoneroRpcConnection.toString()` masks the password (monero-java MoneroRpcConnection.java:626). The log line at :488 does not leak it.
   - TLS policy is re-applied by `applySslPolicy` in `setConnection` (:494).
   - The proxy is applied exactly as on first initialisation (:1342). Tor is already up when an account is reopened, so this is no weaker than startup. See F5 for the hardening gap shared with startup.

## Findings

### F1 - Info - The commit message overstates the password-change case
- **Location:** commit message; CoreAccountService.java:194-260.
- **Explanation:** `changePassword` never closes or reopens the account. It fires only `onPasswordChanged`, which XmrConnectionService does not handle. In-process re-initialisation happens through `openAccount` (:182): gRPC CloseAccount+OpenAccount, `backupAccount` (:345-379, which closes and reopens), and the daemon's interactive login (HavenoDaemonMain.java:238). The fix is still right. Only the stated trigger is wrong.
- **Suggested fix:** reword the commit message to "backup or close/open" (or check whether the client-side ChangePassword flow re-opens the account).

### F2 - Info - The patch also fixes a first-login case
- **Location:** :1188-1204, :1347.
- **Explanation:** a daemon can start with Tor ready before the account is unlocked (interactive or gRPC OpenAccount login). `onTorNodeReady` then runs `initialize()`, which sets `isInitialized = true`, but `setConnection` returns false because the account is closed (:490). Before the patch, the `onAccountOpened` re-run then skipped the fixed branch, and the node started with a null connection on its first login. The patch covers this case too.
- **Suggested fix:** none. Mention it in the commit message or the phase notes so it gets tested.

### F3 - Low - The service has no onAccountClosed handling, so stale state survives while the account is closed (not introduced by the patch)
- **Location:** :1188-1201 (only `onAccountOpened` is handled); :1400-1408; :1180-1184.
- **Explanation:**
  - After `closeAccount`, `monerodPoller` keeps running, and `keyImagePoller` keeps polling the old `monerod`.
  - The poll calls fail harmlessly. `getConnection()` throws in `checkAccountOpen` (:436). The exception is swallowed in `pollMonerod` (:1440) and `tryPollMonerod` (:1461), and it is thrown before `numConsecutiveErrors` is touched, so it cannot trigger a fallback.
  - The pollers are replaced on reopen.
  - Each `initialize()` also spawns a new 20s key-image first-poll thread.
- **Suggested fix (optional, separate patch):** add an `onAccountClosed` handler that calls `stopPolling()` and stops the key-image poller.

### F4 - Low - A short null window during re-initialisation (all node types, not introduced by the patch)
- **Location:** :1224-1226 (connections cleared) to :1370 (connection set).
- **Explanation:**
  - Between these two lines, `getConnection()` returns null because `connections` is empty while `currentConnectionUri` is still set.
  - A concurrent reader such as `XmrLocalNode.pollMonerod`, the wallet, or a gRPC call can briefly see null.
  - For a fixed node with `!wasMonerodSynced`, `setConnection` also runs a synchronous `tryPollMonerod` (:555). That poll does network I/O on the thread that holds `accountLock` and the listeners lock inside `openAccount`, which delays OpenAccount by up to one RPC timeout.
  - Both effects existed before the patch for nodes without a fixed connection.
- **Suggested fix (optional):** for the fixed branch, build the new connection list before clearing the old one, or reuse the existing fixed connection object when its config is unchanged. The latter also keeps its cached `LAST_INFO` and online/auth state, so `connectionsProperty` does not briefly show the node as unavailable until the next poll.

### F5 - Low - The fixed-node proxy is not fail-closed (hardening, same behaviour as at startup)
- **Location:** :1341-1342 (compare `probeConnection` at :583-585).
- **Explanation:** when `isProxyApplied(connection)` is true but `getProxyUri()` is null (no SOCKS5 proxy yet), the fixed connection is created with no proxy. A clearnet `--xmrNode` with Tor-for-XMR enabled would then be contacted directly. An onion node would just fail. On reopen Tor is already up, so this patch does not make it more likely. It is the same gap as at startup. `probeConnection` already throws "Tor is not ready" in the same situation.
- **Suggested fix:** in the fixed branch, if `isProxyApplied(connection) && getProxyUri() == null`, refuse to set the connection (log it and leave `initialConnection` null, or throw), as `probeConnection` does.

### F6 - Info - Fixed credentials are re-persisted on every reopen for API users (same behaviour as at startup)
- **Location:** :523-526, :301.
- **Explanation:** for `coreContext.isApiUser()`, `setConnection` → `addConnection(connection)` writes the fixed node, including `xmrNodeUsername`/`xmrNodePassword`, to `EncryptedConnectionList`. That list is encrypted with the account key, so this is acceptable. It now also happens after each reopen, which is the same as first initialisation.
- **Suggested fix:** none required.

## Test suggestion
On a node started with `--xmrNode`:
1. Run gRPC CloseAccount then OpenAccount. Check that `GetConnection` returns the fixed URI with credentials, that the main wallet opens, and that a single "monerod poller" is active (log cadence).
2. Run BackupAccount and repeat the checks.
3. Start the daemon with an encrypted account and log in through OpenAccount after Tor is ready (F2).
