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
javac -cp "$JAR" -d "$W" tests/phase4/HookChecks.java 2>&1 | grep -v JAVA_TOOL_OPTIONS
props=$(grep -oE '"cairnport\.test\.[A-Za-z]+"' tests/phase4/HookChecks.java | sort -u | tr -d '"' | sed 's/$/=true/; s/^/-D/' | tr '\n' ' ')
props="$props -Dcairnport.test.relayOnlyDeposit=maker -Dcairnport.test.submitFault=permanent:1 -Dcairnport.test.delayDepositRequestSec=5"
hk() { java $props -cp "$JAR:$W" HookChecks "$@" 2>&1 | sed "s/\x1b\[[0-9;]*m//g" | grep -o 'enabled=.*'; }
OFF="enabled=false values=0/19 relayOnly=null submitFault=none delaySec=0"
check "XMR_MAINNET with a testnet daemon: every hook ignored" "$(hk XMR_MAINNET TESTNET)" "$OFF"
check "XMR_STAGENET with a testnet daemon: every hook ignored" "$(hk XMR_STAGENET TESTNET)" "$OFF"
check "XMR_LOCAL with a testnet daemon: every hook ignored" "$(hk XMR_LOCAL TESTNET)" "$OFF"
check "VEY_TESTNET with a MAINNET daemon: every hook ignored" "$(hk VEY_TESTNET MAINNET)" "$OFF"
check "VEY_TESTNET with a STAGENET daemon: every hook ignored" "$(hk VEY_TESTNET STAGENET)" "$OFF"
check "VEY_TESTNET, MAINNET daemon then a testnet report: still ignored" "$(hk VEY_TESTNET MAINNET TESTNET)" "$OFF"
check "VEY_TESTNET before any daemon answered: every hook ignored" "$(hk VEY_TESTNET none)" "$OFF"
check "VEY_TESTNET with a testnet daemon: hooks work (control)" "$(hk VEY_TESTNET TESTNET)" "enabled=true values=19/19 relayOnly=maker submitFault=thrown delaySec=5"
log=$(java $props -cp "$JAR:$W" HookChecks XMR_MAINNET TESTNET 2>&1 | grep -c 'IGNORED')
check "ignored hooks are logged" "logged=$log" "logged="
[[ "$log" -ge 1 ]] || { echo "FAIL     no IGNORED log line"; status=1; }
javac -cp "$JAR" -d "$W/rc" tests/phase4/recordcheck/haveno/core/trade/cairnport/RecordChecks.java 2>&1 | grep -v JAVA_TOOL_OPTIONS
java -cp "$JAR:$W/rc" haveno.core.trade.cairnport.RecordChecks 2>&1 | grep -E '^(PASS|FAIL)' || status=1
java -cp "$JAR:$W/rc" haveno.core.trade.cairnport.RecordChecks >/dev/null 2>&1 || status=1
exit $status
