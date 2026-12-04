"""Run `kaeris check` in-process over a staged corpus of real projects, read-only.

    python -I corpus.py --kaeris <checkout | -> --study <raw_dir> --stage <stage_dir> --out <json>
                        [--examples <json>]

  --kaeris   a kaeris checkout to put first on sys.path, or `-` for the installed kaeris
             (a clean venv with the PyPI release you compare against).
  --study    the directory with one `<slug>.meta.json` per project: {"format": ..., "files": [...],
             "dropped_unreadable": [...]}.
  --stage    the directory with one `<slug>/` per project: `_src/<source file>` plus `<lang><ext>`.
  --out      per-project metrics and every finding, keyed R1..Rn in sorted slug order, so the
             output never carries a project name.
  --examples (optional, keep it local) the source and translation of every finding, same R keys.

Prints the totals as one JSON line. Compare two runs with cmp.py and lost.py.
"""
import argparse
import contextlib
import glob
import io
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("--kaeris", required=True)
ap.add_argument("--study", required=True)
ap.add_argument("--stage", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--examples")
a = ap.parse_args()
if a.kaeris != "-":
    sys.path.insert(0, a.kaeris)
os.environ["KAERIS_NO_UPDATE_CHECK"] = "1"
import kaeris  # noqa: E402
from kaeris import cli, detectors as det  # noqa: E402
print("kaeris", kaeris.__file__, kaeris.__version__, file=sys.stderr)

examples = []
cur = {}
_orig_sf = det.string_faults


def sf(src, tgt, lang, glossary=None):
    out = _orig_sf(src, tgt, lang, glossary)
    for f in out:
        examples.append({"repo": cur["r"], "lang": lang, "src": src, "tgt": tgt, "msg": f["msg"]})
    return out


det.string_faults = sf

res = {}
metas = sorted(glob.glob(os.path.join(a.study, "*.meta.json")))
for i, meta_p in enumerate(metas, 1):
    meta = json.load(open(meta_p, encoding="utf-8"))
    slug = os.path.basename(meta_p)[:-len(".meta.json")]
    r = f"R{i}"
    cur["r"] = r
    stage = os.path.join(a.stage, slug)
    src = glob.glob(os.path.join(stage, "_src", "*"))[0]
    if meta["format"] == "xcstrings":
        langs = list(meta["files"])
        ext = ".xcstrings"
    else:
        ext = os.path.splitext(src)[1]
        langs = [lg for lg in meta["files"] if lg not in meta.get("dropped_unreadable", [])
                 and os.path.isfile(os.path.join(stage, lg + ext))]
    args = ["check", "--source", src, "--langs", ",".join(langs), "--out", stage,
            "--pattern", "{lang}" + ext, "--json"]
    old = os.getcwd()
    os.chdir(stage)
    buf, ebuf = io.StringIO(), io.StringIO()
    code = 0
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(ebuf):
            code = cli.main(args) or 0
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
    finally:
        os.chdir(old)
    try:
        d = json.loads(buf.getvalue())
    except ValueError:
        res[r] = {"exit": code, "error": (ebuf.getvalue() or buf.getvalue())[:200]}
        continue
    faults = d.get("faults", [])
    ph_f = {(f["lang"], f.get("key")) for f in faults if "placeholder" in f["msg"]}
    empty = {(w["lang"], w.get("key")) for w in d.get("warnings", [])
             if w["msg"].startswith("empty translation")}
    phs = d.get("placeholder_issues", [])
    ph_only = [p for p in phs if (p["lang"], p["key"]) not in ph_f and (p["lang"], p["key"]) not in empty]
    res[r] = {
        "exit": code,
        "faults": len(faults),
        "exact": sum("exact-match" in f["msg"] for f in faults),
        "eq1": sum("exact-match branch =1 " in f["msg"] for f in faults),
        "exact_warn": sum("exact-match" in w["msg"] for w in d.get("warnings", [])),
        "num1": sum(f["msg"].startswith("number 1 appears") for f in faults),
        "num": sum(f["msg"].startswith("number ") for f in faults),
        "ph_issues": len(phs),
        "ph_only": len(ph_only),
        "all": [[f["lang"], f.get("key"), f["msg"]] for f in faults]
        + [[p["lang"], p["key"], "PH " + repr(sorted(p["missing"])) + repr(sorted(p["added"]))] for p in phs],
    }
json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
if a.examples:
    json.dump(examples, open(a.examples, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
tot = {k: sum(v.get(k, 0) for v in res.values() if isinstance(v.get(k, 0), int))
       for k in ("faults", "exact", "eq1", "exact_warn", "num", "num1", "ph_issues", "ph_only")}
tot["exit1"] = sum(1 for v in res.values() if v.get("exit") == 1)
tot["exit2_or_err"] = sum(1 for v in res.values() if v.get("exit") not in (0, 1) or "error" in v)
tot["repos"] = len(res)
print(json.dumps(tot))
