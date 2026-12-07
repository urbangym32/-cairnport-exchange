#!/usr/bin/env bash
# Review of f6b3f44: (1) no Haveno source reads a cairnport.test.* property except through CairnportTestHooks, and every
# hook name in the source is in HookChecks.HOOKS; (2) with every hook set, the built jar ignores them all on any network
# but VEY_TESTNET, with a mainnet daemon, or before a daemon answered; they work only on VEY_TESTNET with a testnet daemon.
set -uo pipefail
cd "$(dirname "$0")/../.."
JAR=${JAR:-build/haveno/daemon.jar}
SRC=${HAVENO_SRC:-/home/claude/up/haveno}
status=0
check() { if [[ "$2" == *"$3"* ]]; then echo "PASS     $1"; else echo "FAIL     $1 got: $2"; status=1; fi; }
reads=$(grep -rnE '(System\.getProperty|System\.getProperties|Boolean\.getBoolean|Long\.getLong|Integer\.getInteger)\("cairnport\.test\.' --include=*.java "$SRC"/*/src/main | grep -v '/CairnportTestHooks.java:' || true)
check "source: no cairnport.test.* read outside CairnportTestHooks" "count=$(printf '%s' "$reads" | grep -c . || true) $reads" "count=0"
names=$(grep -rhoE '"cairnport\.test\.[A-Za-z]+"' --include=*.java "$SRC"/*/src/main | sort -u | tr -d '"')
missing=""; for n in $names; do grep -q "\"$n\"" tests/phase4/HookChecks.java || missing="$missing $n"; done
check "source: every hook name is covered by HookChecks ($(echo $names | wc -w) names)" "missing=[$missing]" "missing=[]"
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
# 0035 (CR F9, AppSec N4): the same checks on the bytecode of the jar under test, not only its source. Every constant
# "cairnport.test.*" in a Haveno class must be passed straight to CairnportTestHooks.get*, and be listed in HookChecks.
mkdir -p "$W/x"; (cd "$W/x" && unzip -q -o "$OLDPWD/$JAR" 'haveno/*' 2>/dev/null || unzip -q -o "$JAR" 'haveno/*')
bc=$(python3 - "$W/x" tests/phase4/HookChecks.java <<'PY'
import os, re, subprocess, sys
root, hooks_src = sys.argv[1], open(sys.argv[2]).read()
listed = set(re.findall(r'"(cairnport\.test\.[A-Za-z]+)"', hooks_src))
classes = []
for d, _, fs in os.walk(root):
    for f in fs:
        if f.endswith(".class"):
            p = os.path.join(d, f)
            if b"cairnport.test." in open(p, "rb").read():
                classes.append(p)
bad, names = [], set()
for c in classes:
    rel = os.path.relpath(c, root)
    out = subprocess.run(["javap", "-c", "-p", c], capture_output=True, text=True).stdout.splitlines()
    for i, line in enumerate(out):
        m = re.search(r'// String (cairnport\.test\.[A-Za-z.]*)', line)
        if not m:
            continue
        if rel.endswith("CairnportTestHooks.class"):
            continue  # the gate itself (its prefix constant)
        names.add(m.group(1))
        follow = " ".join(out[i + 1:i + 5])
        if "haveno/core/trade/cairnport/CairnportTestHooks.get" not in follow:
            bad.append(f"{rel}: {m.group(1)} not passed to CairnportTestHooks")
    if rel.endswith("CairnportTestHooks.class"):
        continue
    # 0035 (AppSec P6): every cairnport.test.* text in the constant pool (including string-concat recipes in the
    # BootstrapMethods arguments) must be a complete hook name that the code above attributed to a guarded read.
    found = {m.group(1) for line in out for m in [re.search(r'// String (cairnport\.test\.[A-Za-z.]*)', line)] if m}
    pool = subprocess.run(["javap", "-v", "-p", c], capture_output=True, text=True).stdout
    for u in sorted(set(re.findall(r'= Utf8\s+(\S*cairnport\.test\.\S*)', pool))):
        if u not in found:
            bad.append(f"{rel}: constant {u!r} is not a guarded hook read")
    if not found:
        bad.append(f"{rel}: contains cairnport.test. but no hook name was attributed")
missing = sorted(n for n in names if n not in listed)
print(f"classes={len(classes)} names={len(names)} unguarded={len(bad)} unlisted={len(missing)}", "; ".join(bad + missing))
PY
)
check "jar bytecode: every cairnport.test.* constant goes straight to CairnportTestHooks and is listed ($bc)" "$bc" "unguarded=0 unlisted=0"
javac -cp "$JAR" -d "$W" tests/phase4/HookChecks.java 2>&1 | grep -v JAVA_TOOL_OPTIONS
props=$(grep -oE '"cairnport\.test\.[A-Za-z]+"' tests/phase4/HookChecks.java | sort -u | tr -d '"' | sed 's/$/=true/; s/^/-D/' | tr '\n' ' ')
props="$props -Dcairnport.test.relayOnlyDeposit=maker -Dcairnport.test.submitFault=permanent:1 -Dcairnport.test.delayDepositRequestSec=5"
hk() { java $props -cp "$JAR:$W" HookChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -o 'enabled=.*'; }
OFF="enabled=false values=0/25 relayOnly=null submitFault=none delaySec=0"
check "XMR_MAINNET with a testnet daemon: every hook ignored" "$(hk XMR_MAINNET TESTNET)" "$OFF"
check "XMR_STAGENET with a testnet daemon: every hook ignored" "$(hk XMR_STAGENET TESTNET)" "$OFF"
check "XMR_LOCAL with a testnet daemon: every hook ignored" "$(hk XMR_LOCAL TESTNET)" "$OFF"
check "VEY_TESTNET with a MAINNET daemon: every hook ignored" "$(hk VEY_TESTNET MAINNET)" "$OFF"
check "VEY_TESTNET with a STAGENET daemon: every hook ignored" "$(hk VEY_TESTNET STAGENET)" "$OFF"
check "VEY_TESTNET, MAINNET daemon then a testnet report: still ignored" "$(hk VEY_TESTNET MAINNET TESTNET)" "$OFF"
# 0036 (Code Reviewer R5, AppSec P5): safety settings are loosened only on VEY_TESTNET after Config exists
javac -cp "$JAR" -d "$W" tests/phase4/SettingsChecks.java 2>&1 | grep -v JAVA_TOOL_OPTIONS
sc() { java -Dcs.lower=1 -Dcs.upper=99 -Dcs.flag=false -cp "$JAR:$W" SettingsChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -o "settings .*"; }
sch() { java -Dcairnport.testHarness=true -Dcs.lower=1 -Dcs.upper=99 -Dcs.flag=false -cp "$JAR:$W" SettingsChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -o "settings .*"; }
# security pass (SEC-A4 L3): loosening needs the explicit test-harness switch as well as VEY_TESTNET
check "safety settings: without -Dcairnport.testHarness=true nothing is loosened, even on VEY_TESTNET" "$(sc XMR_STAGENET)" "settings before-config=10/5/true testnet=10/5/true other=10/5/true"
check "safety settings: kept before Config, loosened on VEY_TESTNET with the harness switch, kept on XMR_STAGENET and XMR_MAINNET" "$(sch XMR_STAGENET) $(sch XMR_MAINNET | grep -o "other=.*")" "settings before-config=10/5/true testnet=1/99/false other=10/5/true other=10/5/true"
# 0036 (review R2/P2): the maker accepting a take, the arbitrator joining a trade or signing an offer, and offer
# republishing call the witness policy. Static check of the jar: on the isolated testnet the startup republish waits
# for an external price feed that does not exist there, so these paths cannot be reached live (s20 makerpolicy)
pol=$( (cd "$W/x" && for c in haveno/core/trade/TradeManager haveno/core/offer/OpenOfferManager; do javap -c -p $c.class 2>/dev/null | awk '/^  [a-z].*\(/{m=$0} /CairnportTradeSafety.checkWitnessPolicy/{print m}' | grep -oE '(handleInitTradeRequest|handleSignOfferRequest|preventedFromPublishing)'; done) | sort | uniq -c | xargs)
check "witness policy called on the maker and arbitrator paths and before republishing ($pol)" "$pol" "2 handleInitTradeRequest 1 handleSignOfferRequest 1 preventedFromPublishing"
check "VEY_TESTNET before any daemon answered: every hook ignored" "$(hk VEY_TESTNET none)" "$OFF"
check "VEY_TESTNET with a testnet daemon: hooks work (control)" "$(hk VEY_TESTNET TESTNET)" "enabled=true values=25/25 relayOnly=maker submitFault=thrown delaySec=5"
log=$(java $props -cp "$JAR:$W" HookChecks XMR_MAINNET TESTNET 2>&1 | grep -c 'IGNORED')
check "ignored hooks are logged" "logged=$log" "logged="
[[ "$log" -ge 1 ]] || { echo "FAIL     no IGNORED log line"; status=1; }
javac -cp "$JAR" -d "$W/rc" tests/phase4/recordcheck/haveno/core/trade/cairnport/RecordChecks.java 2>&1 | grep -v JAVA_TOOL_OPTIONS
java -cp "$JAR:$W/rc" haveno.core.trade.cairnport.RecordChecks 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -E '^(PASS|FAIL)' || status=1
java -cp "$JAR:$W/rc" haveno.core.trade.cairnport.RecordChecks >/dev/null 2>&1 || status=1
exit $status
