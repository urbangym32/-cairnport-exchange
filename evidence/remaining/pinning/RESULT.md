# apt input pinning check (2026-11-17)

Dockerfiles now take apt packages from snapshot.ubuntu.com at APT_SNAPSHOT=20261117T000000Z.
Both images were rebuilt with --no-cache from the pinned sources (15:07-15:22Z; tags
cairnport/veylorah-core:pinned-check, cairnport/haveno-phase4:pinned-check) and compared with the
images every Phase 4 run used (built before pinning):

| Compared | Result |
| --- | --- |
| VEY runtime packages (151) | identical (`deployed-cairnport_veylorah-core_*.txt` vs `pinned-veylorah-runtime.txt`) |
| Haveno image packages (160) | identical |
| veylorahd, veylorah-wallet-rpc, veylorah-wallet-cli sha256 | identical (`deployed-vey-binaries.txt` vs `pinned-vey-binaries.txt`) |
| build-stage packages (407) | recorded (`pinned-veylorah-build-stage.txt`); the deployed image predates this record, so no comparison |

Not shown: that a rebuild on another host or after the snapshot service changes gives the same result.
