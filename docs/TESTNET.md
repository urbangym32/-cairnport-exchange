# Isolated Veylorah testnet (Phase 2)

Everything here uses disposable testnet coins. Nothing connects to Veylorah
mainnet, Monero stagenet or any public peer.

## What runs

| Service | Address (internal network) | Role |
| --- | --- | --- |
| `vey-node-a` | 172.31.250.10 | `veylorahd --testnet`, miner, RPC 48081 |
| `vey-node-b` | 172.31.250.11 | second testnet daemon, its only peer is node-a |
| `wallet-buyer` / `wallet-seller` / `wallet-arbitrator` | .21 / .22 / .23 | `veylorah-wallet-rpc`, port 48090 |
| `wallet-miner` | .24 | receives coinbase, funds the others |
| `tester` | .30 | runs the in-network checks |

All of them come from one image, `cairnport/veylorah-core:candidate2-732625c`,
built from the unmodified vendored core (`docker/Dockerfile.veylorah`).

## Isolation design

Containers can't reach each other over 127.0.0.1, so Veylorah's loopback-only
validation flags don't fit a multi-container layout. Instead:

- **One internal network.** Every service is attached to one Docker bridge
  network created with `internal: true`. Docker gives it no gateway and no
  NAT, so nothing in it can route off the host. No service is attached to
  any other network.
- **No published ports.** Nothing is published to the host's interfaces.
  The host itself can reach the bridge, and is used to drive the Phase 3
  tests.
- **Exclusive peering.** Each daemon runs `--testnet` with
  `--add-exclusive-node <other node>`, `--no-igd`, `--no-zmq` and
  `--disable-dns-checkpoints`. Veylorah's testnet has no compiled-in seed nodes.
- **Fixed difficulty, test only.** Both daemons use `--fixed-difficulty 100`.
  This is a node-local test option: testnet accepts it, and production
  mainnet refuses it in `blockchain.cpp`. It changes no source and no
  consensus rule, and only makes block production practical on one CPU.
  Block timing on this chain is therefore not representative.

`scripts/testnet.sh isolation` proves isolation instead of assuming it. In
every container it checks for no default route, failed TCP connects to
public IPs and to both VEY mainnet seed IPs, and failed external DNS. On each
daemon it checks that `nettype` is testnet, that the genesis differs from VEY
mainnet, and that the only peers are the two nodes. The output is saved in
`evidence/isolation-*.txt`.

## Commands

    scripts/build-image.sh          # reproducible build; writes evidence/docker-build.log
    scripts/testnet.sh up           # start (creates network and labelled test volumes)
    scripts/testnet.sh isolation    # run and save isolation evidence; non-zero exit on any FAIL
    scripts/testnet.sh run /tests/phase2_fund.py   # wallets, mining, funding, maturity and decoy checks
    scripts/testnet.sh down         # stop, keep chain and wallets
    scripts/testnet.sh reset        # stop and delete ONLY this project's labelled test volumes

Build host: if it reaches the internet through an HTTPS proxy, set
`https_proxy` and `PROXY_CA=<ca file>`. The CA is passed as a build secret and
is not stored in the image.

The wallet password is generated into `.secrets/wallet-password`, which git
ignores. Seeds and keys are never printed. Multisig blobs appear in results
only as length and hash.

## Resources (measured on a 4-vCPU, 16 GB host)

- Compile: about 8 minutes with `BUILD_JOBS=4`. The image is 281 MB.
- Running stack: the daemons use about 2 CPU while mining (RandomX after
  hard fork 12) and little when idle. The wallets use about 15 MB of RAM each.
- Disk: the test chain is a few MB at height 250.

## Funding gate (explicit checks, not a fixed block count)

`tests/phase2_fund.py` passes only when:

- the miner has coinbase outputs with at least 60 confirmations
  (`CRYPTONOTE_MINED_MONEY_UNLOCK_WINDOW`)
- each participant's unlocked balance covers its tests
- the daemon's RingCT output distribution shows at least 1,000 outputs past
  the 10-block spendable age
- a ring-size-16 transfer from every wallet builds with `do_not_relay`

The first run failed the decoy-pool floor at height 95 (380 outputs). After 150
more blocks it passed at height 248 (1,145 outputs). See
`evidence/phase2-fund-run1.log` and `evidence/phase2-fund-run2.log`.
