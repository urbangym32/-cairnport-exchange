"""Summarise evidence/phase5/results.jsonl into a per-trade table (Markdown) for the Phase 5 report.
Usage: python3 pilot_table.py > table.md"""
import collections
import json
import os
import re

import pilot

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "evidence", "phase5", "results.jsonl")
rows = [json.loads(l) for l in open(RES)]
by = collections.defaultdict(list)
for r in rows:
    m = None if "regress" in r["case"] else re.match(r"p(\d\d)-", r["case"])
    if m:
        by[int(m.group(1))].append(r)
    elif r["case"].startswith("t1-"):
        by[1].append(r)

print("| Trade | Kind | Amount (VEY) | Trade id | Deposits FCMP++ | Payout FCMP++ | Payout tx | Checks | Fail/observed rows | Result |")
print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
for n in range(1, 51):
    rs = by.get(n, [])
    kind = "clean (compat gate)" if n == 1 else pilot.kind_of(n)
    amt = 10.41 if n == 1 else pilot.amount_of(n)
    tids = [str(r["actual"]["trade"]) for r in rs if isinstance(r.get("actual"), dict) and r["actual"].get("trade")]
    tid = tids[-1] if tids else ""  # the attempt that completed
    dep = [r for r in rs if "deposit" in r["check"] and "is FCMP++" in r["check"]]
    pay = [r for r in rs if re.search(r"(payout|refund payout) \w+… is FCMP\+\+", r["check"])]
    paytx = re.search(r"payout (\w+)…", pay[-1]["check"]).group(1) if pay else ""
    bad = [r for r in rs if r["result"] in ("FAIL", "OBSERVED")]
    done = any("trade done" in r["check"] or r["check"].startswith("trade 1 completes") for r in rs if r["result"] == "PASS")
    print(f"| {n} | {kind} | {amt} | {tid[:8]} | {sum(r['result'] == 'PASS' for r in dep)}/{len(dep)} | "
          f"{sum(r['result'] == 'PASS' for r in pay)}/{len(pay)} | {paytx} | {sum(r['result'] == 'PASS' for r in rs)} pass | "
          f"{len(bad)} | {'completed' if done else 'NOT COMPLETED'} |")
