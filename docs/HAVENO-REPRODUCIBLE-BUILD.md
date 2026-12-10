# Haveno jars: building them in CI, twice, and comparing (plan)

Status: plan. Today the Haveno daemon, seednode and desktop jars are built on a developer machine
(`build/haveno/HAVENO-BUILDS.txt`, `build/haveno/HAVENO-SHA256SUMS`), and nothing outside that
machine shows that the published jars come from `patches/haveno/` (review E5). The VEY core image
already has a two-build comparison (`scripts/compare-clean-builds.sh`); this plan does the same for
Haveno with the scripts that exist.

## Inputs (all already pinned)

| Input | Pinned by |
|---|---|
| Haveno source | `haveno-dex/haveno` v1.13.0, commit `6af6f0bd` (fetched by commit, `rev-parse` checked) |
| Cairnport changes | `patches/haveno/0001-*.patch` applied with `git am` |
| monero-java fork, jitpack rebuilds (jsocks, jtorctl, netlayer, jsonrpc4j, bitcoinj; tor-binary from the Tor Project's signed bundles with `TOR_BINARY=real`) | `scripts/build-monero-java.sh`, `scripts/build-jitpack-deps.sh` (source commits pinned) |
| Gradle and every dependency jar | Gradle wrapper `distributionSha256Sum`, `gradle/verification-metadata.xml` (strict) |
| JDK | `gradle/libs.versions.toml` (`java = "21"`): pin the exact JDK build in CI (see step 1) |

## Steps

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

## Expected problems

- Gradle's shadow jar and protobuf code generation must produce stable output: pin protoc and the
  grpc plugin (already in `verification-metadata.xml`) and check that generated sources do not
  carry time stamps.
- Runner time: a full Haveno build takes about 15-25 minutes per job on a standard runner; two
  builds plus the dependency repository fit within the free tier for occasional releases.
- The desktop installers (jpackage) embed the JDK and are not covered by this plan; they need the
  same signing accounts as Portwallet (Apple, Windows).
