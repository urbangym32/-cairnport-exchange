#!/usr/bin/env python3
"""Print a Markdown summary of a results.jsonl file: one row per (run, case) with
PASS / FAIL / OBSERVED / EXPECTED_REFUSAL counts, then every FAIL, OBSERVED and EXPECTED_REFUSAL row in full (truncated).
Nothing is filtered out: earlier failing runs are listed alongside later passes.

usage: python3 -I tests/summarise_results.py evidence/phase4/results.jsonl [more.jsonl ...]
"""
import collections
import json
import sys


def rows(path):
    with open(path) as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield n, json.loads(line)
            except ValueError:
                yield n, {"run": "?", "case": f"unparseable line {n}", "result": "FAIL"}


def label(r):
    res = r.get("result")
    return "OBSERVED" if r.get("observed") and res == "PASS" else res


for path in sys.argv[1:]:
    counts = collections.OrderedDict()
    notable = []
    for n, r in rows(path):
        key = (str(r.get("run")), str(r.get("case")).split(":")[0])
        counts.setdefault(key, collections.Counter())[label(r)] += 1
        if label(r) in ("FAIL", "OBSERVED", "EXPECTED_REFUSAL"):
            what = r.get("check") or r.get("case")
            actual = json.dumps(r.get("actual"), default=str)
            notable.append(f"| {n} | {r.get('run')} | {label(r)} | {what} | {actual[:300]} |")
    print(f"### {path}\n")
    print("| Run | Case | PASS | FAIL | OBSERVED | EXPECTED_REFUSAL |\n| --- | --- | --- | --- | --- | --- |")
    for (run, case), c in counts.items():
        print(f"| {run} | {case} | {c['PASS']} | {c['FAIL']} | {c['OBSERVED']} | {c['EXPECTED_REFUSAL']} |")
    print("\nFAIL, OBSERVED and EXPECTED_REFUSAL rows (line number in the file, actual value truncated):\n")
    print("| Line | Run | Result | Check | Actual |\n| --- | --- | --- | --- | --- |")
    print("\n".join(notable) if notable else "| - | - | - | none | - |")
    print()
