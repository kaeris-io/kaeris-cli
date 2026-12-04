"""Totals and per-project deltas of two corpus.py runs (projects are R1..Rn).

    python -I cmp.py <before.json> <after.json>
"""
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")
a = json.load(open(sys.argv[1], encoding="utf-8"))
b = json.load(open(sys.argv[2], encoding="utf-8"))
names = sorted(a, key=lambda r: int(r[1:]))
assert names == sorted(b, key=lambda r: int(r[1:])), "project sets differ"
KEYS = ["faults", "exact", "eq1", "exact_warn", "num", "num1", "ph_issues", "ph_only"]
print(f"{'metric':12} {'before':>8} {'after':>8} {'delta':>8}")
for k in KEYS:
    sa = sum(a[n].get(k, 0) for n in names)
    sb = sum(b[n].get(k, 0) for n in names)
    print(f"{k:12} {sa:8} {sb:8} {sb - sa:8}")
ea = sum(1 for n in names if a[n].get("exit") == 1)
eb = sum(1 for n in names if b[n].get("exit") == 1)
print(f"{'exit1 repos':12} {ea:8} {eb:8} {eb - ea:8}")
print("exit 1 -> 0:", [n for n in names if a[n].get("exit") == 1 and b[n].get("exit") != 1])
print("exit 0 -> 1:", [n for n in names if a[n].get("exit") != 1 and b[n].get("exit") == 1])
print("projects with any metric up:")
for n in names:
    up = {k: (a[n].get(k, 0), b[n].get(k, 0)) for k in KEYS if b[n].get(k, 0) > a[n].get(k, 0)}
    if up:
        print(f"  {n}", up)
