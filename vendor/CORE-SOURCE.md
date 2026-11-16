# Veylorah published blockchain source

The core/ directory is the exact extracted candidate-2 public source archive.
It includes the daemon, command-line wallet, wallet RPC, consensus code, bundled dependencies and frozen launch manifest.

Archive: https://veylorah.co.uk/downloads/candidate-2/veylorah-candidate-2-source.tar.gz

SHA256: f3aa9a4a8a09a1c8f84f886432a936d4f0215eeeec364493884b977d3b8ee000

Genesis: a1046e796bf5dc06dbc64ec4b22f93808bceca1666a6df30ad033b367ae7ad9f

File checksums: CORE-SOURCE-SHA256SUMS. Preserve all upstream licence notices.

This is a published release snapshot, not the original Git history. It does not assert that all original development tests are included. Wallet-app source is in apps/wallet/. Existing wallet CI still fetches the same pinned archive into source/.

For source identity verification: python3 core/mainnet/verify-release.py --source-only

Haveno integration and VEY multisignature compatibility have not been validated by this import. Use disposable wallets and an isolated test network for exchange development.
