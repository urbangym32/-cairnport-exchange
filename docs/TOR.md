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
- **Swaps** have no Tor code inside the swap programs. They use a separate Tor process over SOCKS, following eigenwallet's plan to split network code from wallet code. The in-app XMR seller listens on 127.0.0.1 behind an onion service on the app's Tor. The public Monero node pool, live exchange price feeds and the in-process Tor client (arti) are all off; the seller needs the operator's fixed price.
- **Isolation:** each destination host gets its own Tor circuits, through a per-host SOCKS login with Tor's default IsolateSOCKSAuth.
- **Redirects** never lead to this machine. In Tor mode they never lead to plain http unless the target is an onion. The exchange app's node client (monero-java) does not follow redirects at all.
- **Updates** download over Tor.

## Operator guide: coin nodes over Tor

Run each node as an onion service on the same machine as Tor, and give the app and the swap programs the `.onion` address. These are standard Tor settings; check them against your node version.

**Tor (`torrc`)**
```
SocksPort 127.0.0.1:9050
ControlPort 127.0.0.1:9051
CookieAuthentication 1
HiddenServiceDir /var/lib/tor/vey-node/
HiddenServicePort 18089 127.0.0.1:18089     # VEY restricted RPC
HiddenServiceDir /var/lib/tor/electrum/
HiddenServicePort 50001 127.0.0.1:50001     # Electrum (electrs)
```

**veylorahd / monerod:** route P2P and transactions through Tor, and serve RPC on loopback:
```
--proxy 127.0.0.1:9050 --tx-proxy tor,127.0.0.1:9050,16 --anonymous-inbound <node>.onion:18083,127.0.0.1:18083,16
--p2p-bind-ip 127.0.0.1 --no-igd --disable-dns-checkpoints --check-updates disabled
--rpc-restricted-bind-ip 127.0.0.1 --rpc-restricted-bind-port 18089
```
Give the exchange app the restricted port (`--xmrNode=http://<node>.onion:18089`). The app treats a restricted node as a normal remote node.

**bitcoind:** `proxy=127.0.0.1:9050`, `onlynet=onion`, `listen=1`, `bind=127.0.0.1`, `listenonion=1`, `torcontrol=127.0.0.1:9051`. Use `onlynet=onion` together with `onlynet=ipv4` only if you accept clearnet peers.

**electrs:** let it talk to bitcoind on 127.0.0.1, and publish its Electrum port as the onion above.

**Exchange app with an external Tor:** `--torControlPort=9051 --torControlCookieFile=/run/tor/control.authcookie --torControlUseSafeCookieAuth`. The app's onion keys (P2P, market API, in-app seller) stay in its data folder, so its addresses survive restarts.

**Release builds and the bundled Tor:** the exchange app bundles Tor through netlayer's `tor-binary` jars: Tor Browser 16.0.3, tor 0.4.9.17 (netlayer `bedaba080a`, tor-binary `c83cd02`, the same as upstream Haveno). Because jitpack.io cannot be used, Cairnport builds these jars itself:

- `TOR_BINARY=real scripts/build-jitpack-deps.sh <haveno>` runs `scripts/build-tor-binary.sh`. It downloads the Tor Expert Bundles from dist.torproject.org (falling back to archive.torproject.org), and uses a bundle only if (1) the release's `sha256sums-signed-build.txt` has a good detached signature from the pinned Tor Browser signing key `EF6E286DDA85EA2A4BA7DE684E2C6E8793298290` (a bad signature, or one made by a revoked or expired signing (sub)key, is refused; an expired old subkey that did not sign does not matter; the check is `scripts/lib/verify-tor-sig.sh`, shared with Portwallet's `swap/portwallet/fetch-tor.sh`), (2) the bundle's SHA-256 is in that list, and (3) it matches the hash that haveno-dex/tor-binary `c83cd02` pins. Each bundle's `tor/` folder is repacked into the layout netlayer reads, reproducibly: the same bundles give the same jar bytes with the same Python and liblzma versions (the xz encoder output is not promised to stay the same across liblzma releases). The build writes those versions to `TOR-BINARY-TOOLS.txt` beside `TOR-BINARY-SHA256SUMS`; keep them with the pinned hashes, and rebuild with the same versions when comparing.
- New jars need their hashes in Haveno's `gradle/verification-metadata.xml`, or Gradle rejects them. On the first build of a Tor version, run `scripts/build-tor-binary.sh --pin <haveno> <haveno>/.localnet/m2`. This adds each jar's SHA-256 as `also-trust` next to the placeholder hash. Then commit that change as a Haveno patch. Anyone can rebuild and compare the hashes.
- Without `TOR_BINARY=real`, the jars are **placeholders** with no Tor in them (`META-INF/CAIRNPORT-PLACEHOLDER.txt`). They are only for the localhost test network, which never starts Tor. Two checks keep them out of a release:
  - Haveno's `checkBundledTor` runs before `shadowJar`, `installDist`, `startScripts` and the distribution archives of the desktop app, daemon and seed node, and so also before the jpackage installers. It fails on placeholder jars unless the build is marked as a localhost test build with `-PcairnportTorPlaceholder=localhost-test` (or `CAIRNPORT_TOR_PLACEHOLDER=localhost-test`).
  - At run time, the app refuses to start its bundled Tor from placeholder jars. Such a build works only with `--useLocalhostForP2P` or an external Tor (`--torControlPort`).
- `tests/tor-binary/test-build-tor-binary.sh` checks the verification offline, with a throwaway signing key and fake bundles. It covers a tampered bundle, a bundle that differs from the pin, a list signed by another key, a clearsigned list, a list changed after signing, a bundle missing from the list, a missing key, a revoked signing subkey, an expired signing subkey, an expired key, an expired old subkey beside the current signing subkey (accepted), links in a bundle, a `./` path component in a bundle, a bundle without the program, a plain-http mirror, reproducibility and pinning. CI runs it and `swap/portwallet/test-fetch-tor.sh` in `.github/workflows/tor-checks.yml`.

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
| monero-java's proxied path and wallet-rpc `--proxy` do not use per-host isolation | They only talk to the user's own node. |
| The rendezvous-node binary ignores the mode | Cairnport does not ship it. |
