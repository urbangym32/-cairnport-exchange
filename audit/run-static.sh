#!/usr/bin/env bash
# Free static checks over the prepared source trees (see prepare-sources.sh). Writes one file per
# check plus SUMMARY.md with PASS / FAIL / REVIEW for each.
#
#   audit/run-static.sh WORKDIR [OUTDIR]
#
# Needs: gitleaks, osv-scanner, cargo-audit, semgrep, zizmor, jq on PATH (audit/setup-wsl.sh).
# Network: osv-scanner, cargo-audit and semgrep download their advisory / rule databases.
set -uo pipefail
W=$(cd "${1:?usage: run-static.sh WORKDIR [OUTDIR]}" && pwd)
KIT=$(cd "$(dirname "$0")/.." && pwd)
# The Cairnport code under test: the branch prepare-sources.sh checked out, else this checkout.
R=$KIT; [[ -d $W/cairnport-code ]] && R=$W/cairnport-code
OUT=${2:-$KIT/audit/results/$(date -u +%Y%m%d-%H%M%S)}
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
SUM=$OUT/SUMMARY.md
TREES=(haveno monero-java veylorah swap/core swap-xmr/core)
RUST_TREES=(swap/core swap-xmr/core)
fails=0

row() { # check result detail
  printf '| %s | %s | %s |\n' "$1" "$2" "$3" >> "$SUM"
  printf '%-34s %-7s %s\n' "$1" "$2" "$3"
  [[ $2 == FAIL ]] && fails=$((fails+1))
  return 0
}
need() { command -v "$1" >/dev/null || { row "$2" FAIL "tool '$1' not installed (run audit/setup-wsl.sh)"; return 1; }; }

{
  echo "# Cairnport static audit checks"
  echo
  echo "Run $(date -u +%FT%TZ) on cairnport-exchange $(git -C "$R" rev-parse --short HEAD)."
  echo
  sed 's/^/    /' "$W/SOURCES.txt" 2>/dev/null
  echo
  echo "| Check | Result | Detail |"
  echo "| --- | --- | --- |"
} > "$SUM"

# 1. Secrets in the Cairnport repository history (keys, passwords, seeds).
if need gitleaks "Secrets in git history"; then
  gitleaks git --no-banner --redact --config "$KIT/audit/gitleaks.toml" --report-format json --report-path "$OUT/gitleaks.json" "$R" > "$OUT/gitleaks.log" 2>&1
  n=$(jq length "$OUT/gitleaks.json" 2>/dev/null || echo "?")
  if [[ $n == 0 ]]; then row "Secrets in git history" PASS "gitleaks: 0 findings"
  else row "Secrets in git history" FAIL "gitleaks: $n findings, see gitleaks.json (each must be removed or shown to be test-only)"; fi
fi

# 2. Known vulnerabilities in dependencies (every lockfile osv-scanner understands).
if need osv-scanner "Known-vulnerable dependencies"; then
  for t in "${TREES[@]}"; do
    f=$OUT/osv-${t//\//-}.json
    osv-scanner scan source --recursive --format json --output-file "$f" "$W/$t" > "$OUT/osv-${t//\//-}.log" 2>&1
    rc=$?
    if [[ $rc -gt 1 && $rc -ne 128 ]] || ! jq -e .results "$f" >/dev/null 2>&1; then
      row "Dependencies: $t" FAIL "osv-scanner did not finish (exit $rc; needs internet to api.osv.dev), see $(basename "${f%.json}").log"; continue
    fi
    hi=$(jq '[.results[]?.packages[]?.groups[]? | select((.max_severity // "0" | tonumber? // 0) >= 7)] | length' "$f" 2>/dev/null || echo "?")
    all=$(jq '[.results[]?.packages[]?.groups[]?] | length' "$f" 2>/dev/null || echo "?")
    if [[ $hi == 0 ]]; then row "Dependencies: $t" PASS "osv-scanner: 0 High/Critical ($all lower or unscored)"
    else row "Dependencies: $t" FAIL "osv-scanner: $hi High/Critical of $all, see $(basename "$f")"; fi
  done
fi

# 3. Rust advisories (RustSec) for the swap engine and Portwallet.
if need cargo-audit "Rust advisories"; then
  for t in "${RUST_TREES[@]}"; do
    f=$OUT/cargo-audit-${t//\//-}.json
    (cd "$W/$t" && cargo audit --json > "$f" 2> "${f%.json}.log")
    if ! jq -e .vulnerabilities "$f" >/dev/null 2>&1; then row "RustSec: $t" FAIL "cargo-audit did not finish, see $(basename "${f%.json}").log"; continue; fi
    v=$(jq '.vulnerabilities.count' "$f" 2>/dev/null || echo "?")
    wn=$(jq '[.warnings[]?[]?] | length' "$f" 2>/dev/null || echo "?")
    # Advisories triaged in writing (docs/security/RUSTSEC-TRIAGE.md) are listed, one "ID crate@version" per
    # line, in docs/security/rustsec-accepted.txt of the checked code. Only an exact ID and crate version match
    # counts, so a new advisory or a changed version fails again until someone triages it.
    acc=$R/docs/security/rustsec-accepted.txt
    open=$(jq -r '.vulnerabilities.list[]? | "\(.advisory.id) \(.package.name)@\(.package.version)"' "$f" 2>/dev/null | sort -u \
      | { if [[ -f $acc ]]; then grep -vxF -f <(grep -v '^#' "$acc" | awk 'NF>=2{print $1" "$2}'); else cat; fi; } || true)
    n_open=$(printf '%s' "$open" | grep -c . || true)
    if [[ $v == 0 ]]; then row "RustSec: $t" PASS "cargo-audit: 0 vulnerabilities ($wn unmaintained/yanked warnings to note)"
    elif [[ $n_open == 0 ]]; then row "RustSec: $t" PASS "cargo-audit: $v vulnerabilities, all triaged in writing (docs/security/RUSTSEC-TRIAGE.md)"
    else row "RustSec: $t" FAIL "cargo-audit: $n_open of $v not triaged: $(printf '%s' "$open" | awk '{print $1}' | tr '\n' ' ')see $(basename "$f")"; fi
  done
fi

# 4. Semgrep on every file Cairnport's patches change (our code, not all of upstream).
if need semgrep "Semgrep on Cairnport changes"; then
  : > "$OUT/changed-files.txt"
  for t in haveno swap/core swap-xmr/core; do
    base=$(git -C "$W/$t" rev-list --max-parents=0 HEAD | tail -1)
    git -C "$W/$t" diff --name-only --diff-filter=AM "$base" HEAD | sed "s#^#$W/$t/#" >> "$OUT/changed-files.txt"
  done
  # Veylorah and monero-java are patched without commits: list the files the patches touch.
  for t in veylorah:patches/veylorah-fcmp monero-java:patches/monero-java; do
    grep -h '^+++ b/' "$R/${t#*:}"/0*.patch | sed "s#^+++ b/#$W/${t%%:*}/#" >> "$OUT/changed-files.txt"
  done
  sort -u -o "$OUT/changed-files.txt" "$OUT/changed-files.txt"
  grep -E '\.(java|kt|rs|cpp|cc|c|h|hpp|ts|tsx|js|py|sh|yml|yaml)$' "$OUT/changed-files.txt" | while read -r f; do [[ -f $f ]] && echo "$f"; done > "$OUT/semgrep-targets.txt"
  xargs -a "$OUT/semgrep-targets.txt" -d '\n' semgrep scan --metrics=off --quiet \
    --config p/default --config p/secrets --json --output "$OUT/semgrep.json" > "$OUT/semgrep.log" 2>&1
  if ! jq -e .results "$OUT/semgrep.json" >/dev/null 2>&1; then
    row "Semgrep on Cairnport changes" FAIL "semgrep did not finish (needs internet to semgrep.dev for rules), see semgrep.log"
  else
  e=$(jq '[.results[]? | select(.extra.severity=="ERROR")] | length' "$OUT/semgrep.json" 2>/dev/null || echo "?")
  w=$(jq '[.results[]? | select(.extra.severity!="ERROR")] | length' "$OUT/semgrep.json" 2>/dev/null || echo "?")
  nf=$(wc -l < "$OUT/semgrep-targets.txt")
  if [[ $e == 0 && $w == 0 ]]; then row "Semgrep on Cairnport changes" PASS "$nf files, 0 findings"
  elif [[ $e == 0 ]]; then row "Semgrep on Cairnport changes" REVIEW "$nf files, 0 ERROR, $w WARNING/INFO to triage in semgrep.json"
  else row "Semgrep on Cairnport changes" FAIL "$nf files, $e ERROR + $w other, see semgrep.json (each must be fixed or triaged as false positive)"; fi
  fi
fi

# 5. GitHub Actions workflow security (installer pipeline).
if need zizmor "GitHub Actions (zizmor)"; then
  zizmor --offline --format json "$R/.github/workflows" > "$OUT/zizmor.json" 2> "$OUT/zizmor.log"
  hi=$(jq '[.[]? | select(.determinations.severity=="High")] | length' "$OUT/zizmor.json" 2>/dev/null || echo "?")
  all=$(jq 'length' "$OUT/zizmor.json" 2>/dev/null || echo "?")
  if [[ $hi == 0 ]]; then row "GitHub Actions (zizmor)" PASS "0 High ($all lower to note)"
  else row "GitHub Actions (zizmor)" FAIL "$hi High of $all, see zizmor.json"; fi
fi

# 6. Repository self-tests that need no chain: Tor bundle signature check.
if bash "$R/swap/portwallet/test-fetch-tor.sh" > "$OUT/test-fetch-tor.log" 2>&1; then
  row "Tor bundle signature check test" PASS "swap/portwallet/test-fetch-tor.sh"
else row "Tor bundle signature check test" FAIL "see test-fetch-tor.log"; fi

{
  echo
  if [[ $fails == 0 ]]; then echo "**Overall: no FAIL.** Triage any REVIEW rows before the audit."
  else echo "**Overall: $fails FAIL.** Fix or triage each before the audit."; fi
  echo
  echo "PASS = meets the audit plan's criterion. FAIL = must be fixed or shown to be a false positive in writing. REVIEW = no blocker, but a person must read the findings."
} >> "$SUM"
echo; echo "Summary: $SUM"
exit $(( fails > 0 ))
