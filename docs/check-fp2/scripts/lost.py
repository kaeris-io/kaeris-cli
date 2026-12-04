"""Which findings vanished or appeared between two corpus.py runs, grouped by kind (digits -> N).

    python -I lost.py <before.json> <after.json>

`silenced=True`: the finding vanished and its (lang, key) has no finding left at all.
"""
import collections
import json
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
a = json.load(open(sys.argv[1], encoding="utf-8"))
b = json.load(open(sys.argv[2], encoding="utf-8"))
cls = collections.Counter()
ex = collections.defaultdict(list)
for n in sorted(a, key=lambda r: int(r[1:])):
    fa = collections.Counter(tuple(x) for x in a[n].get("all", []))
    fb = collections.Counter(tuple(x) for x in b[n].get("all", []))
    keys_b = {(lg, k) for lg, k, _m in fb}
    for (lg, k, m), c in (fa - fb).items():
        kind = (re.sub(r"\d+", "N", m)[:60], (lg, k) not in keys_b)
        cls[kind] += c
        if len(ex[kind]) < 2:
            ex[kind].append(f"{n} {lg}")
    for (lg, k, m), c in (fb - fa).items():
        kind = ("NEW " + re.sub(r"\d+", "N", m)[:60], False)
        cls[kind] += c
        if len(ex[kind]) < 2:
            ex[kind].append(f"{n} {lg}")
for (kind, sil), c in sorted(cls.items(), key=lambda x: -x[1]):
    print(f"{c:5}  silenced={sil!s:5}  {kind}  {ex[(kind, sil)]}")
