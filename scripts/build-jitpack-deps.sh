#!/usr/bin/env bash
# Build Haveno v1.13.0's jitpack.io dependencies from source at the exact commits Haveno pins,
# because jitpack.io (and archive.torproject.org) are blocked in the Cairnport build environment.
# Output: a Maven repository at $OUT (default: <haveno>/.localnet/m2) with the same coordinates
# Haveno resolves. Haveno's gradle/verification-metadata.xml is then updated with these builds' hashes
# (they are rebuilt from the same source, not jitpack's byte-identical files).
#
# tor-binary-* (the Tor that netlayer starts), set with TOR_BINARY:
#   real         built from the Tor Project's signed Tor Expert Bundles by scripts/build-tor-binary.sh
#                (Tor Browser 16.0.3, tor 0.4.9.17). Needed for any build that runs on a real network.
#   placeholder  (default) jars with no Tor inside, marked META-INF/CAIRNPORT-PLACEHOLDER.txt, for the
#                localhost test network (--useLocalhostForP2P=true never starts Tor) and for builds
#                where torproject.org cannot be reached. Haveno's build refuses to package them unless
#                told this is a localhost test build (-PcairnportTorPlaceholder=localhost-test), and the
#                app refuses to start its bundled Tor from them.
set -euo pipefail
# Jars and zips store file modes: a fixed umask keeps the pinned hashes the same for every user.
umask 022
TOR_BINARY=${TOR_BINARY:-placeholder}
case $TOR_BINARY in real|placeholder) ;; *) echo "build-jitpack-deps: TOR_BINARY must be real or placeholder" >&2; exit 2;; esac
HAVENO=${1:?usage: build-jitpack-deps.sh <haveno checkout> [workdir]}
WORK=${2:-$(mktemp -d)}
OUT=${OUT:-$HAVENO/.localnet/m2}
M2=$WORK/m2   # scratch maven repo for the source builds
mkdir -p "$WORK" "$OUT" "$M2"
MVN=(mvn -B -q -Dmaven.test.skip=true -Dmaven.javadoc.skip=true -Dgpg.skip -Dmaven.repo.local="$M2" -Dproject.build.outputTimestamp=2026-11-17T00:00:00Z)

fetch() { # repo commit dir
  local d=$WORK/$3
  if [[ ! -d $d/.git ]]; then git init -q "$d"; git -C "$d" remote add origin "https://github.com/$1"; fi
  # a tag is fetched as a tag, so the checkout below finds it by name (a bare fetch only sets FETCH_HEAD)
  local ref=$2; [[ $2 =~ ^[0-9a-f]{40}$ ]] || ref="refs/tags/$2:refs/tags/$2"
  git -C "$d" fetch -q --depth 1 origin "$ref" 2>/dev/null || git -C "$d" fetch -q --tags origin
  # security pass (SEC-A4 L5): build exactly the pinned commit or stop; never fall back to a branch tip
  git -C "$d" checkout -q --detach "$2"
  local got; got=$(git -C "$d" rev-parse HEAD)
  if [[ $2 =~ ^[0-9a-f]{40}$ && $got != "$2" ]]; then echo "build-jitpack-deps: $1 is at $got, not the pinned $2" >&2; exit 1; fi
  echo "$1 $got" >> "$WORK/SOURCES.txt"
}

NORMALIZE="$(cd "$(dirname "$0")" && pwd)/normalize-jar.py"
install() { # group artifact version jar [pom]
  local args=(-Dfile="$4" -DgroupId="$1" -DartifactId="$2" -Dversion="$3" -Dpackaging=jar -DlocalRepositoryPath="$OUT")
  if [[ -n "${5:-}" ]]; then args+=(-DpomFile="$5"); else args+=(-DgeneratePom=true); fi
  mvn -B -q install:install-file "${args[@]}" -Dmaven.repo.local="$M2"
  # also into the scratch repo, so later source builds resolve it
  args=("${args[@]/-DlocalRepositoryPath=$OUT/-DlocalRepositoryPath=$M2}")
  mvn -B -q install:install-file "${args[@]}" -Dmaven.repo.local="$M2"
}

# Maven-built jars carry build-time zip timestamps (and pom.properties dates), so normalize them
# like bitcoinj: any rebuild then gives the hash pinned in verification-metadata.xml.
norm() { python3 -I "$NORMALIZE" --maven "$1" "$WORK/$2-normalized.jar"; echo "$WORK/$2-normalized.jar"; }

repom() { # pom group artifact version -> rewritten pom on stdout (project coordinates only)
  python3 - "$@" <<'PY'
import sys, re
p, g, a, v = sys.argv[1:]
s = open(p).read()
head, sep, rest = s.partition('<dependencies>')
head = re.sub(r'<parent>.*?</parent>', '', head, flags=re.S)
def first(tag, val, txt):
    return re.sub(rf'(<project[^>]*>.*?)<{tag}>[^<]*</{tag}>', lambda m: m.group(1) + f'<{tag}>{val}</{tag}>', txt, count=1, flags=re.S)
for tag, val in (('groupId', g), ('artifactId', a), ('version', v)):
    head = first(tag, val, head) if f'<{tag}>' in head.split('<build>')[0] else head.replace('<modelVersion>4.0.0</modelVersion>', f'<modelVersion>4.0.0</modelVersion><{tag}>{val}</{tag}>', 1)
print(head + sep + rest)
PY
}

: > "$WORK/SOURCES.txt"

# jsocks (bisq-network) 8bfc68c
fetch bisq-network/jsocks 8bfc68c58d443b0ea03a8e8ec352e120fd020127 jsocks
(cd "$WORK/jsocks" && "${MVN[@]}" package)
V=8bfc68c58d443b0ea03a8e8ec352e120fd020127
repom "$WORK/jsocks/pom.xml" com.github.bisq-network jsocks $V > "$WORK/jsocks.pom"
install com.github.bisq-network jsocks $V "$(norm "$(ls "$WORK"/jsocks/target/*.jar | grep -v sources | head -1)" jsocks)" "$WORK/jsocks.pom"

# jtorctl (haveno-dex) d38f9e8
V=d38f9e8b9598dec3eeda8c6139bdfd66e27b8bd1
fetch haveno-dex/jtorctl $V jtorctl
(cd "$WORK/jtorctl" && "${MVN[@]}" package)
repom "$WORK/jtorctl/pom.xml" com.github.haveno-dex jtorctl $V > "$WORK/jtorctl.pom"
install com.github.haveno-dex jtorctl $V "$(norm "$(ls "$WORK"/jtorctl/target/*.jar | grep -v sources | head -1)" jtorctl)" "$WORK/jtorctl.pom"

# tor-binary at the commit netlayer bedaba080a names (haveno-dex/tor-binary c83cd02: Tor Browser 16.0.3, tor 0.4.9.17)
V=c83cd021c79c9249eb24811174fdabf3ded9daf0
TORBIN=(tor-binary-geoip tor-binary-linux-aarch64 tor-binary-linux32 tor-binary-linux64 tor-binary-macos tor-binary-macos-aarch64 tor-binary-windows)
if [[ $TOR_BINARY == real ]]; then
  bash "$(cd "$(dirname "$0")" && pwd)/build-tor-binary.sh" "$OUT" "$WORK/tor-binary"
  # also into the scratch repo, so the netlayer build below resolves them
  mkdir -p "$M2/com/github/haveno-dex" && cp -r "$OUT/com/github/haveno-dex/tor-binary" "$M2/com/github/haveno-dex/"
else
  echo "build-jitpack-deps: tor-binary-* are PLACEHOLDERS with no Tor (localhost test network only; TOR_BINARY=real for a release)" >&2
  mkdir -p "$WORK/torbin/META-INF"
  printf 'Cairnport placeholder for com.github.haveno-dex.tor-binary %s.\nNo Tor binary is included. Localhost test network only (see scripts/build-jitpack-deps.sh).\n' $V > "$WORK/torbin/META-INF/CAIRNPORT-PLACEHOLDER.txt"
  chmod 755 "$WORK/torbin/META-INF"; chmod 644 "$WORK/torbin/META-INF/CAIRNPORT-PLACEHOLDER.txt"
  (cd "$WORK/torbin" && export TZ=UTC && find . -exec touch -d '2026-11-17 00:00:00Z' {} + && rm -f "$WORK/torbin.jar" && zip -X -q -r "$WORK/torbin.jar" META-INF)
  for a in "${TORBIN[@]}"; do
    install com.github.haveno-dex.tor-binary $a $V "$WORK/torbin.jar"
  done
fi

# netlayer (haveno-dex) bedaba080a: tor, tor.native, tor.external (Tor Browser 16.0.3, tor 0.4.9.17)
V=bedaba080a
fetch haveno-dex/netlayer bedaba080a19b7ed5487a987e07cf92552904a23 netlayer
python3 - "$WORK/netlayer" <<'PY'
import sys, re, pathlib
root = pathlib.Path(sys.argv[1])
for p in root.rglob('pom.xml'):
    s = p.read_text()
    s = re.sub(r'<repository>\s*<id>jitpack[^<]*</id>.*?</repository>', '', s, flags=re.S)
    p.write_text(s)
PY
(cd "$WORK/netlayer" && "${MVN[@]}" install)
for m in tor tor.native tor.external; do
  jar=$(ls "$WORK/netlayer/$m/target/"*.jar | grep -v -e sources -e javadoc | head -1)
  # effective pom (parent dependencies and properties resolved), re-coordinated as jitpack names it
  (cd "$WORK/netlayer/$m" && mvn -B -q help:effective-pom -Doutput="$WORK/$m.eff.pom" -Dmaven.repo.local="$M2")
  python3 - "$WORK/$m.eff.pom" "$V" > "$WORK/$m.pom" <<'PY'
import sys, re
s = open(sys.argv[1]).read(); v = sys.argv[2]
s = re.sub(r'<parent>.*?</parent>', '', s, count=1, flags=re.S)
s = re.sub(r'<build>.*?</build>', '', s, count=1, flags=re.S)
s = re.sub(r'<(repositories|pluginRepositories|reporting)>.*?</\1>', '', s, flags=re.S)
s = re.sub(r'(<artifactId>(tor|tor\.native|tor\.external)</artifactId>\s*)<version>[^<]*</version>', lambda m: m.group(1) + f'<version>{v}</version>', s)
s = re.sub(r'(<modelVersion>4.0.0</modelVersion>\s*)<groupId>[^<]*</groupId>', r'\1<groupId>com.github.haveno-dex.netlayer</groupId>', s, count=1)
s = re.sub(r'<groupId>com.github.haveno-dex</groupId>(\s*<artifactId>tor)', r'<groupId>com.github.haveno-dex.netlayer</groupId>\1', s)
print(s)
PY
  install com.github.haveno-dex.netlayer $m $V "$(norm "$jar" "netlayer-$m")" "$WORK/$m.pom"
done

# jsonrpc4j (bisq-network) tag 1.6.0.bisq.1. Its Gradle 6 wrapper cannot run on Java 21, so it is
# compiled with Maven from a pom that mirrors build.gradle's dependencies (servlet/spring support optional).
fetch bisq-network/jsonrpc4j 1.6.0.bisq.1 jsonrpc4j
cat > "$WORK/jsonrpc4j/cairnport-pom.xml" <<'POM'
<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion>
  <groupId>com.github.bisq-network</groupId><artifactId>jsonrpc4j</artifactId><version>1.6.0.bisq.1</version>
  <properties><maven.compiler.release>8</maven.compiler.release><project.build.sourceEncoding>UTF-8</project.build.sourceEncoding><jackson.version>2.10.2</jackson.version><spring.version>4.3.26.RELEASE</spring.version></properties>
  <dependencies>
    <dependency><groupId>net.iharder</groupId><artifactId>base64</artifactId><version>2.3.9</version></dependency>
    <dependency><groupId>org.slf4j</groupId><artifactId>slf4j-api</artifactId><version>1.7.30</version></dependency>
    <dependency><groupId>com.fasterxml.jackson.core</groupId><artifactId>jackson-core</artifactId><version>${jackson.version}</version></dependency>
    <dependency><groupId>com.fasterxml.jackson.core</groupId><artifactId>jackson-databind</artifactId><version>${jackson.version}</version></dependency>
    <dependency><groupId>com.fasterxml.jackson.core</groupId><artifactId>jackson-annotations</artifactId><version>${jackson.version}</version></dependency>
    <dependency><groupId>commons-codec</groupId><artifactId>commons-codec</artifactId><version>1.10</version></dependency>
    <dependency><groupId>org.apache.httpcomponents</groupId><artifactId>httpcore-nio</artifactId><version>4.4.5</version></dependency>
    <dependency><groupId>javax.portlet</groupId><artifactId>portlet-api</artifactId><version>3.0.1</version><optional>true</optional></dependency>
    <dependency><groupId>javax.servlet</groupId><artifactId>javax.servlet-api</artifactId><version>4.0.1</version><optional>true</optional></dependency>
    <dependency><groupId>org.springframework</groupId><artifactId>spring-core</artifactId><version>${spring.version}</version><optional>true</optional></dependency>
    <dependency><groupId>org.springframework</groupId><artifactId>spring-context</artifactId><version>${spring.version}</version><optional>true</optional></dependency>
    <dependency><groupId>org.springframework</groupId><artifactId>spring-web</artifactId><version>${spring.version}</version><optional>true</optional></dependency>
    <dependency><groupId>org.springframework</groupId><artifactId>spring-webmvc</artifactId><version>${spring.version}</version><optional>true</optional></dependency>
  </dependencies>
  <!-- Maven's default compiler plugin (3.1) ignores maven.compiler.release and compiles with -source/-target 5,
       which Java 21 refuses. Pin a plugin version that honours release=8. -->
  <build><plugins><plugin><groupId>org.apache.maven.plugins</groupId><artifactId>maven-compiler-plugin</artifactId><version>3.13.0</version></plugin></plugins></build>
</project>
POM
(cd "$WORK/jsonrpc4j" && "${MVN[@]}" -f cairnport-pom.xml package)
install com.github.bisq-network jsonrpc4j 1.6.0.bisq.1 "$(norm "$WORK/jsonrpc4j/target/jsonrpc4j-1.6.0.bisq.1.jar" jsonrpc4j)" "$WORK/jsonrpc4j/cairnport-pom.xml"

# bitcoinj (bisq-network) 23ce3ee, core module published as com.github.bisq-network:bitcoinj
V=23ce3ee46df2fa3297dcceea98d93ed5ca028ade
fetch bisq-network/bitcoinj $V bitcoinj
(cd "$WORK/bitcoinj" && JITPACK=true ./gradlew -q --no-daemon -Pgroup=com.github.bisq-network -Pversion=$V -x test :bitcoinj-core:jar :bitcoinj-core:generatePomFileForMavenJavaPublication 2>/dev/null \
  || JITPACK=true ./gradlew -q --no-daemon -Pgroup=com.github.bisq-network -Pversion=$V -x test :core:jar :core:generatePomFileForMavenJavaPublication)
jar=$(ls "$WORK"/bitcoinj/core/build/libs/bitcoinj-core-*.jar | grep -v -e sources -e javadoc | head -1)
pom=$(ls "$WORK"/bitcoinj/core/build/publications/*/pom-default.xml | head -1)
repom "$pom" com.github.bisq-network bitcoinj $V > "$WORK/bitcoinj.pom"
# Gradle stamps build times into the jar, so two builds of the same commit differ only in zip timestamps. Rewrite it
# deterministically (sorted entries, fixed timestamp and permissions, same file bytes) so the pin can be reproduced.
python3 -I "$(cd "$(dirname "$0")" && pwd)/normalize-jar.py" "$jar" "$WORK/bitcoinj-normalized.jar"
install com.github.bisq-network bitcoinj $V "$WORK/bitcoinj-normalized.jar" "$WORK/bitcoinj.pom"

find "$OUT/com/github" -name '*.jar' | sort | xargs sha256sum | sed "s#$OUT/##" | tee "$WORK/JITPACK-REBUILD-SHA256SUMS"
cat "$WORK/SOURCES.txt"
