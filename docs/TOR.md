# Cairnport over Tor

Cairnport now sends all of its traffic over Tor by default, the same way eigenwallet does. Clearnet is still possible, but only when the operator or user picks it on purpose. In Tor mode nothing leaks: a connection that cannot go through Tor is refused instead of falling back to a direct one.

## The switch

| Program | Tor (default) | Clearnet (explicit) |
|---|---|---|
| Exchange app (desktop, daemon, seed node) | `--cairnportNetwork=tor` or nothing | `--cairnportNetwork=clearnet` |
| Swap programs (`cairnport-swap`, `cairnport-swap-seller`, XMR variants) | `CAIRNPORT_NETWORK=tor` (or unset) plus `CAIRNPORT_TOR_SOCKS=127.0.0.1:9050` | `CAIRNPORT_NETWORK=clearnet` |

A wrong value (for example `torr`) stops the program with a message. In Tor mode, the swap programs refuse to start without `CAIRNPORT_TOR_SOCKS`. The exchange app starts them itself and passes its own Tor.

## What Tor mode does

- **Every connection:** this machine (127.0.0.0/8, ::1, `localhost`) is reached directly. Everything else goes through Tor's SOCKS port, and Tor resolves the host name, so no DNS lookup happens on this machine. If Tor is not ready, the connection fails.
- **Coin nodes** (VEY and Monero daemons, Bitcoin RPC, Electrum `tcp://`, the rollback witness over http) must be on this machine or at an **.onion** address. A plain connection through a Tor exit could be read and changed by the exit, so a clearnet node is refused. Electrum over `ssl://` may go through an exit, because TLS protects it.
- **Exchange P2P** uses onion addresses only. The production seed list must contain onion addresses.
- **Local node:** in Tor mode the app does not start a local VEY or Monero node itself, because that node would make its own clearnet connections. Run the node yourself with the settings below.
- **Market-data API** listens on 127.0.0.1. Add `-Dcairnport.marketApiOnion=true` to publish it as an onion service. Onion visitors have a listener of their own, served a few at a time in arrival order; Tor limits each visitor circuit to 8 streams and asks for proof of work under load (review R-6, see CRYPTO-PAYMENTS-STAGE5.md).
- **Swaps** have no Tor code inside the swap programs. They use a separate Tor process over SOCKS, following eigenwallet's plan to split network code from wallet code. The in-app XMR seller listens on 127.0.0.1 behind an onion service on **a Tor process of its own** (its own data folder `<tor dir>-cairnport-xmr-seller`, so its own guards and circuits), and makes its own connections through that Tor too. Uptime, congestion or guard-discovery tests on the seller onion therefore cannot link it to the trading onion (second sweep TOR-4). This needs the bundled Tor; a build without it refuses to start the seller unless `-Dcairnport.swapSellerSharedTor=true` is given, which puts the seller onion on the app's Tor and makes the two linkable. The public Monero node pool, live exchange price feeds and the in-process Tor client (arti) are all off; the seller needs the operator's fixed price.
- **Isolation:** each destination host gets its own Tor circuits, through a per-host SOCKS login with Tor's default IsolateSOCKSAuth. Each wallet (the main wallet and every trade wallet, one monero-wallet-rpc each) also has its own circuit to the node: `--xmrStreamIsolation` is on by default, with a SOCKS login made from a random per-run salt and the wallet name (second sweep TOR-5). A shared or operator onion node therefore cannot see a user's wallets as one client. `--xmrStreamIsolation=false` turns it off.
- **Tor process guard:** the app watches the Tor process behind the SOCKS port it gives to wallet-rpc and the swap programs. If Tor exits, or (on Linux) the listener on that port is no longer Tor's, the app at once holds the port itself (bundled Tor only), stops every wallet-rpc process and swap program, refuses to start new ones, and asks for a restart. Before each wallet-rpc or swap program starts, it checks that Tor still owns the port. Another local account can therefore not take the port over and answer as the node (second sweep TOR-6). Swaps resume from their saved state after the restart.
- **Tor version:** every ten minutes the app asks its Tor what the network consensus says about its version (`GETINFO status/version/current`). An `old` or `unrecommended` Tor gets a warning only, because the Tor network marks versions unrecommended with routine point releases (review R6). Once this computer has seen its Tor `obsolete` for 30 days (the first-seen date is kept on disk), no new offer, trade or swap starts until the app is updated (second sweep TOR-3). Trades already running continue.
- **Links:** in Tor mode every link to a web page (block explorer, help pages) asks first, every time, and offers to copy the link instead; the answer is never remembered. The system browser is not Tor, unless it is Tor Browser (second sweep TOR-12).
- **Trading onion rotation:** the trading onion is published in every offer, so it is a public pseudonym. Once it is older than 30 days, the app makes a new one at the next start, but only when nothing can still need the old one: no open offer, trade or dispute, and no trade or dispute activity in the last 7 days. Dispute agents and seed nodes never rotate. `-Dcairnport.tradingOnionRotationDays=N` changes the age, `0` turns it off. Offer dates are whole minutes, so peers cannot read a maker's clock to the millisecond (second sweep TOR-7).
- **API onion** (`--apiHiddenService=true`, off by default) requires Tor client authorization: the app creates an x25519 client key once and writes `<onion>.auth_private` next to the API onion key (`<tor dir>/hiddenservice/api/`). Copy that file into the `ClientOnionAuthDir` of each client's Tor; without it nobody can reach the onion. The API onion also limits each circuit to 4 streams and asks for proof of work under load, and it has its own loopback listener: password failures over the onion never lock out local tools (second sweep TOR-8). Keep the `.auth_private` file as secret as the API password.
- **Redirects** never lead to this machine. In Tor mode they never lead to plain http unless the target is an onion. The exchange app's node client (monero-java) does not follow redirects at all.
- **Updates** download over Tor.

## Operator guide: coin nodes over Tor

Run each node as an onion service on the same machine as Tor, and give the app and the swap programs the `.onion` address. These are standard Tor settings; check them against your node version.

Use Tor from the Tor Project's own Debian repository (deb.torproject.org) with unattended-upgrades, so Tor security releases arrive within a day, and subscribe to tor-announce. Check the running version against the network now and then: `GETINFO status/version/current` on the control port must say `recommended` (or `new`).

**Tor (`torrc`)**
```
SocksPort 127.0.0.1:9050                    # never 0.0.0.0: only this machine may use the SOCKS port
ControlPort 127.0.0.1:9051
CookieAuthentication 1
# VEY restricted RPC, for wallets (the address you give users)
HiddenServiceDir /var/lib/tor/vey-rpc/
HiddenServicePort 18089 127.0.0.1:18089
# VEY P2P, for other nodes only: a separate onion, so P2P peers cannot link the node to its public RPC onion
HiddenServiceDir /var/lib/tor/vey-p2p/
HiddenServicePort 18083 127.0.0.1:18083
HiddenServiceDir /var/lib/tor/electrum/
HiddenServicePort 50001 127.0.0.1:50001     # Electrum (electrs)
```
Monero's own documentation requires the RPC onion and the P2P onion to be separate (second sweep TOR-11).

**veylorahd / monerod:** route P2P and transactions through Tor, accept inbound P2P on the P2P onion, and serve RPC on loopback:
```
--proxy 127.0.0.1:9050 --tx-proxy tor,127.0.0.1:9050,16
--anonymous-inbound <vey-p2p onion>.onion:18083,127.0.0.1:18083,16
--p2p-bind-ip 127.0.0.1 --no-igd --disable-dns-checkpoints --check-updates disabled
--rpc-restricted-bind-ip 127.0.0.1 --rpc-restricted-bind-port 18089
--rpc-access-control-origins http://<vey-rpc onion>.onion:18089
```
Give the exchange app the restricted port on the RPC onion (`--xmrNode=http://<vey-rpc onion>.onion:18089`). The app treats a restricted node as a normal remote node. Never publish the P2P onion as a node address for wallets.

**`--rpc-access-control-origins` is required for an onion node** (gap G-HOST). Since Veylorah abf6a47 (part of the 56207ef base), an RPC server that listens on loopback only answers 403 to any request whose `Host` header names something other than `localhost` or a loopback address, unless that host is in `--rpc-access-control-origins`. This stops a web page in a browser on the node's machine from reaching the RPC under another site's name. Tor hands a client's request to 127.0.0.1 unchanged, so the `Host` header is the onion name: wallet-rpc sends `<onion>.onion`, the exchange app (monero-java) and Portwallet's swap engine send `<onion>.onion:18089`. Without the option the node refuses every wallet that reaches it over its onion. Only the host name is compared (any port matches); list exactly your own RPC onion, never `*`. The option also allows that origin for browser cross-origin requests, which an onion name nobody else serves does not open to anyone. Requests to `127.0.0.1` or `localhost` and requests without a `Host` header are not affected. Tested on a private node (`tests/vey-node/rpc_onion_host.py`): the onion host is refused without the option and accepted with it, on the restricted and the full RPC port; another onion is still refused.

Cairnport's own VEY nodes also (second sweep N-1, N-6, N-12; details in `VEY-CHECKPOINTS.md` and `MAINNET-NETWORK-PLAN.md`):
- keep `--add-priority-node <other operator node>` links to the operator's other VEY nodes, at other providers, so a seed or route hijack cannot cut them off from each other;
- enforce signed checkpoints (the signer keys are compiled in; the latest file is `signed_checkpoints.txt` in the data folder, pushed with `scripts/vey-checkpoints/vey_checkpoints.py push`) and keep the deep-reorg limit on (`--max-reorg-depth`, default 30);
- start with onion seeds when run with `--tx-proxy tor`: VEY's own onion seeds are compiled in once they exist (`src/cairnport_vey_network.h`, `mainnet_tor_seeds`). Until then, give the node at least two operator onion peers with `--add-peer <onion>:18083` (or `--add-priority-node`), or it has no anonymity-zone peers at start and holds its own transactions until it learns some. Check this on a private network before mainnet: a deposit or payout sent from a node that has no onion peers must still reach the network.

**bitcoind** (payment watcher, Electrum server): do not use `onlynet=onion` alone. Onion addresses cost nothing, so an attacker can fill an onion-only node's address table and eclipse it (hide the buyer's payment or the seller's redeem). Make the node a bridge between networks and link it to your other nodes:
```
onlynet=onion
onlynet=ipv4
onion=127.0.0.1:9050          # onion peers through Tor; clearnet peers directly (no global proxy=)
listen=1
bind=127.0.0.1
listenonion=1
torcontrol=127.0.0.1:9051
addnode=<your other bitcoind>.onion
```
A global `proxy=` would send clearnet peers through Tor exits, which lets exits choose the node's view of the network (Biryukov and Pustogarov); `onion=` uses Tor for onion peers only.

**electrs:** let it talk to bitcoind on 127.0.0.1, and publish its Electrum port as the onion above.

**Exchange app with an external Tor:** `--torControlPort=9051 --torControlCookieFile=/run/tor/control.authcookie --torControlUseSafeCookieAuth`. The app's onion keys (P2P, market API, in-app seller) stay in its data folder, so its addresses survive restarts. Operator nodes (seed nodes, arbitrators, the market-data API) should run this way, on the system Tor from deb.torproject.org (above), not on the bundled Tor, which only changes with a new release (second sweep TOR-3).

**Tor watchdog for operator servers:** a Tor can stay `active` for days and build no more circuits (the price nodes' Tor on 19 December 2026, the arbitrator server's on 23 December). systemd does not notice. `deploy/tor-watchdog` checks through each Cairnport Tor every 5 minutes, restarts one that is stuck, and restarts the exchange services whose onions were registered in the old Tor process: the app publishes its onions once, at start, and does not publish them again when a system Tor comes back (the R4-4 guard only re-attaches wallets and swaps). A package update that restarts Tor has the same effect.

**Vanguards for long-lived operator onions** (second sweep N-8): seed nodes, arbitrators, the market-data API and the Electrum servers keep the same onion for years, which is what guard-discovery attacks need. Tor's built-in vanguards-lite is not enough for them. Run the full vanguards add-on (Debian package `vanguards`) against each of these Tors:
```
apt install vanguards
vanguards --control_ip 127.0.0.1 --control_port 9051 --state /var/lib/tor/vanguards.state
```
(as a systemd service next to `tor`, restarted with it). The Electrum container does this already (`deploy/electrum`). Also run arbitrators and seed nodes on hosts not linked to the operator's identity, and watch Tor's log for frequent guard changes.

**Market-data API onion:** run it (`-Dcairnport.marketApiOnion=true`) on its own host and Tor, never next to an arbitrator or seed node: a flood on the public API onion is otherwise a flood on that node's Tor (second sweep TOR-4). The app publishes it only with Tor's proof-of-work defence; a Tor without it (older than 0.4.9.2) leaves the onion down instead of publishing it unprotected (second sweep TOR-14).

**Monero (XMR) builds:** in Tor mode only onion nodes and nodes on this machine are used. The XMR mainnet defaults include two well-known onion nodes; the best choice is still your own node on this machine or its onion. Do not switch the whole app to clearnet mode to reach a node: that shows your IP address to every node and peer (second sweep TOR-14).

## Tails, Whonix, Qubes and mobile

(second sweep TOR-9)

- **Tails:** use the `scripts/install_tails` folder from the release source you downloaded and verified; the installer copies its helper files from that folder and fetches nothing from a live branch. Tails' onion-grater lets the app publish its trading onion (port 9999) and, only with `-Dcairnport.swapSellerSharedTor=true`, the in-app XMR seller's onion (port 9939); on Tails the seller cannot have a Tor of its own, so it is then linkable to the trading onion. The app's own Tor cannot connect on Tails (Tails blocks it), which fails closed.
- **Whonix / Qubes-Whonix:** use the Whonix Gateway's Tor (`--torControlPort` with the gateway's control port filter), not the bundled Tor: the bundled Tor inside a Whonix Workstation is Tor over Tor, which Whonix advises against. Take the scripts in `scripts/install_whonix_qubes` from the verified release source and give them Cairnport's release URL and signing key. A SOCKS port on the gateway is on the local network; the app accepts it, but onion names then cross that link in plain text (see the open items).
- **Portwallet** on Tails or Whonix: its "own Tor" check accepts only a SOCKS port whose owner it can see, which the system Tor of Tails or a Whonix Gateway is not; the built-in Tor is blocked on Tails and is Tor over Tor on Whonix. Until Portwallet has a gateway setting, do not run it there with Tor turned off.
- **Portwallet bridges** (review L-7/L-8): use only the built-in bridges or bridge lines from bridges.torproject.org (or the Tor Project's e-mail and Telegram bridge bots). Anyone who gives you bridge lines runs your first Tor hop: they see your IP address and when you are online, and can try to match your traffic. Settings says so next to the field. Release builds refuse pasted bridges with loopback, private (RFC 1918, CGNAT, link-local, ULA) or other non-public addresses. Built-in bridge lines from the bundle's `pt_config.json` that do not parse are logged as a warning instead of vanishing, and CI parses the shipped `pt_config.json` of every platform and fails unless each transport keeps at least one line.
- **Mobile:** there is no Cairnport mobile app. The only remote path is the gRPC API onion with client authorization (above).

**Release builds and the bundled Tor:** the exchange app bundles Tor through netlayer's `tor-binary` jars: Tor Browser 16.0.4, tor 0.4.9.18 (netlayer `763c3ea`, tor-binary `cdf6e6b`, the same as upstream Haveno). Because jitpack.io cannot be used, Cairnport builds these jars itself:

- `TOR_BINARY=real scripts/build-jitpack-deps.sh <haveno>` runs `scripts/build-tor-binary.sh`. It downloads the Tor Expert Bundles from dist.torproject.org (falling back to archive.torproject.org), and uses a bundle only if (1) the release's `sha256sums-signed-build.txt` has a good detached signature from the pinned Tor Browser signing key `EF6E286DDA85EA2A4BA7DE684E2C6E8793298290` (a bad signature, or one made by a revoked or expired signing (sub)key, is refused; an expired old subkey that did not sign does not matter; the check is `scripts/lib/verify-tor-sig.sh`, shared with Portwallet's `swap/portwallet/fetch-tor.sh`), (2) the bundle's SHA-256 is in that list, and (3) it matches the hash that haveno-dex/tor-binary `c83cd02` pins. Each bundle's `tor/` folder is repacked into the layout netlayer reads, reproducibly: the same bundles give the same jar bytes with the same Python and liblzma versions (the xz encoder output is not promised to stay the same across liblzma releases). The build writes those versions to `TOR-BINARY-TOOLS.txt` beside `TOR-BINARY-SHA256SUMS`; keep them with the pinned hashes, and rebuild with the same versions when comparing.
- New jars need their hashes in Haveno's `gradle/verification-metadata.xml`, or Gradle rejects them. On the first build of a Tor version, run `scripts/build-tor-binary.sh --pin <haveno> <haveno>/.localnet/m2`. This adds each jar's SHA-256 as `also-trust` next to the placeholder hash. Then commit that change as a Haveno patch. Anyone can rebuild and compare the hashes.
- Without `TOR_BINARY=real`, the jars are **placeholders** with no Tor in them (`META-INF/CAIRNPORT-PLACEHOLDER.txt`). They are only for the localhost test network, which never starts Tor. Two checks keep them out of a release:
  - Haveno's `checkBundledTor` runs before `shadowJar`, `installDist`, `startScripts` and the distribution archives of the desktop app, daemon and seed node, and so also before the jpackage installers. It fails on placeholder jars unless the build is marked as a localhost test build with `-PcairnportTorPlaceholder=localhost-test` (or `CAIRNPORT_TOR_PLACEHOLDER=localhost-test`).
  - At run time, the app refuses to start its bundled Tor from placeholder jars. Such a build works only with `--useLocalhostForP2P` or an external Tor (`--torControlPort`).
- `tests/tor-binary/test-build-tor-binary.sh` checks the verification offline, with a throwaway signing key and fake bundles. It covers a tampered bundle, a bundle that differs from the pin, a list signed by another key, a clearsigned list, a list changed after signing, a bundle missing from the list, a missing key, a revoked signing subkey, an expired signing subkey, an expired key, an expired old subkey beside the current signing subkey (accepted), links in a bundle, a `./` path component in a bundle, a bundle without the program, a plain-http mirror, reproducibility and pinning. CI runs it and `swap/portwallet/test-fetch-tor.sh` in `.github/workflows/tor-checks.yml`.

## Tor updates (second sweep TOR-3)

Cairnport ships three copies of Tor, and none of them updates itself:

| Copy | Where it is pinned | How a Tor fix reaches users |
|---|---|---|
| Exchange app (traders, seed nodes, arbitrators) | Tor Browser bundles in `scripts/build-tor-binary.sh` (`TOR_DECLARED_VERSION`) | new jars, a Haveno patch with their hashes, and an app release |
| Portwallet | `TOR_VERSION` / `TOR_MIN_VERSION` in `.github/workflows/portwallet-installers.yml` | raise both, then a Portwallet release |
| Electrum servers' Tor | `TOR_MIN_VERSION` in `deploy/electrum/Dockerfile.tor` | rebuild the image (weekly, and after every Tor security release) |

- **Watch:** someone named in `KEY-CEREMONY.md` ("Who does what") subscribes to tor-announce and reads each Tor security release on the day it comes out.
- **Check:** `.github/workflows/tor-versions.yml` runs every Monday (and on changes to the pins). It compares every pin with the latest stable Tor Browser and tor releases and with the tor versions the directory authorities currently recommend, fails if any pin is behind, and opens an issue. `scripts/check-tor-versions.py --pins-only` prints the pins offline.
- **Deadline:** repin and release within 7 days of a Tor release that fixes a security problem rated high (or that the Tor Project calls urgent or emergency); within 30 days for others. A rendezvous or onion-service fix (like CVE-2026-77638) counts as high: it hits every trader-to-arbitrator and wallet-to-Electrum connection.
- **Operator nodes** (seed nodes, arbitrators, market API, Electrum) should use the system Tor from deb.torproject.org with unattended upgrades and run the app with `--torControlPort`, not the bundled Tor. Then a Tor fix reaches them the day it is packaged, without waiting for an app release. Restart Tor after each upgrade, and watch the Tor log for "This version of Tor ... is not recommended" (also visible with `GETINFO status/version/current` on the control port).
- **Linux i686:** Tor Browser 16 dropped 32-bit Linux, so that one exchange-app bundle stays on the 15.0 legacy line (15.0.26). It gets fixes only as long as the Tor Project maintains that line. Tell users of 32-bit Linux to run a system Tor with `--torControlPort`, or drop the i686 build.
- **Keeping Tor current:** the Tor versions workflow fails when a newer Tor Browser release or tor version is out than the pins. Raise the pins to upstream haveno-dex/tor-binary and netlayer (Haveno patch for `gradle/libs.versions.toml` and `verification-metadata.xml`), `scripts/build-tor-binary.sh`, `scripts/build-jitpack-deps.sh` and the Portwallet workflow's `TOR_VERSION`; CI checks the Tor Project's signatures. From Tor Browser 16 Snowflake runs through lyrebird (no separate snowflake-client); Portwallet reads `pt_config.json` for that.

## Test results (private Tor network, 8-9 Dec 2026)

All tests ran on a private Tor network built from three directory authorities, three relays and one client. Nothing touched the real Tor network or any live VEY server. The programs under test ran as user `cptest`, and a firewall rule counted every packet that user sent anywhere other than 127.0.0.0/8. That count must be 0, and it was 0 in every Tor-mode test.

| Test | Result |
|---|---|
| BTC to VEY swap, buyer and seller in Tor mode, seller as onion, nodes via onion | completed (xmr is redeemed), 0 packets |
| Same swap again after review fixes | completed, 0 packets |
| BTC to XMR swap (official Monero v0.18.4.6 regtest via onion) | completed, 0 packets |
| Final run on the exported patches (9 Dec, 01:00-01:20 UTC): BTC to VEY swap, BTC to XMR swap, 4 exchange nodes, market-data onion | all pass, 0 packets |
| Swap programs: no SOCKS port / invalid mode / clearnet daemon / plain Electrum to clearnet | all refused, 0 packets |
| 4 exchange nodes (seed, arbitrator, two traders) in Tor mode | P2P only via onions (3 connections each), wallets synced via onion VEY node, 0 packets |
| Wallet sees mined VEY through the onion node | pass |
| Clearnet node given in Tor mode | refused, no wallet started, 0 packets |
| `--cairnportNetwork=clearnet` | connects directly, as chosen |
| `--useLocalhostForP2P` in Tor mode | refused at start |
| Market-data API onion | serves `/api/v1/pairs` over Tor |
| Start a local node from the API in Tor mode | refused with an explanation |
| CairnportNet unit tests (modes, loopback, node rule, fail closed, SOCKS domain name + isolation login) | 6/6 pass |

**Bugs found and fixed along the way:**
- The seller's daemon height lookup used the loopback-only client. It made a DNS lookup of the node's onion name, and with a clearnet node it would have connected directly.
- An onion seller address was dropped by the dial filter.
- The Monero node pool started even with the user's own node.
- The wallet-rpc ownership check failed for every non-root user on Linux, so swaps could never start for a normal user.

**Reviews:** [REVIEW-T1](tor/reviews/REVIEW-T1.md) and [REVIEW-T2](tor/reviews/REVIEW-T2.md), written by independent reviewers who were given the code. Every high and medium finding is fixed. The table below lists what remains open and why it is accepted.

## Open items (accepted for now)

| Item | Why it is accepted |
|---|---|
| T1-8: with Haveno's DirectBind setup (no control port), extra onion services cannot be published | Use `--torControlPort` with an external Tor, or the built-in Tor. |
| T1-9: the monero-java guard is installed when the connection service starts | Nothing contacts a remote node earlier. |
| T1-10: if the wallet-rpc's sockets cannot be read, the swap programs accept a listener owned by the same user | Another program running as that user could already read the wallet files. |
| A SOCKS port on the local network is allowed | Needed for Whonix-style gateways. On a LAN, onion names cross the network in plain text. |
| monero-java's own daemon client (the connection checks and sync polling) uses one plain SOCKS login | It sees only public chain data and node health; each wallet-rpc process has its own circuit since second sweep TOR-5, so the node cannot link the wallets through a shared circuit. |
| Exchange P2P connections use the JDK SOCKS client without netlayer's per-stream login, so `--torStreamIsolation` has no effect for P2P | Each onion destination gets its own rendezvous circuit anyway. Do not rely on that flag. |
| The rendezvous-node binary ignores the mode | Cairnport does not ship it. |
