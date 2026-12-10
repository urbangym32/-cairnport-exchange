# Haveno jars: building them in CI, twice, and comparing

Status: implemented as `.github/workflows/haveno-jars.yml` (gap G-E5; manual runs and tags `haveno-v*`).
It has not run on GitHub yet: the first run needs the wallet-binaries pin below. Until a release is made
from it, the Haveno daemon, seednode and desktop jars are still built on a developer machine
(`build/haveno/HAVENO-BUILDS.txt`, `build/haveno/HAVENO-SHA256SUMS`), and nothing outside that machine
shows that the published jars come from `patches/haveno/` (review E5). The VEY core image already has a
two-build comparison (`scripts/compare-clean-builds.sh`); the workflow does the same for Haveno with the
scripts that exist.

**What the workflow does** (in the order of the steps below): `wallet-bins` (sides a and b) builds the VEY
wallet binaries the jars carry from `VEYLORAH_COMMIT` + `patches/veylorah-fcmp` with Veylorah's `depends`
system and packs them into a deterministic `cairnport-vey-bins-linux-x86_64.tar.gz`; `jars` (a and b, each
with its own wallet binaries, on different runner images, in the same pinned container, with the pinned
Liberica JDK and no Actions cache) builds the dependency repository and the jars and normalizes them;
`compare` fails unless both sides' jars and wallet binaries are byte for byte the same (diffoscope output
is uploaded when they differ); `release` (tags only, protected `release` environment) writes and signs
`SHA256SUMS.txt` and records build provenance. Top-level `permissions: contents: read`, every checkout
with `persist-credentials: false`, every action pinned by commit.

**Before the first run (needs a Haveno patch).** Haveno's `havenoDeps` (patches/haveno 0048) refuses any
wallet-binaries archive whose SHA-256 is not the pinned `abacab42…`, a developer-machine archive of
Veylorah 806e8a8 + veylorah-fcmp 0001-0010. The CI archive is built from Veylorah 56207ef +
veylorah-fcmp 0001-0018 (with `-DVEYLORAH_PUBLIC_FCMP_TESTNET=ON`, the testnet fork heights 120/140 the
pinned archive has too), so the first run stops at `havenoDeps` and prints the archive's hash
(`BINS-SHA256SUMS` in the `wallet-bins` artifacts, the same on both sides). Pin that hash in a new Haveno
patch (and the wallet-rpc hash in `tools/recover_trapped.py` and `tests/phase5/setup5.py`), then run the
workflow again. From then on the jars carry wallet binaries that anyone can rebuild. The same patch must
add the real Tor jars' hashes to `gradle/verification-metadata.xml` (`scripts/build-tor-binary.sh --pin`,
docs/TOR.md): the workflow builds with `TOR_BINARY=real`, and today only the placeholder jars are pinned,
so Gradle's dependency verification would refuse the real ones.

## Inputs (all already pinned)

| Input | Pinned by |
|---|---|
| Haveno source | `haveno-dex/haveno` v1.13.0, commit `6af6f0bd` (fetched by commit, `rev-parse` checked) |
| Cairnport changes | `patches/haveno/0001-*.patch` applied with `git am` |
| monero-java fork, jitpack rebuilds (jsocks, jtorctl, netlayer, jsonrpc4j, bitcoinj; tor-binary from the Tor Project's signed bundles with `TOR_BINARY=real`) | `scripts/build-monero-java.sh`, `scripts/build-jitpack-deps.sh` (source commits pinned) |
| Gradle and every dependency jar | Gradle wrapper `distributionSha256Sum`, `gradle/verification-metadata.xml` (strict) |
| JDK | `gradle/libs.versions.toml` (`java = "21"`): pin the exact JDK build in CI (see step 1) |

## Steps (as planned; the workflow follows them, with the differences noted)

1. **Workflow `haveno-jars.yml`** (manual and on tags `haveno-v*`), `permissions: contents: read`,
   `actions/checkout` with `persist-credentials: false`, actions pinned by SHA. One job on a
   pinned container (`ubuntu:24.04@sha256:...`) with a JDK whose version *and* archive hash are
   pinned (download the Temurin or Liberica tarball and check its SHA-256, as
   `desktop/package/package.gradle` does for the bundled runtime). No Actions cache (a poisoned
   cache would reach the jars).
2. **Build the dependency repository** with `scripts/build-monero-java.sh` and
   `scripts/build-jitpack-deps.sh` into a fresh `.localnet/m2`. Their Maven builds download
   plugins from Maven Central without verification today: run them with
   `-Daether.checksums.algorithms=SHA-256 --strict-checksums` and compare the produced artifact
   hashes with the `origin=Cairnport` entries in `gradle/verification-metadata.xml`. A mismatch
   fails the job (this turns today's first-build trust into a check).
3. **Build Haveno**: clone at the pinned commit, `git am patches/haveno/0*.patch`, then
   `./gradlew --no-daemon --max-workers=2 :daemon:build :seednode:build :desktop:build -x test`
   with `SOURCE_DATE_EPOCH` set to the patch series' last commit time. Run
   `scripts/normalize-jar.py` on each fat jar (sorted entries, fixed time stamps and
   permissions). This is new: the developer build does not normalize the Haveno jars today;
   the scripts use `normalize-jar.py` only for the bitcoinj rebuild in
   `scripts/build-jitpack-deps.sh`.
4. **Build again from scratch** in a second job on a different runner (no shared files), same
   steps. A third job downloads both sets and compares the normalized jars byte for byte
   (`sha256sum` plus `diffoscope` output as an artifact when they differ). The release is made
   only from a matching pair. This is the same rule as `scripts/compare-clean-builds.sh`:
   reproducibility is claimed only for what matches.

   What the two builds do and do not show (review R6-12): both sides use the same container
   image, the same apt mirror, the same Maven Central and Gradle distribution, the same Rust
   toolchain channel and the same CI provider. A match therefore shows that the build is
   deterministic and that neither runner was tampered with alone; it does not show that these
   shared inputs were clean. A poisoned input every side downloads, or a compromised CI provider,
   gives two equal, equally bad results. The checks against that are the pins themselves (the
   container image by digest, Gradle by hash, every dependency jar through
   `gradle/verification-metadata.xml`, the wallet binaries by their pinned SHA-256) and step 6:
   an independent build on a machine outside the CI provider. The toolchain packages from apt
   and the Rust toolchain are not pinned by hash yet.
5. **Seal**: `SHA256SUMS` of the jars, signed with the release key (same secrets and steps as the
   Portwallet workflow's release job, `docs/wallet/INSTALLERS.md`), plus
   `actions/attest-build-provenance` in a job that alone has `id-token: write` and
   `attestations: write`. Update `build/haveno/HAVENO-SHA256SUMS` from this output, so the
   committed sums describe the deployed jars (today they pin series 0036, while the tree carries
   the current series, every patch in `patches/haveno/`), and make `docker/Dockerfile.haveno`
   take the jars from this workflow's artifact (its `HAVENO_SERIES` build argument names the
   series; see `docs/TESTNET.md`).
6. **Then** compare the CI jars with a developer build of the same commit. If they match, the
   developer machine is no longer a single point of trust; if not, the differences (`diffoscope`)
   show what still depends on the machine (usually time stamps or file order inside resources).

Differences from the plan: Maven's downloads are checked with `checksumPolicy=fail` for Maven Central
(a `settings.xml` written by the job); the artifacts the scripts build are then checked by Gradle's strict
dependency verification against `gradle/verification-metadata.xml`, so a dependency that does not
rebuild to the pinned hash stops the build. `SOURCE_DATE_EPOCH` is the last patch's author date (`git am
--committer-date-is-author-date` with a fixed committer, so both sides end on the same commit).
`docker/Dockerfile.haveno` still takes the jars from `build/haveno/`: copy the `haveno-jars-release`
artifact's jars and `HAVENO-SHA256SUMS` there (step 5) after checking `SHA256SUMS.txt`'s signature.

## Expected problems

- Gradle's shadow jar and protobuf code generation must produce stable output: pin protoc and the
  grpc plugin (already in `verification-metadata.xml`) and check that generated sources do not
  carry time stamps.
- Runner time: a full Haveno build takes about 15-25 minutes per job on a standard runner; two
  builds plus the dependency repository fit within the free tier for occasional releases.
- The desktop installers (jpackage) embed the JDK and are not covered by this plan; they need the
  same signing accounts as Portwallet (Apple, Windows).
