# REVIEW-T2: follow-up on the revised Tor patches (Haveno 0112, monero-java 0007, engine 0013, XMR 0005)

**Verdict: approve with fixes.** Both high findings (T1-1, T1-2) are fixed, and so are the redirect and metrics findings. Three problems remain before release: the new seller onion removal does nothing (T2-1), which also stops a crashed seller from restarting; one case can still run a POST twice (T2-2); and the seller handover has gaps (T2-3). I checked everything against the trees at HEAD and the netlayer jar Haveno uses (`tor-34265d119d`), not against the patch comments.

## T1 status

| Item | Status | Notes |
|---|---|---|
| T1-1 local node | **Fixed** | `XmrLocalNode.start(settings)` refuses in Tor mode. Every caller (prompt, `CoreApi`) goes through it. |
| T1-2 set_daemon | **Fixed** (see T2-4) | Uses `node_route` and refuses a switch that would change the route. Without `proxy`, `wallet2::set_daemon` keeps the global `--proxy`, so leaving it out is safe. CheckMoneroNode refuses too. Same in cps-xmr. |
| T1-3 seller lifecycle | **Partly** | A live seller from the other mode is now stopped. Onion removal does not work (T2-1). The p2p port is still not checked before re-publishing, and the old seller is not waited for (T2-3). |
| T1-4 market onion | **Partly** | Opt-in now, and the public listener is refused in Tor mode. Onion visitors still share the loopback bucket; this is documented, so acceptable as an opt-in risk. |
| T1-5 POST re-send | **Partly** | A timeout is no longer retried, and parse errors close the socket. A status line cut off partway is still retried (T2-2). |
| T1-6 redirects | **Fixed** | monero-java `disableRedirectHandling()` (both clients). HttpClientImpl has no redirects and `NO_PROXY` in Tor mode. `download()` allows only https or http-to-onion, and never loopback. The Rust policy refuses loopback, and no caller overrides it. Edge cases are in T2-6. |
| T1-7 isolation | **Partly** | Java `CairnportNet` sends an RFC 1929 login per destination host, encoded correctly (VER=1, ULEN, UNAME, PLEN, PASSWD; reply `01 00` checked). Rust and monero-java's proxied path still use no-auth. If the proxy picks no-auth, isolation is dropped silently (T2-5). |
| T1-8 DirectBind/RunningTor | **Not fixed** | `current()` is still null under DirectBind, so the user sees a misleading "Tor is not running yet". `TorNetworkNodeDirectBind.java:110` still binds all interfaces. |
| T1-9 late guard | **Not fixed** | The monero-java guard still defaults to allow-all. Low: most early paths fail closed through `CairnportNet`. |
| T1-10 same-uid fallback | **Accepted** | Documented in code (`monero-sys/src/lib.rs:452-457`). OK if same-user attackers are out of scope. |
| T1-11a IPv6 SOCKS | **Fixed** | |
| T1-11b LAN SOCKS | **Open** | Java `isSiteLocalAddress` also misses fc00::/7. Acceptable if documented. |
| T1-11c localhost | **Partly** | `cairnport_net::connect` uses 127.0.0.1, but reqwest and wallet-rpc still look up `localhost`. Low. |
| T1-11d metrics/rendezvous | **Partly** | Metrics binds 127.0.0.1 in Tor mode, and an invalid setting counts as Tor. Rendezvous node is unchanged: acceptable only if not shipped to users. |
| T1-11e DNS on bind input | **Open** | Low. |
| T1-11f http witness | **Open** | `CairnportTradeSafety.java:244`. Acceptable: test network only, and the exchange is HMAC-authenticated. |
| T1-11g Electrum case | **Fixed** | |

## New findings

**T2-1 (medium): onion removal does nothing, and a seller cannot be restarted in the same session.**
`TorNetworkNodeNetlayer.java:293` passes `getHiddenServiceDirectory(name)`, a filesystem path, to netlayer `Tor.unpublishHiddenService`. That method expects the service ID (it sends `DEL_ONION <id>`; checked in the jar bytecode). Tor rejects the path, the `catch (Throwable)` only logs it, and the onion stays up.
*Scenarios:*
(1) After `stopXmrSeller`, the persistent onion still forwards to the freed `127.0.0.1:p2pPort`, so T1-3b is still open.
(2) After a seller crash, or a second XMR route in the same session, `publishSellerOnion` adds the same key again. Tor answers `550 Onion address collision`, and `routeStep` retries every 30 s until the app restarts.
*Fix:* store the hostname that `publishHiddenService` returns and unpublish by that hostname. Unpublish before every re-publish. Add a publish/unpublish/publish test against a real Tor.

**T2-2 (medium): a POST can still run twice.**
`CairnportHttp.java:201-209, 107-110`. When at least one status-line byte has arrived and the connection then closes, `readLine(true)` throws a plain IOException. That is wrapped as `StaleConnection`, and `send()` sends the request again on a reused connection. The server answered, so it ran the request. The digest loop in `CairnportXmrRpc` then authenticates again and runs `create_address`/`store` a second time.
Also, for a wallet reached over an onion, EOF with zero bytes can follow a request that ran: a circuit that drops looks the same.
*Fix:* retry only when no response byte has arrived. Better, check that an idle connection is alive before writing, and never re-send a POST once the write succeeded. Close the socket when the retry itself fails.

**T2-3 (low-medium): seller handover.**
`CairnportSwapUserService.java:464, 470-474, 506-511`.
(a) Adoption re-publishes to `p2pPort` without `ownsPort(pid, p2pPort)`. `swap-asb` only warns when `listen_on` fails, so a seller that lost the port race is adopted while the onion forwards to whoever holds the port.
(b) The old seller gets SIGTERM via `destroy()`, and the new one starts immediately on the same data directory, wallet and DB. The two overlap, or the new one fails on locks.
(c) The onion is published before `pb.start()`. If the start fails, the onion stays up pointing at an unused port.
*Fix:* check the p2p port. Wait on `onExit()` with a timeout, then `destroyForcibly()`. Publish after a successful start, or unpublish on failure. Make `listen_on` failure fatal in Tor mode.

**T2-4 (low): `Wallets::change_monero_node` saves the node before `set_daemon` can refuse it.**
`monero-wallet/src/wallets.rs:251-253` (both engines). After a refused switch, `self.daemon` still points at the new node. Scratch wallets, `VeyDaemonRpc` and `hash_checked_daemon` then use a different node from the main wallet until restart. This does not leak (`node_route` is re-checked everywhere), but the two views can disagree.
*Fix:* call `set_daemon` first, and update `self.daemon` only when it succeeds.

**T2-5 (low, privacy): isolation silently drops to none.**
`CairnportNet.java:198-212`: no warning when the proxy chooses no-auth. Rust (`cairnport-net/src/lib.rs:170`, `socks5h://`) sends no login.
*Fix:* warn once when no-auth is chosen. In Rust, add the same per-host login.

**T2-6 (info): redirect edge cases.**
- `reqwest_builder_no_system_proxy` in clearnet mode skips the redirect policy (`lib.rs:253`). Current callers set `Policy::none()` themselves, but a new caller would not. Apply the policy in both branches.
- `VeyDaemonRpc` and CheckMoneroNode follow redirects; `node_route` checks only the first host. Use `Policy::none()` for node clients.
- In clearnet mode the text-only loopback check misses `localhost.`, `0.0.0.0` and names that resolve to 127/8. Both `download()` and the Rust policy will follow a redirect there.
- HttpClientImpl still follows redirects in clearnet mode, so a redirect to an onion name is looked up through local DNS.

**Checked and OK:** SOCKS5 greeting and reply parsing; the 255-byte username cap; the IPv6 bracketing; the refusal of the public node pool and price feeds in Tor mode; the `CAIRNPORT_LISTEN`/`EXTERNAL_ADDRESS` checks; XMR 0005 transport; the market API serves public data only and trusts no loopback caller.
