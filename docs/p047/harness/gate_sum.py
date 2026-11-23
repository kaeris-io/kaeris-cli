"""gate_sum.py <dir with diff_gate chunk reports> : the round-6 gate in one table.

The gate ran in chunks (one Bash call is at most ten minutes; servers live only while a chunk
runs). Per mode: cells, runs, intended, unintended, HTTP 500s per server summed over the mode's
chunks. A failure mode is proven when each of the three servers answered at least one HTTP 500
over the mode (a chunk of .po files can rightly see none: 0.2.46 makes no second request there,
and neither does 0.2.47 now); the chunk's own `proof` row is replaced by that sum. Rows of a chunk
part that was rerun are taken from the rerun (SUPERSEDED).
"""
import collections
import json
import os
import re
import sys

# file -> substring of the rows taken from a rerun instead (and the rerun's file)
SUPERSEDED = {"b40-missfold+after1-full3.txt": (" nested ", "b40-missfold+after1-full3b-nested.txt")}

d = sys.argv[1]
modes = collections.OrderedDict()
red_rows = []
for name in sorted(os.listdir(d)):
    if not name.endswith(".txt"):
        continue
    text = open(os.path.join(d, name), encoding="utf-8").read()
    total = re.search(r"^TOTAL (\d+) cells \+ (\d+) runs .*?(\d+) intended, (\d+) unintended", text, re.M)
    mode = re.search(r"^## mode (\S+)", text, re.M)
    if not total or not mode:
        print(f"!! {name}: incomplete (no TOTAL) - not counted")
        continue
    m = modes.setdefault(mode.group(1), {"chunks": [], "cells": 0, "runs": 0, "intended": 0,
                                         "red": 0, "500": collections.Counter(), "order": 0})
    m["chunks"].append(name)
    m["cells"] += int(total.group(1))
    m["runs"] += int(total.group(2))
    m["intended"] += int(total.group(3))
    oc = re.search(r"old client -> new server: (\d+) comparisons, (\d+) differences", text)
    m.setdefault("old", [0, 0])
    if oc:
        m["old"][0] += int(oc.group(1))
    order = re.search(r"another key order.*?: (\d+)", text)
    m["order"] += int(order.group(1)) if order else 0
    sup = SUPERSEDED.get(name)
    for line in text.splitlines():
        if line.startswith("  [RED]") and " proof " not in line:
            if sup and sup[0] in line:
                continue
            m["red"] += 1
            m["old"][1] += " on~" in line
            red_rows.append(f"{name}: {line.strip()[:300]}")
        p = re.match(r"^# \S+: HTTP 500 answered: (\{.*\})", line)
        if p:
            m["500"].update(json.loads(p.group(1)))

print(f"# round-6 diff gate, {sum(len(m['chunks']) for m in modes.values())} chunk reports in {d}")
tot = collections.Counter()
proof_red = []
for mode, m in modes.items():
    fail = "fail500" in mode
    proven = (all(m["500"].get(p, 0) > 0 for p in ("nn", "on", "op")) if fail else None)
    if fail and not proven:
        proof_red.append(mode)
    print(f"{mode:24} chunks {len(m['chunks']):2}  cells {m['cells']:4}  runs {m['runs']:3}  "
          f"intended {m['intended']:3}  unintended {m['red']:2}  order-only {m['order']:3}"
          + (f"  HTTP 500 nn/on/op {m['500'].get('nn', 0)}/{m['500'].get('on', 0)}/"
             f"{m['500'].get('op', 0)} {'proven' if proven else 'NOT PROVEN'}" if fail else ""))
    for k in ("cells", "runs", "intended", "red"):
        tot[k] += m[k]
    tot["old"] += m["old"][0]; tot["olddiff"] += m["old"][1]
print()
for r in red_rows:
    print("RED " + r)
for mode in proof_red:
    print(f"RED {mode}: no HTTP 500 on some server over the whole mode")
print(f"# old client -> new server: {tot['old']} comparisons, {tot['olddiff']} differences "
      "(rows of a rerun chunk part taken from the rerun)")
print(f"TOTAL {tot['cells']} cells + {tot['runs']} runs, {tot['intended']} intended, "
      f"{tot['red'] + len(proof_red)} unintended")
