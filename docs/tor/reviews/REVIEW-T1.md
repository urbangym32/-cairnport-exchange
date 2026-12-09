# REVIEW-T1: Tor-by-default patches (Haveno 0112, monero-java 0007, engine 0013, XMR 0005)

**Verdict: approve with fixes.** The core design holds up. CairnportNet, CairnportHttp and cairnport-net send hostnames to Tor unresolved (ATYP 3 / socks5h), check loopback from the text alone and fail closed when Tor is missing or the setting is invalid. The patches look like they compile against their trees (method names and trait signatures match, and the `cairnport-swap` binary was built from this tree). But two paths still leave the machine outside Tor in Tor mode (T1-1, T1-2), and several smaller gaps need fixing before release.

---

**T1-1 (high): a local VEY/Monero node started by Haveno runs on clearnet.**
`core/src/main/java/haveno/core/api/XmrLocalNode.java:77-90, 233-284` (not touched by 0112). `XmrLocalNode.start()` (UI prompt, `CoreApi.startXmrNode`, `XmrConnectionService.startLocalNode`) launches monerod with only `--no-igd --hide-my-port --p2p-bind-ip 127.0.0.1`. It has no `--proxy`/`--tx-proxy`, and it gets `--bootstrap-daemon-address` from settings plus any user startup flags.
*Scenario:* in Tor mode a user clicks "start local node". monerod looks up seed nodes and checkpoints over local DNS, opens P2P connections straight to clearnet peers, and contacts a remote bootstrap daemon directly. Both the IP and the fact that it runs VEY are exposed. Haveno treats the node as "loopback", so none of the new guards fire.
*Fix:* in Tor mode either refuse to start the local node, or force `--proxy <socks>`, `--tx-proxy tor,...`, `--disable-dns-checkpoints`, `--enable-dns-blocklist` off, `--check-updates=disabled` and a DNS-free setup (exclusive onion peers). Refuse a bootstrap address that isn't onion or loopback, and refuse user flags that override these.

**T1-2 (high): Rust `change_monero_node` / `set_daemon` skips node_route and the proxy.**
`monero-sys/src/lib.rs:892-899` and `monero-wallet/src/wallets.rs:251-254`, reached from `swap/src/cli/api.rs:422-456` (Tauri `change_monero_node`). wallet-rpc gets `--proxy` only at spawn, and only if the *first* daemon was not loopback. `set_daemon` passes no `proxy` and never calls `node_route`.
*Scenario:* the wallet starts against `127.0.0.1` (no `--proxy`), then the user switches to `node.example.com:18081`. wallet-rpc looks the name up over local DNS and connects directly. Or the wallet starts with an onion node (with proxy) and the user switches to a clearnet http node, which then runs over a Tor exit with plaintext, against goal 2. `daemon_call` and `hash_checked_daemon` would refuse the new node, but wallet-rpc has already connected. `CheckMoneroNodeArgs` (`swap/src/cli/api/request.rs:1844`) also probes a clearnet node through an exit without `node_route`.
*Fix:* call `cairnport_net::node_route` in `set_daemon`/`change_monero_node`, pass `"proxy"` in the `set_daemon` params, and respawn wallet-rpc when the proxy need changes (as monero-java does with its startupProxyUri check). Apply `node_route` in CheckMoneroNode too.

**T1-3 (medium): seller lifecycle when switching modes; onion services that outlive their target.**
`CairnportSwapUserService.java:459-505, 557`.
(a) A seller started in clearnet mode (`p2pPort==0`) is not adopted in Tor mode, but it is not stopped either. A second seller starts on the same data dir while the old one keeps listening on its non-loopback listen address and dialling directly. That breaks goals 1 and 4, and the two processes fight over the wallet and DB.
(b) `stopXmrSeller` never removes the `cairnport-xmr-seller` onion, and adoption re-publishes it to `info.p2pPort` without checking that the seller owns that port (`ownsPort` checks only the RPC port). Once the port is free, any local process that later binds `127.0.0.1:p2pPort` (wallet-rpc and other tools pick random loopback ports) becomes reachable to anyone who knows the persistent onion.
*Fix:* stop any live old seller (pid and start-time checked) before starting a new one. Remove the onion service in `stopXmrSeller`, and check `ownsPort(pid, p2pPort)` before re-publishing.

**T1-4 (medium): market-data API is published as an onion by default, with one shared rate bucket.**
`CairnportMarketDataApi.java:145, 164-187, 216, 512`. In Tor mode `cairnport.marketApiOnion` now defaults to true, so an API that was loopback-only before this patch becomes reachable from anywhere through Tor without the operator opting in. Every onion visitor arrives from 127.0.0.1, so they share one bucket with the operator's own local consumers.
*Scenario:* one anonymous client sending 60 requests a minute locks out the operator's local dashboards and bots.
*Fix:* default the onion to off (explicit opt-in). Serve the onion from a separate loopback listener with its own limiter, and keep the operator's loopback listener separate from it.

**T1-5 (medium): CairnportHttp re-sends non-idempotent POSTs.**
`CairnportHttp.java:103-112, 183-196`. `StaleConnection` wraps *every* IOException raised after the request was written, including `SocketTimeoutException` while waiting for the status line. On a kept-alive connection (`CairnportXmrRpc`) the POST is then sent again on a new connection. The digest 401 loop re-authenticates, so the request runs twice: for example `create_address` and `store` in `CairnportPaymentWatcher:871-872, 947`. The worst-case wait also doubles. java.net.http did not retry POST by default, so this is a regression.
*Fix:* retry only on EOF or connection reset with zero response bytes read, and never after a timeout. Also close the socket on any exception in body parsing. Today a `NumberFormatException` from a bad `Content-Length` or chunk size (lines 205, 211, 283, 306) escapes as a RuntimeException and leaves the connection out of sync.

**T1-6 (low-medium): redirects bypass the route guards.**
- monero-java 0007 `MoneroRpcConnection.request()` checks only the original URI. The HttpClient5 client from `HttpClients.custom()` (line 670) follows 30x/307/308 redirects. A loopback endpoint, such as a local load balancer or a compromised local service, can redirect to `http://remote/` and the request goes direct with local DNS.
- `HttpClientImpl.requestWithoutProxy` uses HttpURLConnection, which follows redirects by default.
- `CairnportHttp.download` (line 123) says "https only after the first hop" but allows http→http and redirects to loopback.
- The Rust `reqwest_builder` clients (`VeyDaemonRpc`, `warn_if_outdated`, mempool) keep reqwest's default redirect policy. A redirect to `127.0.0.1:<port>` goes direct and becomes SSRF into local wallet-rpc or seller RPC.

*Fix:* call `disableRedirectHandling()` in monero-java and `setInstanceFollowRedirects(false)` in HttpClientImpl. In `download()`, require https on every hop and refuse loopback targets. On the Rust side use `Policy::none()` or a policy that refuses a loopback target when the origin was not loopback.

**T1-7 (low-medium, privacy): no stream isolation.**
`CairnportNet.java:179` and `cairnport-net/src/lib.rs:333` use SOCKS no-auth. `XmrConnectionService:201` keeps only the proxy's address and drops the per-stream credentials that `TorNetworkNodeNetlayer.getSocksProxy()` sets for isolation. As a result the witness, Bitcoin node, update download, Electrum, mempool.space and swap-peer connections share circuits, so an exit or a guard-side observer can link them.
*Fix:* send an RFC 1929 username/password per purpose or destination. Tor's `IsolateSOCKSAuth` is on by default.

**T1-8 (low): external-Tor (DirectBind/RunningTor) setups.**
`TorNetworkNodeNetlayer.current()` is null under `TorNetworkNodeDirectBind`, so in Tor mode `publishSellerOnion` always throws: the swap never starts and the market onion loops on warnings for 50 minutes. With RunningTor on another host, `publishHiddenService(..., localPort)` forwards to *that* host's 127.0.0.1. Separately, the DirectBind P2P listener `new ServerSocket(servicePort)` (`TorNetworkNodeDirectBind.java:110`) binds all interfaces in Tor mode (this predates the patch, but goal 4 applies to it).
*Fix:* support or explicitly refuse these setups with a clear message, and bind 127.0.0.1.

**T1-9 (low): guard and SOCKS supplier are installed late.**
`MoneroRpcConnection.directRequestGuard` defaults to null (allow everything) and is only set in the `XmrConnectionService` constructor. Any monero-java request made earlier, or in an app that never builds that service, goes direct.
*Fix:* default-deny in monero-java (or set the guard in `Config` next to `CairnportNet.setMode`).

**T1-10 (low): weaker wallet-rpc ownership check in 0013.**
`monero-sys/src/lib.rs:432-552`. When `/proc/<pid>/fd` cannot be read, the new code accepts any listener on the port owned by the same uid. A same-user process that wins the `free_port()` race receives the RPC login. This is acceptable only if same-uid attackers are out of scope; if so, document that.

**T1-11 (low/info): edge cases.**
- (a) `CAIRNPORT_TOR_SOCKS` is built with `getHostAddress()` without brackets, so an IPv6 SOCKS address fails to parse in Rust (fails closed).
- (b) Both sides accept a SOCKS port on the LAN (RFC 1918 / fc00::/7), which sends onion names in plaintext over the LAN.
- (c) Rust treats `localhost` as `Direct` and resolves it through getaddrinfo (Java uses `getLoopbackAddress()`). Prefer literal 127.0.0.1/::1.
- (d) The ASB metrics server binds `0.0.0.0` (`swap/src/asb/metrics.rs:34`), and `libp2p-rendezvous-node` (DNS transport, all interfaces) ignores `CAIRNPORT_NETWORK`. Refuse these in Tor mode.
- (e) The `--rpc-bind-host` check (`swap-asb/src/command.rs:458`) and `Config.java:1075` call `to_socket_addrs`/`InetAddress.getByName` on user input, which is a local DNS lookup.
- (f) The http rollback witness is still allowed to remote hosts when `looseningAllowed()` (test network) in Tor mode.
- (g) Electrum: `electrum_route` lowercases the scheme but electrum-client matches `ssl://` case-sensitively, so `SSL://` is classified as ssl yet connected as tcp. It currently fails at Tor, but the two parsers should agree.

**Checked and found OK:**
- SOCKS5 reply parsing in Java and Rust (ATYP 1/3/4, rep checked after draining the address).
- Text-only loopback checks, including `127.0.0.1.nip.io`, `::ffff:127.0.0.1` (goes to Tor, so fails closed) and bracketed IPv6.
- TLS in CairnportHttp: default trust store, HTTPS endpoint identification, SNI.
- Header CRLF checks, and the 32 MiB / 64 KiB limits.
- Electrum through `Socks5Config` (domain sent to Tor, `validate_domain` kept).
- monero-rpc-pool, arti and price feeds are disabled in Tor mode.
- The libp2p transport has no DNS or websocket layer, and listen/external addresses are checked.
- `HttpClientImpl`'s proxied path uses `FakeDnsResolver` with `resolveAddrLocally=false`.
- XMR 0005 `CairnportDaemonTransport` matches the `HttpTransport` trait, enforces `node_route`, disables redirects and enforces the size limit. With no limit (`None`) it reads unbounded, the same as simple-request did.
