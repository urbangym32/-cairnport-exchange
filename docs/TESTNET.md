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

## Phase 4: Haveno on the isolated testnet

Pins: Haveno `haveno-dex/haveno` v1.13.0 `6af6f0bd` plus `patches/haveno/0001..0036`;
VEY core `veylorah-wallet@732625c` with Haveno's wallet patches `haveno-dex/monero` `fb75bdf` and
`6d241ad` (`f12edee` is a consensus change and is not applied), plus Cairnport `patches/haveno-monero/0003` (non-dumpable wallet-rpc); monero-java `0.8.65-vey2` (`patches/monero-java/0001-0002`)
(`patches/` and `scripts/build-jitpack-deps.sh`). Expected hashes: `build/*SHA256SUMS`.

apt inputs for every image come from `snapshot.ubuntu.com` at `APT_SNAPSHOT=20261117T000000Z`
(Dockerfile `ARG`; the archive's signed Release files are still verified). The Haveno image
(`docker/Dockerfile.haveno`) uses `20261120T000000Z` and pins `openjdk-21-jre-headless=21.0.13.1+2-1~24.04.1`,
the first Ubuntu build with the fix for CVE-2026-114938 (JDK Base64 decoder overflow), and sets
`JAVA_TOOL_OPTIONS=-XX:-UseBASE64Intrinsics`; `docker/haveno-stack.sh` also passes that flag to every node. Each image records its
installed packages (`/src-build-packages.txt`, `/runtime-packages.txt`, `/opt/haveno/packages.txt`).

Build, in order:

    DOCKERFILE=docker/Dockerfile.veylorah-haveno IMAGE_TAG=cairnport/veylorah-core:haveno-patched-732625c-p3 \
      BUILD_LOG=evidence/phase4/docker-build-patched.log scripts/build-image.sh
    IMAGE_TAG=cairnport/veylorah-core:haveno-patched-732625c-p3 scripts/build-wallet-bins.sh   # Haveno's wallet binaries
    git clone https://github.com/haveno-dex/haveno <haveno> && git -C <haveno> checkout 6af6f0bd
    git -C <haveno> am <repo>/patches/haveno/*.patch
    scripts/build-jitpack-deps.sh <haveno>       # jitpack deps from source into <haveno>/.localnet/m2
                                                 # (Tor artifacts are placeholders; testnet uses localhost P2P;
                                                 # TOR_BINARY=real builds the real Tor, see docs/TOR.md)
    scripts/build-monero-java.sh <haveno>        # monero-java 0.8.65-vey2 into <haveno>/.localnet/m2;
                                                 # prints its sha256, which must be 56f1b73b...c1fc20
    cp build/cairnport-vey-bins-linux-x86_64.tar.gz <haveno>/.localnet/   # Gradle extracts the wallet binaries from here
    (cd <haveno> && ./gradlew --no-daemon -PcairnportTorPlaceholder=localhost-test :daemon:shadowJar :seednode:shadowJar)
                                                 # the flag allows the placeholder Tor jars (localhost test network only)
    cp <haveno>/daemon/build/libs/daemon-all.jar build/haveno/daemon.jar
    cp <haveno>/seednode/build/libs/seednode-all.jar build/haveno/seednode.jar
    (cd build/haveno && sha256sum -c HAVENO-SHA256SUMS)   # optional; see the note below
    docker build -f docker/Dockerfile.haveno -t cairnport/haveno-phase4:v1.13.0-6af6f0bd .
    scripts/compare-clean-builds.sh              # optional: two --no-cache core builds compared
    tests/build/check-build-failure.sh           # optional: a failing build script must fail the image

Which jars the image carries: `build/haveno/HAVENO-SHA256SUMS` pins the jars of
`patches/haveno/0001..0036` that the phase-4 tests ran, and `docker/Dockerfile.haveno` refuses any
other jars. So the image built from the committed sums carries series 0036
(`HAVENO_SERIES=0036`, image label `org.cairnport.haveno-series`, file
`/opt/haveno/HAVENO-SERIES`), without the later patches, among them 0113's code-level Base64 fix;
in that image the CVE-2026-114938 mitigation is the JDK update plus
`-XX:-UseBASE64Intrinsics`. The `git am <repo>/patches/haveno/*.patch` above applies the current
series; to put it in the image, write the new jars' sums into `HAVENO-SHA256SUMS` (after the tests)
and build with `--build-arg HAVENO_SERIES=<number of the last patch>`. To rebuild the tested
0036 jars instead, apply only the first 36 patches: `git -C <haveno> am $(ls <repo>/patches/haveno/*.patch | head -n 36)`.

**The committed jars predate hardening rounds 4-6. Rebuild them before testing those rounds** (gap G-DOCS).
An image built from the committed `HAVENO-SHA256SUMS` runs series 0036, so it contains none of the
fixes of rounds 4, 5 and 6 (every patch after 0036 in `patches/haveno/`). A testnet run meant to check
those rounds must use jars built from the whole series, with their sums regenerated:

    git -C <haveno> am <repo>/patches/haveno/*.patch                 # the whole series
    scripts/build-jitpack-deps.sh <haveno>                            # as above
    scripts/build-monero-java.sh <haveno>                             # monero-java 0.8.65-vey7 now; it prints the
                                                                      # expected hash, and Gradle's verification
                                                                      # metadata refuses any other jar
    cp <wallet-bins archive> <haveno>/.localnet/cairnport-vey-bins-linux-x86_64.tar.gz
                                                                      # the archive whose SHA-256 the series pins
                                                                      # (cairnportBinsSHA256 in <haveno>/build.gradle;
                                                                      # the FCMP++ bins since patch 0037, not the
                                                                      # scripts/build-wallet-bins.sh archive above)
    (cd <haveno> && ./gradlew --no-daemon -PcairnportTorPlaceholder=localhost-test :daemon:shadowJar :seednode:shadowJar)
    cp <haveno>/daemon/build/libs/daemon-all.jar build/haveno/daemon.jar
    cp <haveno>/seednode/build/libs/seednode-all.jar build/haveno/seednode.jar
    (cd build/haveno && sha256sum daemon.jar seednode.jar > HAVENO-SHA256SUMS)
    last=$(ls <repo>/patches/haveno/*.patch | tail -n 1 | xargs basename | cut -c1-4)
    docker build -f docker/Dockerfile.haveno --build-arg HAVENO_SERIES=$last -t cairnport/haveno-testnet:$last .

Add a line for the new jars to `build/haveno/HAVENO-BUILDS.txt` (commit, series, both hashes, the runs that
used them) and commit the new `HAVENO-SHA256SUMS` only after the runs. Placeholder-Tor jars are for this
localhost network only. Once `.github/workflows/haveno-jars.yml` (two CI builds compared,
`HAVENO-REPRODUCIBLE-BUILD.md`) has produced a matching pair, take the jars and `HAVENO-SHA256SUMS` from
its `haveno-jars-release` artifact instead.

Run all commands from the repository root (`<repo>`). The jar hashes in
`HAVENO-SHA256SUMS` are those of the jars the tests ran; a rebuild on
another host has not been compared with them, so a mismatch is not by itself
evidence of tampering (only the monero-java jar was checked to rebuild
byte-identically).

Run (isolated network only; mainnet and stagenet are refused by the daemon, see s9):

    VEY_IMAGE=cairnport/veylorah-core:haveno-patched-732625c-p3 \
      docker compose -f docker/compose.testnet.yml --profile haveno up -d
    HAVENO=<patched haveno checkout> tests/phase4/gen-stubs.sh
    cd tests/phase4 && RUN_ID=<id> python3 setup.py
    RUN_ID=<id> python3 s1_success.py            # likewise s2_dispute.py BUYER|SELLER, s3_cancel.py,
                                                 # s4_crash.py, s5_backup.py a|b, s6_reorg.py,
                                                 # s7_delayed.py a|b|c|ct, s8_fees.py a|b,
                                                 # s8_fees.py c, s9_mainnet_refused.py,
                                                 # s10_confirmations.py a|b|c, s11_walletrpc_access.py,
                                                 # s12_witness_rollback.py
    JAR=build/haveno/daemon.jar tests/phase4/guard_checks.sh   # 138 checks on 0036 (OLDJAR/OLDWITNESS add the upgrade check)
    JAR=build/haveno/daemon.jar tests/phase4/check_test_hooks.sh   # hook gate, jar bytecode scan, recovery record checks
    python3 tests/test_recover_trapped.py                  # recovery tool policy (mocked wallet)
    # Phase 4 closure (0035/0036): s13_witness_auth.py, s18_multisig_tamper.py, s20_witness_ack.py <case> (incl. makerpolicy),
    # s21_closure.py invalid|maxspends|mismatch|uneconomic|backoff AMOUNT, recover_s8b.py
    WALLET_PASSWORD=$(cat .secrets/wallet-password) RUN_ID=<id> python3 -I tests/review_fixes.py [case ...]
    python3 -I tests/summarise_results.py evidence/phase4/results.jsonl evidence/review-fixes/results.jsonl

The `haveno` profile also starts the external rollback witness (`tools/witness/witness.py`,
container `witness`, 172.31.250.50:48100) and passes it to every Haveno node through
`CAIRNPORT_JAVA_OPTS` (`-Dcairnport.witnessUrl`, `-Dcairnport.witnessTokenFile`). Each node has its own credential: create
`.secrets/witness/{arbitrator,alice,bob}.token` (32 random bytes, hex) and
`.secrets/witness/node-tokens.json` mapping each node name to the SHA-256 of its token;
the witness gets only that file and uses SHA-256(token) as the node's HMAC key, so `node-tokens.json` is as secret as the tokens themselves (anyone holding it can act as any node towards the witness and as the witness towards the node) (0035: requests and answers are
authenticated, the token never crosses the network; the shared-token mode is gone). Since 0035 a node without a
witness and its key refuses to offer, take or sign (node policy; since 0036 also to accept a take as maker, to republish its offers, and, as arbitrator, to sign offers or join trades); `CAIRNPORT_WITNESS_OPTS=` (empty) is only useful
for the tests that show this refusal. A trade is bound to the witness URL and key it first used: change either only
between trades. Witness and nodes must be upgraded together (the 0034 bearer protocol is not accepted). In production
the witness must run on a host the trading node's operator cannot roll back, ideally held by another party.

Upgrading to the round-6 build (review R6-3): the trade protocol version is now 5. Nodes of the round-5 build (version 4)
cannot trade with round-6 nodes. Admin records and certificates signed in the old (v1) format are accepted on
VEY_TESTNET only if signed before 2027-01-01, and not at all from 2027-03-01 (review R6-14). Finish or cancel open
trades, then upgrade the arbitrator and every trading node together.

Recovery tool (`tools/recover_trapped.py`, 0035): there is no default wallet password. Pass `--password-file` (mode
600, refused if group- or world-readable) or `CAIRNPORT_WALLET_PASSWORD`.

Deposit recovery in OPERATOR_REVIEW (0035: the relayed hash differed from the signed spend, or 3 spends of one input
were rejected): the inputs stay reserved and nothing is broadcast. After checking the recorded spends
(`Trades.GetCairnportStatus`), leave the reason in `<appDataDir>/cairnport/recover/<trade id>.resume-recovery`; the
next step follows every recorded spend again and archives the file. Since 0036 the file must be written after the stop it
answers: an older file is set aside as `.stale-<time>` and not applied.

Downgrade: not supported. A 0035 recovery state file holds counter keys and a state (OPERATOR_REVIEW) that 0034 and
earlier cannot read, and 0035 guard files carry fields older builds ignore (a downgraded node loses the witness pin).

Run scenarios one at a time. Anything that mines blocks or partitions the nodes
(other scenarios, `review_fixes.py`) changes what a running scenario sees.

After a reorganisation deeper than 100 blocks (for example `review_fixes.py
deepreorg`), every wallet that had synced past the fork stops with "reorg
exceeds maximum allowed depth". Rescan the harness wallets
(`rescan_blockchain`, then close and reopen), and for Haveno stop the nodes,
move each `vey_testnet/wallet/haveno_XMR` cache file aside (keep the `.keys`
file) and start them again. `run-scripts/chain12.sh` in the review bundle
shows the exact sequence used.
