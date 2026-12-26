# Portwallet installers (Linux, Windows, macOS)

The workflow `.github/workflows/portwallet-installers.yml` builds every installer from pinned
sources. Run it from GitHub: **Actions > Portwallet installers > Run workflow** (or push a tag
`portwallet-vX.Y.Z`). It also runs on pull requests that change its inputs.

Only a **release build**, the push of a tag `portwallet-v*`, uses the protected `release`
environment (the signing secrets), signs, and gets GitHub attestations. Every other run (pull
requests, manual runs from any branch or tag) makes unsigned development installers: their
artifact names end in `-dev-unsigned` (`portwallet-<target>-dev-unsigned`,
`portwallet-release-dev-unsigned`). Do not publish those.

| Installer | Built on | File |
|---|---|---|
| Linux x86_64 | ubuntu-24.04 | `.deb`, `.AppImage` |
| Windows x86_64 | ubuntu-24.04 (cross build, as eigenwallet does) | `Portwallet_*_x64-setup.exe` |
| macOS Apple Silicon | macos-15 | `.dmg` |
| macOS Intel | macos-15-intel | `.dmg` |

Each build job uploads its installers with a `SHA256SUMS-<target>.txt`. A separate job,
**Checksums, signature and provenance**, then downloads them all and recomputes every SHA-256.
Each build job's list must name exactly the files of its artifact (no duplicate names, no paths,
nothing missing or extra), and two artifacts may not hold files of the same name. This is a
consistency check of what was uploaded: the files themselves still come from the build jobs. It
uploads `portwallet-release` with:

- every installer and one `SHA256SUMS.txt`;
- `SHA256SUMS.txt.asc` (GPG) and/or `SHA256SUMS.txt.minisig` (minisign) when a release key is
  configured (see below; release builds only);
- a GitHub **build provenance attestation** for each installer and for `SHA256SUMS.txt`
  (release builds only). Anyone can check that a file was built by this workflow from a release
  tag. Name the workflow and the tag; `--repo` alone would also accept a build from another
  workflow file of the repository:

  ```
  gh attestation verify Portwallet_5.1.0_amd64.deb --repo <owner>/<repo> \
    --signer-workflow <owner>/<repo>/.github/workflows/portwallet-installers.yml \
    --source-ref refs/tags/portwallet-v5.1.0
  ```

  An attestation proves *where* a file was built, not that the build was honest: it does not
  replace a signature with Cairnport's own key, and it does not protect against a compromised
  build (see "What attestation does not cover" below).

## What goes in, and how it is checked

1. **VEY wallet-rpc** (`veylorah-wallet-rpc`): Veylorah source at `481e659`, the FCMP++ mainnet
   release v0.19.0.0-fcmp24000 (the same source as the exchange's mainnet wallet binaries; the
   older testnet pin `56207ef` refuses VEY mainnet), plus
   every patch in `patches/veylorah-fcmp/` (0001-0018 today; applied without fuzz), built with Veylorah's own static
   "depends" system for each platform. Its SHA-256 is compiled into the app; the app refuses
   any other wallet-rpc on mainnet. After bundling, the workflow unpacks each installer and
   checks that the wallet-rpc inside still has that hash.
2. **Tor**: the Tor Project's Tor Expert Bundle (default Tor Browser 16.0.4, tor 0.4.9.x; an
   input of the workflow). The build fails for a version older than `TOR_MIN_VERSION` in the
   workflow: raise both whenever the Tor Project publishes a Tor security release, and make a new
   Portwallet release (the app has no updater, so an installed Portwallet keeps the Tor it
   shipped with). `swap/portwallet/fetch-tor.sh` accepts the bundle only if the Tor Project's
   checksum list carries a good detached signature from the Tor Browser signing key
   `EF6E 286D DA85 EA2A 4BA7 DE68 4E2C 6E87 9329 8290` made with a key that is neither revoked
   nor expired, and the bundle's SHA-256 is in that list. The bundle hashes are not pinned in
   the repository: they come from that signed list at build time (the build prints them, and
   `tor/VERSION.txt` in each installer records them). The signature check
   (`scripts/lib/verify-tor-sig.sh`, shared with the Haveno tor-binary build) decides per
   signature: GOODSIG and a VALIDSIG whose primary key is the pinned one, made by a key that is
   listed under it with signing capability and is neither revoked nor expired. An expired old
   subkey of the Tor key that did not make the signature does not matter (gpg reports it as
   KEYEXPIRED; the Tor Browser key rotates its signing subkeys). `swap/portwallet/test-fetch-tor.sh`
   tests the check offline, including a revoked signing subkey, an expired signing subkey, an
   expired key, and an expired old subkey beside the current one (accepted). Before tagging a
   release, run `swap/portwallet/fetch-tor.sh <version> linux-x86_64 /tmp/t` once against the
   real key.
3. **The app**: eigenwallet core `93839a2` plus every patch in `swap/patches/eigenwallet/`, with
   arti `0f225bd` and monero-oxide `c8be5d3` + `swap/patches/monero-oxide/0001` beside it
   (`swap/portwallet/prepare-tree.sh`). Cargo runs with `--locked`. All GitHub actions are
   pinned to commit SHAs and build containers to image digests. Node, Yarn (by version and
   sha512 in `src-gui/package.json`), dprint and typeshare are pinned to exact versions in the
   workflow. Yarn refuses any package whose checksum differs from `yarn.lock`; the
   platform-specific packages Yarn keeps no checksum for (Tauri CLI, esbuild, rollup, swc) are
   checked against `src-gui/native-packages.json` (npm's sha512 of each archive plus a hash of
   its files) by `src-gui/scripts/verify-native-packages.mjs`. The workflow installs with
   `yarn install --immutable --mode=skip-build`, so no package's install script runs before
   that check, and runs the packages' build scripts (`yarn rebuild`) only after it.
4. **Windows**: the workflow fails if `portwallet.exe`, `veylorah-wallet-rpc.exe` or `tor.exe`
   needs a DLL that is not part of Windows (or WebView2's loader).

## Settings for a release

Step by step for the owner, one command at a time: [RELEASE-RUNBOOK.md](RELEASE-RUNBOOK.md).
`scripts/portwallet-release-check.py` prints which inputs are ready, missing or about to run out.

Release trust inputs live in reviewed files in the repository, not in GitHub repository
variables (second sweep EP-5): a variable can be changed by anyone with admin access shortly before
a tag, leaves no trace in git, and is covered by neither the signed tag nor the signed checksums.
The files change only in a reviewed, signed commit (`.github/CODEOWNERS`, `docs/RELEASE-SIGNING.md`),
and their values go into `RELEASE-INPUTS.txt`, which is listed in the signed `SHA256SUMS.txt` and
attested. If the old repository variables `CAIRNPORT_ELECTRUM_MAINNET` or
`CAIRNPORT_BTC_CHECKPOINTS` are still set, they must equal the files or the build fails: delete
them once the files are filled.

- `swap/portwallet/release-inputs/electrum-mainnet.txt`: Cairnport's own Electrum servers (see
  `deploy/electrum/README.md`), one per line, `ssl://host:port` or `tcp://<56-char>.onion:port`.
  **Optional** (Dave, 24 Dec 2026): with no server listed, the app uses the independent public
  servers below alone, over Tor, as eigenwallet does; the release's Bitcoin checkpoint keeps a
  lying server from faking the chain. The app always adds a fixed list of independent public Electrum servers (TLS,
  `INDEPENDENT_ELECTRUM_MAINNET` in `src-gui/src/store/defaults.ts`) after Cairnport's, so the
  wallet's view of the Bitcoin chain never depends on Cairnport alone. Onion addresses of
  independent operators may be added to that list once checked against what the operators
  publish themselves. A swap also refuses an Electrum list whose servers all belong to one operator
  (swap patch 0027). Builds without servers in the file use only that independent TLS list
  (eigenwallet patch 0098), never plain `tcp://` to a clearnet host.
- `swap/portwallet/release-inputs/btc-checkpoints.txt`: the Bitcoin mainnet checkpoint compiled
  into the app, one line `<height> <block hash> <80-byte block header in hex>`. **Required for a
  release**: a tag build fails without it, and so does a checkpoint more than about twelve weeks
  old. Without a checkpoint the swap engine takes the first header chain the Electrum servers
  offer on trust, which a lying server can fake cheaply; with one, every chain must contain that
  block. Update it shortly before **every** release:
  1. Pick a block about 100 or more blocks below the current tip (deep enough that it will not
     be reorganized away, recent enough that a fresh install fetches few headers; a year is
     about 52,000 headers, 4 MB).
  2. Run `scripts/release-inputs.py fetch <height>`. It takes the hash and header from two
     independent block explorers (mempool.space and blockstream.info), refuses if they differ,
     and checks the header. Check the hash in a third place you control, for example your own
     Bitcoin Core (`bitcoin-cli getblockhash <height>`, then
     `bitcoin-cli getblockheader <hash> false` for the header).
  3. Put the printed line into the file, run `scripts/release-inputs.py check --release`, and
     commit it in a reviewed, signed commit. Run `scripts/check-trust-anchors.py --update` and
     re-sign the manifest (the file is a trust anchor).
  4. Push the release tag. The build checks the full header: that it hashes to the given hash,
     that its proof of work meets the target in its own `bits`, that its difficulty is at least
     the wallet's floor (`MAINNET_MIN_WORK_TARGET_BITS`, difficulty 2^45: a forged header costs
     about a quarter of a real block, where the old "starts with 00000000" check cost about 2^32
     hashes), and its age. The release job then fetches the hash and header again from the two
     explorers and fails on any difference.

  The app also keeps the chain it follows on disk and resumes from it, so a checkpoint matters
  most for a fresh install. Development builds without a checkpoint have none.
- `swap/portwallet/release-inputs/release-notice.txt` (review L-3): two lines,
  `key <ed25519 public key, 64 lowercase hex>` and `url <https://... or http://<onion>/...>`.
  The key is the release team's notice key (private half offline); the app fetches the notice
  from the URL and its signature from `<url>.sig`. **Required for a release**: tag and release
  builds fail without both lines (the app's build script, `CAIRNPORT_RELEASE=1`, refuses too).
  The notice is JSON with `app`, `version`, `page`, `message`, `sequence`, `issued` and
  `expires` (unix seconds). Raise `sequence` with every notice, keep `expires - issued` at 90
  days or less, and publish a fresh notice at least every 30 days, or users see "could not check
  for a current notice". `scripts/release-notice.sh keygen KEYFILE` makes the key (prints the
  `key` line) and `scripts/release-notice.sh sign KEYFILE VERSION PAGE [MESSAGE]` writes
  `notice.json` and `notice.json.sig` (plain OpenSSL 3, valid 60 days).
- `swap/portwallet/release-inputs/verified-sellers.txt` (review L-3): the libp2p peer ids of the
  sellers on the operator's signed seller list, one per line. **Required for a release** (at
  least one). The same ids go to the rendezvous node (`--verified-seller <peer id>`, once per
  seller), so these sellers can always register.
- `swap/portwallet/release-inputs/rendezvous.txt`: Cairnport's rendezvous points, one per line,
  `/onion3/<56-character onion>:<port>/p2p/<rendezvous peer id>` (onion only). Baked into the
  app as `VITE_CAIRNPORT_RENDEZVOUS_POINTS` (eigenwallet patch 0099), so it finds the sellers
  with no setup. **Required for a release** (at least one). The seller kit
  (`deploy/swap-seller`) prints the line; the rendezvous node runs with
  `--no-onion --listen-ip 127.0.0.1` behind its own Tor onion service.
- If repository variables `CAIRNPORT_RELEASE_NOTICE_KEY`, `CAIRNPORT_RELEASE_NOTICE_URL` or
  `CAIRNPORT_VERIFIED_SELLERS` are set, they must equal these files or the build fails.
- Before a tag: the trust-anchor manifest must be signed by a key in `security/allowed_signers`
  (`docs/RELEASE-SIGNING.md`); tag and release builds check it with `--require-signature`.
- Branding: `VITE_BRAND_*` variables (see `BRANDING.md`) if the name or links change.

## Signing: what Cairnport must provide

Signing steps run only in release builds (push of a tag `portwallet-v*`) and only when their
secrets exist; otherwise they are skipped cleanly. Before adding any secret, Cairnport sets up:

1. **Environment `release`** (Settings > Environments > New environment): required reviewers
   (at least one person other than the one who pushes the tag; tick "Prevent self-review"), and
   under "Deployment branches and tags" choose "Selected branches and tags" with only the tag
   rule `portwallet-v*`. Add every secret below as an **environment secret** of `release`, never
   as a repository or organization secret: then only an approved job of a tag build can read
   them, and a branch, a pull request or a manual run from an edited copy of the workflow
   cannot. The `app` and `release` jobs use this environment for tag pushes only, so a release
   run waits for approval twice: before the four build jobs and before the release job.
2. **A tag ruleset** (Settings > Rules > Rulesets, target tags `portwallet-v*`): restrict
   creation, update and deletion to the release managers, so nobody else can make a tag that
   gets the environment.

| Secret | What | Used for |
|---|---|---|
| `CAIRNPORT_RELEASE_GPG_KEY` | ASCII-armoured private key of an offline-created Cairnport release key (a signing subkey is enough) | `SHA256SUMS.txt.asc` |
| `CAIRNPORT_RELEASE_GPG_PASSPHRASE` | its passphrase (may be empty) | |
| `CAIRNPORT_RELEASE_MINISIGN_KEY` | contents of a minisign secret key file (alternative or addition to GPG) | `SHA256SUMS.txt.minisig` |
| `CAIRNPORT_RELEASE_MINISIGN_PASSWORD` | its password | |
| `WINDOWS_CERTIFICATE` | base64 of an Authenticode code-signing certificate with its key (`.pfx`) | signs the NSIS installer (osslsigncode, timestamped) |
| `WINDOWS_CERTIFICATE_PASSWORD` | the `.pfx` password | |
| `APPLE_CERTIFICATE` | base64 of the "Developer ID Application" certificate with its key (`.p12`) | signs Tor, wallet-rpc and the app with the hardened runtime, and the disk image |
| `APPLE_CERTIFICATE_PASSWORD` | the `.p12` password | |
| `APPLE_SIGNING_IDENTITY` | e.g. `Developer ID Application: Cairnport Ltd (TEAMID)` | |
| `APPLE_API_KEY` | contents of an App Store Connect API key (`AuthKey_<id>.p8`, role Developer) | notarization and stapling of the disk image (`notarytool --key`: the key goes in a file, nothing secret on a command line) |
| `APPLE_API_KEY_ID`, `APPLE_API_ISSUER` | the key's id and the issuer id (App Store Connect > Users and Access > Integrations) | |

Also needed outside GitHub:

- **Publish the release key fingerprint (GPG) or public key (minisign) out of band**: on the
  website, in the Haveno app's about page, and in this repository (`docs/wallet/RELEASE-KEY.md`
  once it exists). Users check `SHA256SUMS.txt` against that key, then the installer against
  `SHA256SUMS.txt`. Keep the private key offline; give CI a signing subkey that can be revoked.
- **macOS**: signing happens before the wallet-rpc hash is compiled into the app (signing changes
  the file), and the workflow checks after signing the app that wallet-rpc still has the pinned
  hash. The app is signed with eigenwallet's `src-tauri/Entitlements.plist` (JIT for the web
  view; the job fails if the file is missing). The workflow then makes a new disk image with
  the signed app and a link to `/Applications` (drag to install); Tauri's window size and icon
  positions are not kept. The temporary keychain has a random password and is deleted at the end
  of the job, also when a step fails; certificate and key files are removed on every exit path.
- **Windows**: only the installer is signed for now (what SmartScreen checks on download). The
  programs inside (`portwallet.exe`, `veylorah-wallet-rpc.exe`, `tor.exe`) stay unsigned; signing
  them needs Tauri's `bundle.windows.signCommand`, and wallet-rpc must then be signed before its
  hash is pinned, as on macOS. An Azure Trusted Signing account would replace the `.pfx`.

## What attestation does not cover

- **The build itself.** The wallet-rpc hash compiled into the app comes from the same workflow
  run. Attestation and the separate checksum job protect the files after they were built, not a
  compromised runner or dependency during the build. The next step is a second, independent build
  that is compared byte for byte (the VEY core image already has this:
  `scripts/compare-clean-builds.sh`); Tauri bundles are not yet reproducible (time stamps in
  `.deb`, AppImage and `.dmg`), so start by comparing the programs (`portwallet`, wallet-rpc) of
  two clean Linux builds.
- **Haveno jars.** They are still built on a developer machine. See
  `docs/HAVENO-REPRODUCIBLE-BUILD.md` for the CI plan.

## Not done yet (needs Cairnport's accounts or machines)

- **Code signing keys and certificates** (above). Unsigned installers work but macOS Gatekeeper
  and Windows SmartScreen warn the user, and an unsigned macOS app has no hardened runtime.
- **First run on real Windows and macOS machines.** Everything compiles and the Windows build
  links here, but the apps have only run on Linux so far.
- **Cost.** macOS runner minutes count ten times on private repositories.

## Built-in Tor at run time

The installer puts Tor in a `tor` folder (Windows: beside the app; macOS:
`Portwallet.app/Contents/Resources/tor`; Linux: `/usr/lib/Portwallet/tor`). At start the app
runs it with a SOCKS port on 127.0.0.1 that Tor picks, waits until Tor is fully connected
before anything connects. If Tor stops later, the app keeps Tor's port to itself (connections to
it are closed at once, so nothing goes out without Tor) and starts Tor again on the same port,
up to 5 tries with growing pauses (1-16 s) and 20 restarts per session; only if that fails does
the app close. Running swaps continue from their saved state once Tor is back (refund and cancel
included). In Settings, "Which Tor" switches to the user's own Tor (Tor Browser 127.0.0.1:9150
or the Tor service 127.0.0.1:9050).

With the user's own Tor, the app checks that the program listening on that port belongs to the
same OS user or to the Tor service account (`debian-tor`, `tor`, `_tor`, `toranon`, root, or on
Windows LocalSystem/LocalService/NetworkService). Another account on the computer could
otherwise take the port while Tor is not running and pose as Tor. The check runs before the
wallet starts, before every node status check, and every 10 s while the app runs; a port taken
over by another account closes the app. A Tor address that is not on this computer is refused
before anything uses it.
