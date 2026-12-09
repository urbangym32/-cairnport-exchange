# Portwallet installers (Linux, Windows, macOS)

The workflow `.github/workflows/portwallet-installers.yml` builds every installer from pinned
sources. Run it from GitHub: **Actions > Portwallet installers > Run workflow** (or push a tag
`portwallet-vX.Y.Z`). It also runs on pull requests that change its inputs.

| Installer | Built on | File |
|---|---|---|
| Linux x86_64 | ubuntu-24.04 | `.deb`, `.AppImage` |
| Windows x86_64 | ubuntu-24.04 (cross build, as eigenwallet does) | `Portwallet_*_x64-setup.exe` |
| macOS Apple Silicon | macos-15 | `.dmg` |
| macOS Intel | macos-15-intel | `.dmg` |

Each job uploads its installers with a `SHA256SUMS-<target>.txt`.

## What goes in, and how it is checked

1. **VEY wallet-rpc** (`veylorah-wallet-rpc`): Veylorah source at `806e8a8` plus
   `patches/veylorah-fcmp/0001-0010` (applied without fuzz), built with Veylorah's own static
   "depends" system for each platform. Its SHA-256 is compiled into the app; the app refuses
   any other wallet-rpc on mainnet. After bundling, the workflow unpacks each installer and
   checks that the wallet-rpc inside still has that hash.
2. **Tor**: the Tor Project's Tor Expert Bundle (default version 15.0.3, an input of the
   workflow). `swap/portwallet/fetch-tor.sh` accepts it only if the Tor Project's checksum list
   carries a good detached signature from the Tor Browser signing key
   `EF6E 286D DA85 EA2A 4BA7 DE68 4E2C 6E87 9329 8290` and the bundle's SHA-256 is in that list.
   `swap/portwallet/test-fetch-tor.sh` tests that check offline.
3. **The app**: eigenwallet core `93839a2` plus `swap/patches/eigenwallet/0001-0024`, with
   arti `0f225bd` and monero-oxide `c8be5d3` + `swap/patches/monero-oxide/0001` beside it
   (`swap/portwallet/prepare-tree.sh`). Cargo runs with `--locked`. All GitHub actions are
   pinned to commit SHAs and build containers to image digests.
4. **Windows**: the workflow fails if `portwallet.exe`, `veylorah-wallet-rpc.exe` or `tor.exe`
   needs a DLL that is not part of Windows (or WebView2's loader).

## Settings for a release

- Repository variable `CAIRNPORT_ELECTRUM_MAINNET`: Cairnport's own Electrum servers
  (see `deploy/electrum/README.md`). Without it, mainnet builds use the public server list.
- Branding: `VITE_BRAND_*` variables (see `BRANDING.md`) if the name or links change.

## Not done yet (needs Cairnport's accounts or machines)

- **Code signing.** macOS needs an Apple Developer ID and notarization; Windows needs a
  code-signing certificate. Unsigned installers work but macOS Gatekeeper and Windows
  SmartScreen warn the user. Signing also changes the binaries, so the wallet-rpc hash pin
  must then be taken from the signed file (the workflow's hash check will catch a mismatch).
- **First run on real Windows and macOS machines.** Everything compiles and the Windows build
  links here, but the apps have only run on Linux so far.
- **Cost.** macOS runner minutes count ten times on private repositories.

## Built-in Tor at run time

The installer puts Tor in a `tor` folder (Windows: beside the app; macOS:
`Portwallet.app/Contents/Resources/tor`; Linux: `/usr/lib/Portwallet/tor`). At start the app
runs it with a SOCKS port on 127.0.0.1 that Tor picks, waits until Tor is fully connected
before anything connects, and closes itself if Tor stops later. In Settings, "Which Tor" switches
to the user's own Tor (Tor Browser 127.0.0.1:9150 or the Tor service 127.0.0.1:9050).
