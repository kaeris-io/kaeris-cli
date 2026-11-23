"""diff_gate.py: the differential gate of P0.2.47 (rounds 5-6). Every cell is run and compared:

  new -> new     this kaeris-cli tree      ->  this i18n_tool branch (plurals=cldr)
  046 -> prod    kaeris-cli d5535f0 (0.2.46) ->  i18n_tool 94114a89 (production)
  046 -> new     kaeris-cli d5535f0 (0.2.46) ->  this i18n_tool branch (an old client, no field)

What is compared per cell (format x stub mode x language): the language's file, byte for byte;
`kaeris check --json` of 0.2.46 and of this tree on it (exit code, faults, missing/extra keys,
warnings); and per run the exit code of translate and the characters charged (the receipt's
metered count). `--only-new` (the GitHub Action's mode) is run on JSON twice from an empty target,
and once more by this tree on the target 0.2.46 left (the upgrade), then again.

  046 -> new  vs  046 -> prod: must be the same in everything. Any difference is red.
  new -> new  vs  046 -> prod: a difference is green only when it is one of INTENDED below and
                               passes that entry's guard; every other difference is red.

Round 6 (critic round 5): the servers run with production's MAX_RETRIES=3 and provider breaker
(3 failures in a row trip it; its cooldown is 2 s instead of 60 so one cell's trip does not reach
the next, and every run of a failure mode waits it out). `--batch-size` (BATCH_SIZE of the
servers; 3 by default) makes a language send several requests even on these small files. Failure
modes where several languages fail at once and only some of their requests would (fail500burst,
the `+fail500after1` modes) run one language per run: several languages trip the breaker in
whatever order their requests land, not repeatable. fail500once (one request of the run) and
fail500after1 alone (every language fails) give the same result in any order and run as the
model modes do. The gate counts the stub's HTTP 500s: a failure mode in which
any of the three servers saw none is red. A mode `a+b` is the stub's flags a and b together
(`missfold+fail500after1`: the model leaves the plurals out and the provider fails after a
language's first request). Intended differences also pass content guards (see classify).

Key order: with several batches per language, production itself writes a JSON/YAML file's keys in
the order its batches come back (r6/prod-json-order-nondeterministic-batch3.txt: 046->prod twice,
same input, other order). Such a pair, same keys and values in another order, is "same" with the
note `order` and counted on its own line; at --batch-size 40 (one batch) there must be none.

The modes of round 6, in two invocations (the servers' BATCH_SIZE is fixed per invocation):
  --batch-size 3:  the 11 model modes, fail500once (every run's first request fails once, the
                   retry answers), fail500burst:1 (every language's second request fails once),
                   fail500after1 (every request after a language's first fails: a hard outage)
  --batch-size 40: normal, echo:file+fail500after1, missfold+fail500after1 - one request per
                   language, as the critic's s20; a second request exists only where the model
                   misbehaves, and 0.2.47 must make exactly the requests 0.2.46 makes

usage: python diff_gate.py --prod <i18n_tool at 94114a89> --cli046 <kaeris-cli at d5535f0>
                           [--server <i18n_tool branch>] [--runs <dir>] [--out <report.txt>]
                           [--modes m1,m2] [--formats f1,f2] [--no-only-new] [--port-base N]

Servers and the stub run only while the gate runs (three uvicorns, three stubs, each stopped by
its own PID at the end). The model is the offline stub (gate_stub.py): $0, no key.
"""
import argparse
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
CLI_NEW = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
RUN_CLI = os.path.join(HERE, "run_cli.py")
GATE_CHECK = os.path.join(HERE, "gate_check.py")
STUB = os.path.join(HERE, "gate_stub.py")
DEFAULT_SERVER = r"C:\Users\Inzagi\projects\kaeris\i18n_tool\.claude\worktrees\plural-translate-1121"
VENV_PY = r"C:\Users\Inzagi\projects\kaeris\i18n_tool\.venv\Scripts\python.exe"
PORT_NAMES = ("stub-nn", "stub-on", "stub-op", "nn", "on", "op")
PORTS = {}           # set from --port-base (six ports)
PAIRS = {"nn": ("new", "nn"), "op": ("046", "op"), "on": ("046", "on")}

LANGS = ["de", "pl", "ru", "ar", "lv", "he", "ja", "zh", "ko"]
LANG_RUNS = (LANGS[:5], LANGS[5:])
REFUSED = "cy"          # not one of the server's languages: refused alike, run on its own
MODES = ["normal", "dropzero", "drop:zero", "drop:one", "drop:two", "drop:few", "drop:many",
         "hashall", "missfold", "echo:file", "empty", "fail500once", "fail500burst:1", "fail500after1"]
FAIL_MODES = ("fail500",)       # a mode holding this: one language per run, its 500s counted
BREAKER_COOLDOWN = 2.0          # UPSTREAM_COOLDOWN_SEC of the gate's servers (production: 60)
RETRY_SLEEPS = 7.0              # the server's retry delays (2 s, 4 s): a tripped run's leftovers
# The categories of a target .po's msgstr slots, in slot order (the server's _PO_SLOT_CATS)
PO_SLOTS = {"de": ["one", "other"], "pl": ["one", "few", "many"], "ru": ["one", "few", "many"],
            "ar": ["zero", "one", "two", "few", "many", "other"], "lv": ["zero", "one", "other"],
            "he": ["one", "two", "other"], "ja": ["other"], "zh": ["other"], "ko": ["other"]}
MARK = {"zero": " ze", "two": " tw", "few": " fe", "many": " ma"}   # the stub's word for a form

HEAD = ('msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n'
        '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n"Language: en\\n"\n\n')


def _po(*entries):
    out = [HEAD]
    for flag, one, other in entries:
        out.append((f"#, {flag}\n" if flag else "") + f'msgid "{one}"\n' +
                   (f'msgid_plural "{other}"\nmsgstr[0] ""\nmsgstr[1] ""\n\n' if other is not None
                    else 'msgstr ""\n\n'))
    return "".join(out)


# The placeholder styles of the brief, each where its format has it: {{count}}, {{ count }},
# {{count, number}}, %d, %(count)s / %(count)d, {count}, %{count}, a `#` of the source's own, a
# second placeholder every form shares, a singular without the number, an ordinal set, `_zero`.
FORMATS = {
    "i18next": ("en.json", "json", json.dumps({
        "title": "Inbox",
        "cart_zero": "Your cart is empty", "cart_one": "{{count}} item in your cart",
        "cart_other": "{{count}} items in your cart",
        "msg_one": "One message from {{name}}", "msg_other": "{{count}} messages from {{name}}",
        "num_one": "{{count, number}} file", "num_other": "{{count, number}} files",
        "post_one": "{{count}} post in #general", "post_other": "{{count}} posts in #general",
        "in_one": "{{count}} item in {{folder}}", "in_other": "{{count}} items in {{folder}}",
        "sp_one": "{{ count }} day", "sp_other": "{{ count }} days",
        "place_ordinal_one": "{{count}}st place", "place_ordinal_two": "{{count}}nd place",
        "place_ordinal_few": "{{count}}rd place", "place_ordinal_other": "{{count}}th place",
    }, ensure_ascii=False, indent=2)),
    "nested": ("en.json", "json", json.dumps({"inbox": {
        "title": "Inbox",
        "box": {"zero": "Nothing here", "one": "{{count}} box", "other": "{{count}} boxes"},
        "msg": {"one": "One message from {{name}}", "other": "{{count}} messages from {{name}}"},
        "post": {"one": "{{count}} post in #general", "other": "{{count}} posts in #general"},
        "num": {"one": "{{count, number}} file", "other": "{{count, number}} files"},
    }}, ensure_ascii=False, indent=2)),
    "rails": ("en.yml", "yaml", (
        'en:\n  title: "Inbox"\n'
        '  cart:\n    zero: "Your cart is empty"\n    one: "%{count} item"\n    other: "%{count} items"\n'
        '  msg:\n    one: "One message from %{name}"\n    other: "%{count} messages from %{name}"\n'
        '  post:\n    one: "%{count} post in #general"\n    other: "%{count} posts in #general"\n'
        '  file:\n    one: "%{count} file"\n    other: "%{count} files"\n')),
    "po-printf": ("en.po", "po", _po(
        ("c-format", "%d file", "%d files"), ("c-format", "One message", "%d messages"),
        ("c-format", "One message from %s", "%d messages from %s"),
        ("c-format", "%d post in #general", "%d posts in #general"),
        ("c-format", "%1$d of %2$s page", "%1$d of %2$s pages"), (None, "Inbox", None))),
    "po-python": ("en.po", "po", _po(
        ("python-format", "%(count)d file", "%(count)d files"),
        ("python-format", "One file", "%(count)s files"),
        ("python-format", "One message from %(name)s", "%(count)d messages from %(name)s"),
        ("python-format", "%(count)s post in #general", "%(count)s posts in #general"),
        ("python-format", "%(num)d page", "%(num)d pages"), (None, "Inbox", None))),
    "po-brace": ("en.po", "po", _po(
        ("python-brace-format", "{count} cat", "{count} cats"),
        ("python-brace-format", "One file", "{count} files"),
        ("python-brace-format", "One message from {name}", "{count} messages from {name}"),
        ("python-brace-format", "{count} post in #general", "{count} posts in #general"),
        (None, "Inbox", None))),
    "android": ("res/values/strings.xml", "xml", (
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <string name="title">Inbox</string>\n'
        '    <plurals name="files">\n        <item quantity="one">%d file</item>\n'
        '        <item quantity="other">%d files</item>\n    </plurals>\n'
        '    <plurals name="msgs">\n        <item quantity="one">One message</item>\n'
        '        <item quantity="other">%d messages</item>\n    </plurals>\n'
        '    <plurals name="in">\n        <item quantity="one">%1$d file in %2$s</item>\n'
        '        <item quantity="other">%1$d files in %2$s</item>\n    </plurals>\n'
        '    <plurals name="post">\n        <item quantity="one">%d post in #general</item>\n'
        '        <item quantity="other">%d posts in #general</item>\n    </plurals>\n</resources>\n')),
    "fluent": ("en.ftl", "ftl", (
        'title = Inbox\nfiles = { $count ->\n    [one] { $count } file\n   *[other] { $count } files\n}\n'
        'msgs = { $count ->\n    [one] One message\n   *[other] { $count } messages\n}\n'
        'post = { $count ->\n    [one] { $count } post in #general\n   *[other] { $count } posts in #general\n}\n')),
    "icu-json": ("en.json", "json", json.dumps({
        "title": "Inbox",
        "files": "{count, plural, one {# file} other {# files}}",
        "msg": "{count, plural, =0 {No messages} one {One message from {name}} other {# messages from {name}}}",
        "items": "{n, plural, one {{n} item} other {{n} items}}",
    }, ensure_ascii=False, indent=2)),
}
ONLY_NEW_FORMATS = ("i18next", "nested", "icu-json")

# Differences that are the package, each with its reason and the guard it must pass (see
# classify). Nothing else may differ.
INTENDED = {
    "cldr-forms": "a JSON/YAML plural set gets the forms its target language needs that the source "
                  "lacks (pl/ru few+many, ar zero..many, lv zero, he two): new keys beside the set, "
                  "the set's own forms written from the one folded answer. Guard: only keys of "
                  "plural sets differ, no key is lost, check 0.2.46 and 0.2.47 report nothing the "
                  "0.2.46 file did not have",
    "po-slots": "a .po plural entry laid out slot by slot in the target's Plural-Forms order "
                "(pl msgstr[2] is the many form; ja/zh/ko one slot = the plural form where a lone "
                "%d lets check take it). Guard: header and every non-plural entry byte-identical, "
                "check 0.2.47 and check 0.2.46 report nothing new (round 6: no po-single-slot-046 - "
                "Arabic/Hebrew with a count go as 0.2.46), and the content guard",
    "content guard (round 6, on cldr-forms and po-slots)": "no plural key or slot that 0.2.46 "
                "translated is English (equal to a source form) in the new file, and each holds "
                "its own category's text: a few/many/two/zero form carries the stub's word for it, "
                "a one/other form carries none (a form standing in for another is caught)",
    "onlynew-complete": "--only-new by this CLI on a target 0.2.46 wrote: a set that lacks a form "
                        "its language needs is sent once, whole, and charged; written with every "
                        "form (cldr-forms guard on the file). The next run must charge nothing",
}


def say(log, s=""):
    log.write(s + "\n")
    log.flush()
    print(s, flush=True)


def wait_up(url, secs=120):
    end = time.time() + secs
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=2).read()
            return True
        except Exception as e:
            if hasattr(e, "code"):
                return True
            time.sleep(0.5)
    return False


class Gate:
    def __init__(self, a):
        self.a = a
        self.runs = os.path.abspath(a.runs)
        self.mode_file = os.path.join(self.runs, "_mode.txt")
        self.cli = {"new": CLI_NEW, "046": os.path.abspath(a.cli046)}
        self.srv = {"nn": a.server, "on": a.server, "op": os.path.abspath(a.prod)}
        self.cell_no = 0
        self.rows = []        # (kind, where, verdict, tag, detail)
        sys.path.insert(0, CLI_NEW)
        self.fm = importlib.import_module("kaeris.formats")
        self.inc = importlib.import_module("kaeris.incremental")
        self.chk = importlib.import_module("kaeris.check")

    # ── processes ────────────────────────────────────────────────────────────────────────
    def start(self, log):
        os.makedirs(self.runs, exist_ok=True)
        open(self.mode_file, "w").write("normal")
        self.procs = []
        for pair in ("nn", "on", "op"):
            env = dict(os.environ, MODE_FILE=self.mode_file,
                       STUB_LOG=os.path.join(self.runs, f"_stub-{pair}.jsonl"))
            self.procs.append(subprocess.Popen([VENV_PY, STUB, str(PORTS["stub-" + pair])], env=env))
        for pair in ("nn", "on", "op"):
            env = dict(os.environ, PYTHONUTF8="1", OPENROUTER_API_KEY="ci-not-a-real-key",
                       OPENROUTER_URL=f"http://127.0.0.1:{PORTS['stub-' + pair]}/api/v1/chat/completions",
                       AUTO_TERMS="0", PYTHONDONTWRITEBYTECODE="1",
                       # production's retries and breaker threshold (round 6); the breaker's
                       # cooldown short, waited out after every run of a failure mode
                       MAX_RETRIES="3", UPSTREAM_FAILURES_TO_TRIP="3",
                       UPSTREAM_COOLDOWN_SEC=str(BREAKER_COOLDOWN),
                       # several requests per language even on these files: a failure after the
                       # first request hits 0.2.46 too
                       BATCH_SIZE=str(self.a.batch_size),
                       # ~1500 keyless runs in one gate: the day's free allowance of one
                       # address would run out halfway (HTTP 429), the same on every server
                       ANON_DAILY_CHAR_CAP="1000000000", ANON_DAILY_CHAR_CAP_PER_IP="1000000000",
                       # each server its own data (two of them share one worktree); production
                       # 94114a89 has no DAILY_COUNTERS_FILE and keeps its own worktree's file
                       JOBS_DB=os.path.join(self.runs, f"_jobs-{pair}.db"),
                       ANALYTICS_DB=os.path.join(self.runs, f"_analytics-{pair}.db"),
                       DAILY_COUNTERS_FILE=os.path.join(self.runs, f"_daily-{pair}.json"))
            self.procs.append(subprocess.Popen(
                [VENV_PY, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(PORTS[pair]),
                 "--log-level", "warning"], cwd=os.path.join(self.srv[pair], "backend"), env=env,
                stdout=open(os.path.join(self.runs, f"_server-{pair}.log"), "w"), stderr=subprocess.STDOUT))
        say(log, f"# pids {' '.join(str(p.pid) for p in self.procs)}")
        for pair in ("nn", "on", "op"):
            if not wait_up(f"http://127.0.0.1:{PORTS[pair]}/api/languages"):
                raise SystemExit(f"server {pair} did not come up")
            cfg = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORTS[pair]}/api/config").read())
            head = subprocess.run(["git", "-C", self.srv[pair], "rev-parse", "--short", "HEAD"],
                                  capture_output=True, text=True).stdout.strip()
            say(log, f"# server {pair} ({head}) up, plural_forms={cfg.get('plural_forms')!r}")
        for name, tree in self.cli.items():
            head = subprocess.run(["git", "-C", tree, "rev-parse", "--short", "HEAD"],
                                  capture_output=True, text=True).stdout.strip()
            say(log, f"# cli {name} = {tree} ({head})")

    def stop(self, log):
        for p in self.procs:
            p.terminate()
        for p in self.procs:
            try:
                p.wait(10)
            except Exception:
                p.kill()
        say(log, f"# stopped pids {' '.join(str(p.pid) for p in self.procs)}: rc {[p.poll() for p in self.procs]}")

    def mode(self, m):
        self.cell_no += 1
        open(self.mode_file, "w", encoding="utf-8").write(f"{m.replace('+', ',')},cell:{self.cell_no}")

    @staticmethod
    def failing(mode):
        return any(f in mode for f in FAIL_MODES)

    @staticmethod
    def one_by_one(mode):
        return "fail500burst" in mode or "+fail500" in mode

    def groups(self, mode):
        return [[lang] for lang in LANGS] if self.one_by_one(mode) else LANG_RUNS

    def settle(self, mode):
        """After a run that may have tripped the breaker: wait till it closes (and, where several
        batches failed at once, till their retries are over)."""
        if "+fail500after1" in mode:
            time.sleep(BREAKER_COOLDOWN + 0.5)
        elif "fail500after1" in mode:
            time.sleep(BREAKER_COOLDOWN + RETRY_SLEEPS)

    def fail500s(self):
        """{pair: HTTP 500s its stub has answered so far}."""
        out = {}
        for pair in ("nn", "on", "op"):
            path = os.path.join(self.runs, f"_stub-{pair}.jsonl")
            n = 0
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as f:
                    n = sum(1 for line in f if line.startswith('{"fail500": true'))
            out[pair] = n
        return out

    def translate(self, pair, d, args):
        cli, port_key = PAIRS[pair]
        env = dict(os.environ, PYTHONUTF8="1", CI="1", NO_COLOR="1", PYTHONDONTWRITEBYTECODE="1",
                   KAERIS_API_URL=f"http://127.0.0.1:{PORTS[port_key]}")
        env.pop("KAERIS_API_KEY", None)
        for f in os.listdir(d):
            if f.startswith("receipt"):
                os.remove(os.path.join(d, f))
        p = subprocess.run([sys.executable, RUN_CLI, self.cli[cli], *args, "--receipt", "receipt.json"],
                           cwd=d, env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=600)
        out = p.stdout + p.stderr
        with open(os.path.join(d, f"_out-{self.cell_no}.txt"), "w", encoding="utf-8") as f:
            f.write(f"$ {' '.join(args)} -> exit {p.returncode}\n{out}")
        return p.returncode, out, self.charged(d, out)

    @staticmethod
    def charged(d, out):
        """The characters charged: the receipt's metered count(s), else the printed line(s)."""
        path = os.path.join(d, "receipt.json")
        found = []
        if os.path.isfile(path):
            try:
                doc = json.load(open(path, encoding="utf-8"))
            except ValueError:
                doc = None

            def walk(x, key=""):
                if isinstance(x, dict):
                    for k, v in x.items():
                        walk(v, k)
                elif isinstance(x, list):
                    for v in x:
                        walk(v, key)
                elif key == "metered" and isinstance(x, (int, float)):
                    found.append(int(x))
            walk(doc)
        if found:
            return sum(found)
        printed = re.findall(r"([\d.]+[kM]?) charged", out)
        return "+".join(printed) if printed else 0

    def check(self, cli, d, src):
        p = subprocess.run([sys.executable, GATE_CHECK, self.cli[cli], d, src, ",".join(LANGS)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=600, env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"))
        try:
            return json.loads(p.stdout)["res"]
        except (ValueError, KeyError):
            return {lang: {"code": "crash", "result": None, "out": (p.stdout + p.stderr)[-400:]}
                    for lang in LANGS}

    # ── files ────────────────────────────────────────────────────────────────────────────
    @staticmethod
    def files(d, src):
        out = {}
        for root, _dirs, names in os.walk(d):
            for n in names:
                p = os.path.join(root, n)
                rel = os.path.relpath(p, d).replace("\\", "/")
                if rel == src or rel.startswith(("kaeris-tm", ".", "receipt", "_out")):
                    continue
                out[rel] = open(p, "rb").read()
        return out

    @staticmethod
    def target(fmt, lang):
        src, kind, _ = FORMATS[fmt]
        if kind == "xml":
            return f"res/values-{lang}/strings.xml"
        return f"{lang}{os.path.splitext(src)[1]}"

    def flat(self, kind, data):
        text = data.decode("utf-8")
        if kind == "yaml":
            return dict(self.fm.read_yaml(text))
        return self.inc.flatten(json.loads(text))

    @staticmethod
    def po_entries(data):
        text = data.decode("utf-8")
        blocks = text.split("\n\n")
        head, entries = blocks[0], {}
        for b in blocks[1:]:
            mid = re.search(r'^msgid "(.*)"$', b, re.M)
            if not mid:
                continue
            plural = re.search(r'^msgid_plural "(.*)"$', b, re.M) is not None
            entries[mid.group(1)] = (plural, b)
        return head, entries

    def plural_keys(self, fmt):
        """Keys a plural set of the source may have in a target: its members and every CLDR
        form of its base (not an ordinal set)."""
        src, kind, body = FORMATS[fmt]
        flat = self.flat(kind, body.encode())
        keys = set()
        for (base, sep), _forms in self.chk._plural_sets(flat).items():
            if sep == "_" and base.endswith("_ordinal"):
                continue
            keys.update(f"{base}{sep}{c}" for c in ("zero", "one", "two", "few", "many", "other"))
        return keys

    # ── comparison ───────────────────────────────────────────────────────────────────────
    @staticmethod
    def findings(res):
        """What a check said, as a set of strings (empty when it said nothing)."""
        if res is None:
            return {"<no file>"}
        r = res.get("result")
        if r is None:
            return {f"<exit {res.get('code')}: {res.get('out')}>"}
        out = set()
        for k in ("faults", "warnings", "placeholder_issues"):
            for f in r.get(k) or []:
                out.add(f"{k}: " + (json.dumps(f, ensure_ascii=False, sort_keys=True)
                                    if not isinstance(f, str) else f))
        for k in ("missing", "extra"):
            for lang, keys in (r.get(k) or {}).items():
                out.update(f"{k}: {key}" for key in keys)
        out.update(f"missing_file: {m}" for m in r.get("missing_files") or [])
        return out

    @staticmethod
    def po_strs(block):
        return [m.group(1) for m in re.finditer(r'^msgstr\[\d\] "(.*)"$', block, re.M)]

    @staticmethod
    def po_ids(block):
        mid = re.search(r'^msgid "(.*)"$', block, re.M)
        mpl = re.search(r'^msgid_plural "(.*)"$', block, re.M)
        return mid.group(1), (mpl.group(1) if mpl else None)

    def content_po(self, lang, ea, eb):
        """The content guard on a .po's changed plural entries (round 6)."""
        for m in ea:
            if ea[m] == eb[m] or not ea[m][0]:
                continue
            one, other = self.po_ids(eb[m][1])
            old_s, new_s = self.po_strs(ea[m][1]), self.po_strs(eb[m][1])
            cats = PO_SLOTS.get(lang)
            if not cats or len(new_s) != len(cats):
                return f"{m!r}: {len(new_s)} slots for {cats}"
            for i, (c, t) in enumerate(zip(cats, new_s)):
                was = old_s[i] if i < len(old_s) else None
                if t in (one, other) and was not in (one, other):
                    return f"{m!r} msgstr[{i}] ({c}) is the source text {t!r}; 0.2.46: {was!r}"
                if c in MARK and not t.endswith(MARK[c]):
                    return f"{m!r} msgstr[{i}] ({c}) does not hold the {c} form: {t!r}"
                if c not in MARK and t.endswith(tuple(MARK.values())):
                    return f"{m!r} msgstr[{i}] ({c}) holds another form's text: {t!r}"
        return ""

    def content_json(self, fmt, a, b):
        """The content guard on a JSON/YAML file's changed plural keys (round 6)."""
        src_kind = FORMATS[fmt][1]
        src = self.flat(src_kind, FORMATS[fmt][2].encode())
        sources = set(v for v in src.values() if isinstance(v, str))
        for k in sorted(set(b)):
            if a.get(k) == b.get(k) or not isinstance(b.get(k), str):
                continue
            t, was = b[k], a.get(k)
            if t in sources and was not in sources:
                return f"{k}: the source text {t!r}; 0.2.46: {was!r}"
            cat = re.split(r"[._]", k)[-1]
            if cat in ("two", "few", "many") and not t.endswith(MARK[cat]):
                return f"{k}: does not hold the {cat} form: {t!r}"
            if cat in ("one", "other") and t.endswith(tuple(MARK.values())):
                return f"{k}: holds another form's text: {t!r}"
        return ""

    def classify(self, fmt, lang, old, new, chk_old, chk_new):
        """('same' | 'intended' | 'RED', tag, detail) for one language's file and checks."""
        _src, kind, _body = FORMATS[fmt]
        f_old = {v: self.findings(chk_old[v].get(lang)) for v in ("046", "new")}
        f_new = {v: self.findings(chk_new[v].get(lang)) for v in ("046", "new")}
        c_old = {v: (chk_old[v].get(lang) or {}).get("code") for v in ("046", "new")}
        c_new = {v: (chk_new[v].get(lang) or {}).get("code") for v in ("046", "new")}
        if old == new or self.order_only(kind, old, new):
            if f_old == f_new and c_old == c_new:
                return "same", ("" if old == new else "order"), ""
            return "RED", "check", f"same file, other check: {f_old} vs {f_new}"
        if old is None or new is None:
            return "RED", "delivery", f"file {'missing in 046->prod' if old is None else 'missing in new->new'}"
        if kind in ("xml", "ftl") or fmt == "icu-json":
            return "RED", "bytes", "this format has no intended difference"
        tags = []
        if kind in ("json", "yaml"):
            try:
                a, b = self.flat(kind, old), self.flat(kind, new)
            except Exception as e:      # noqa: BLE001
                return "RED", "parse", repr(e)
            lost = sorted(set(a) - set(b))
            if lost:
                return "RED", "keys", f"keys lost: {lost}"
            allowed = self.plural_keys(fmt)
            other = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k) and k not in allowed)
            if other:
                return "RED", "keys", f"not plural keys differ: {other}"
            bad = self.content_json(fmt, a, b)
            if bad:
                return "RED", "content", bad
            tags.append("cldr-forms")
        else:       # po
            ha, ea = self.po_entries(old)
            hb, eb = self.po_entries(new)
            if ha != hb:
                return "RED", "header", "header differs"
            if set(ea) != set(eb):
                return "RED", "entries", f"entries differ: {sorted(set(ea) ^ set(eb))}"
            bad = sorted(m for m in ea if ea[m] != eb[m] and not ea[m][0])
            if bad:
                return "RED", "entries", f"non-plural entries differ: {bad}"
            bad = self.content_po(lang, ea, eb)
            if bad:
                return "RED", "content", bad
            tags.append("po-slots")
        if not f_new["new"] <= f_old["new"] or (c_new["new"] or 0) > (c_old["new"] or 0):
            return "RED", "check047", f"new findings: {sorted(f_new['new'] - f_old['new'])}"
        extra046 = f_new["046"] - f_old["046"]
        if extra046 or (c_new["046"] or 0) > (c_old["046"] or 0):
            return "RED", "check046", f"new findings: {sorted(extra046)}"
        return "intended", "+".join(tags), ""

    def order_only(self, kind, old, new):
        """Same keys and values, other key order (JSON/YAML; see the docstring)."""
        if old is None or new is None or old == new or kind not in ("json", "yaml", "xml"):
            return False
        try:
            if kind == "xml":       # Android: every resource by its name, items by quantity/index
                import xml.etree.ElementTree as ET

                def res(data):
                    out = {}
                    for el in ET.fromstring(data):
                        kids = [(c.get("quantity"), c.text) for c in el]
                        out[(el.tag, el.get("name"))] = (
                            el.text if el.tag == "string" else
                            sorted(kids, key=str) if el.tag == "plurals" else kids)
                    return out
                return res(old) == res(new) and sorted(old.splitlines()) == sorted(new.splitlines())
            if kind == "json":      # dicts compare without order; lists, nesting and values exact
                return json.loads(old.decode("utf-8")) == json.loads(new.decode("utf-8"))
            return self.flat(kind, old) == self.flat(kind, new) and \
                sorted(x.rstrip(b",") for x in old.splitlines()) == \
                sorted(x.rstrip(b",") for x in new.splitlines())
        except Exception:       # noqa: BLE001
            return False

    def row(self, log, kind, where, verdict, tag="", detail=""):
        self.rows.append((kind, where, verdict, tag, detail))
        if verdict != "same" or self.a.verbose:
            say(log, f"  [{verdict}] {kind} {where}" + (f" <{tag}>" if tag else "") +
                (f": {detail}" if detail else ""))

    # ── the cells ────────────────────────────────────────────────────────────────────────
    def full(self, log, mode, fmt):
        src, kind, body = FORMATS[fmt]
        got = {}
        for pair in ("nn", "op", "on"):
            d = os.path.join(self.runs, mode.replace(":", "_").replace("+", "_"), fmt, pair)
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(os.path.dirname(os.path.join(d, src)), exist_ok=True)
            with open(os.path.join(d, src), "w", encoding="utf-8", newline="\n") as f:
                f.write(body)
            # without a key a run takes 8 languages: two runs, as a user without a key makes them;
            # a failure mode one language per run (see the docstring)
            rc, out, money = 0, "", 0
            for group in self.groups(mode):
                args = ["translate", src, "--langs", ",".join(group), "--no-tm"]
                if kind == "json":
                    args.append("--no-only-new")
                self.mode(mode)
                rc1, out1, money1 = self.translate(pair, d, args)
                self.settle(mode)
                rc, out = max(rc, rc1), out + out1
                money = money + money1 if isinstance(money, int) and isinstance(money1, int)                     else f"{money}+{money1}"
            chk = {"046": self.check("046", d, src), "new": self.check("new", d, src)}
            got[pair] = (rc, money, self.files(d, src), chk, out)
        self.compare_runs(log, f"{mode:13} {fmt:9}", fmt, got)

    def compare_runs(self, log, where, fmt, got, base="op", pairs=("on", "nn"), tag_money=None):
        b_rc, b_money, b_files, b_chk, b_out = got[base]
        if b_rc == 2 or re.search(r"HTTP 4\d\d|usage:|unrecognized arguments|Traceback", b_out):
            # a refused request (a flag, a limit, a crash) is the harness's fault, and two such
            # runs would compare as "the same". (0.2.46 itself may write nothing and exit 0:
            # `--only-new` on an ICU-only JSON whose plurals the model left out says "no output
            # returned" per language — that is compared, not flagged.)
            self.row(log, "run", f"{where} {base} sane", "RED", "harness",
                     f"exit {b_rc}, files {sorted(b_files)}; "
                     + " | ".join(l.strip() for l in b_out.splitlines()[-4:])[:400])
        for pair in pairs:
            rc, money, files, chk, out = got[pair]
            label = f"{where} {pair}~{base}"
            # the run
            if (rc, money) == (b_rc, b_money):
                self.row(log, "run", label, "same")
            elif pair == "nn" and tag_money and tag_money(rc, money, b_rc, b_money):
                self.row(log, "run", label, "intended", "onlynew-complete",
                         f"exit {rc} vs {b_rc}, charged {money} vs {b_money}")
            else:
                self.row(log, "run", label, "RED", "run",
                         f"exit {rc} vs {b_rc}, charged {money} vs {b_money}; out: "
                         + " | ".join(l.strip() for l in out.splitlines()[-6:])[:600])
            # every file that is not a language's own (the lock) must be the same for the old CLI
            for lang in LANGS:
                t = self.target(fmt, lang)
                old, new = b_files.get(t), files.get(t)
                if pair == "on":
                    order = self.order_only(FORMATS[fmt][1], old, new)
                    v = ("same" if (old == new or order) and all(
                        self.findings(chk[x].get(lang)) == self.findings(b_chk[x].get(lang)) and
                        (chk[x].get(lang) or {}).get("code") == (b_chk[x].get(lang) or {}).get("code")
                        for x in ("046", "new")) else "RED")
                    self.row(log, "cell", f"{label} {lang}", v,
                             ("order" if order else "") if v == "same" else "old-client",
                             "" if v == "same" else (_diff(old, new) or "same file, check: " + str(
                                 {x: (chk[x].get(lang), b_chk[x].get(lang)) for x in ("046", "new")})[:600]))
                else:
                    v, tag, detail = self.classify(fmt, lang, old, new, b_chk, chk)
                    self.row(log, "cell", f"{label} {lang}", v, tag,
                             detail + ("" if v != "RED" else " | " + _diff(old, new)))
            if pair == "on":
                rest_b = {k: v for k, v in b_files.items() if not any(k == self.target(fmt, l) for l in LANGS)}
                rest = {k: v for k, v in files.items() if not any(k == self.target(fmt, l) for l in LANGS)}
                if rest != rest_b:
                    self.row(log, "cell", f"{label} other-files", "RED", "old-client",
                             f"{sorted(set(rest) ^ set(rest_b))} / changed "
                             f"{[k for k in rest if rest.get(k) != rest_b.get(k)]}")

    def refused(self, log, fmt):
        src, kind, body = FORMATS[fmt]
        got = {}
        for pair in ("nn", "op", "on"):
            d = os.path.join(self.runs, "refused", fmt, pair)
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(os.path.dirname(os.path.join(d, src)), exist_ok=True)
            with open(os.path.join(d, src), "w", encoding="utf-8", newline="\n") as f:
                f.write(body)
            self.mode("normal")
            rc, out, money = self.translate(pair, d, ["translate", src, "--langs", REFUSED, "--no-tm"])
            got[pair] = (rc, money, sorted(self.files(d, src)))
        for pair in ("on", "nn"):
            v = "same" if got[pair] == got["op"] else "RED"
            self.row(log, "run", f"{'normal':13} {fmt:9} {pair}~op {REFUSED}", v,
                     "" if v == "same" else "refused", f"{got[pair]} vs {got['op']}")

    def only_new(self, log, mode, fmt):
        src, kind, body = FORMATS[fmt]
        groups = self.groups(mode) if self.one_by_one(mode) else [LANGS]

        def run(pair, d):
            rc, out, money = 0, "", 0
            for group in groups:
                self.mode(mode)
                rc1, out1, money1 = self.translate(
                    pair, d, ["translate", src, "--langs", ",".join(group), "--only-new", "--no-tm"])
                self.settle(mode)
                rc, out = max(rc, rc1), out + out1
                money = money + money1 if isinstance(money, int) and isinstance(money1, int) \
                    else f"{money}+{money1}"
            return rc, out, money
        root = os.path.join(self.runs, mode.replace(":", "_").replace("+", "_"), fmt + "-onlynew")
        shutil.rmtree(root, ignore_errors=True)
        first, second = {}, {}
        for pair in ("nn", "op", "on"):
            d = os.path.join(root, pair)
            os.makedirs(d)
            with open(os.path.join(d, src), "w", encoding="utf-8", newline="\n") as f:
                f.write(body)
            rc, out, money = run(pair, d)
            chk = {"046": self.check("046", d, src), "new": self.check("new", d, src)}
            first[pair] = (rc, money, self.files(d, src), chk, out)
            if pair == "op":            # the upgrade: this CLI on what 0.2.46 left
                shutil.copytree(d, os.path.join(root, "up"))
            rc2, out2, money2 = run(pair, d)
            second[pair] = (rc2, money2, self.files(d, src), chk, out2)
        where = f"{mode:13} {fmt + '/on1':13}"
        self.compare_runs(log, where, fmt, first)
        for pair in ("nn", "op", "on"):
            rc, money, files, _c, out = second[pair]
            ok = money == 0 and files == first[pair][2] and rc == first[pair][0]
            self.row(log, "run", f"{mode:13} {fmt + '/on2':13} {pair} up to date", "same" if ok else "RED",
                     "" if ok else "money", "" if ok else
                     f"exit {rc}, charged {money}, files changed "
                     f"{[k for k in files if files[k] != first[pair][2].get(k)]}; "
                     + " | ".join(l.strip() for l in out.splitlines()[-5:])[:500])
        # the upgrade: run this CLI twice on the target and lock 0.2.46 wrote
        d = os.path.join(root, "up")
        base = {"op": second["op"]}
        rc, out, money = run("nn", d)
        chk = {"046": self.check("046", d, src), "new": self.check("new", d, src)}
        base["nn"] = (rc, money, self.files(d, src), chk, out)
        self.compare_runs(log, f"{mode:13} {fmt + '/up1':13}", fmt, base, pairs=("nn",),
                          tag_money=lambda rc, m, brc, bm: rc == brc and (m or 0) > 0)
        rc2, out2, money2 = run("nn", d)
        ok = money2 == 0 and self.files(d, src) == base["nn"][2] and rc2 == rc
        self.row(log, "run", f"{mode:13} {fmt + '/up2':13} nn up to date", "same" if ok else "RED",
                 "" if ok else "money", "" if ok else f"exit {rc2}, charged {money2}; "
                 + " | ".join(l.strip() for l in out2.splitlines()[-5:])[:500])


def _diff(a, b, width=420):
    if a == b:
        return ""
    a = a.decode("utf-8", "replace") if isinstance(a, bytes) else str(a)
    b = b.decode("utf-8", "replace") if isinstance(b, bytes) else str(b)
    la, lb = a.splitlines(), b.splitlines()
    out = [f"-{x}" for x in la if x not in lb][:6] + [f"+{x}" for x in lb if x not in la][:6]
    return " ".join(out)[:width]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prod", required=True)
    ap.add_argument("--cli046", required=True)
    ap.add_argument("--server", default=DEFAULT_SERVER)
    ap.add_argument("--runs", default=os.path.join(os.getcwd(), "gate-runs"))
    ap.add_argument("--out", default=os.path.join(os.getcwd(), "diff-gate.txt"))
    ap.add_argument("--modes", default=",".join(MODES))
    ap.add_argument("--formats", default=",".join(FORMATS))
    ap.add_argument("--no-only-new", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--port-base", type=int, default=19480)
    ap.add_argument("--batch-size", type=int, default=3)
    ap.add_argument("--skip-full", action="store_true", help="only the --only-new cells")
    ap.add_argument("--skip-refused", action="store_true")
    ap.add_argument("--langs", default="", help="a subset of the languages (a long mode in parts)")
    a = ap.parse_args()
    PORTS.update((name, a.port_base + i) for i, name in enumerate(PORT_NAMES))
    if a.langs:
        global LANG_RUNS
        LANGS[:] = [l for l in LANGS if l in a.langs.split(",")]
        LANG_RUNS = (LANGS[:5], LANGS[5:]) if len(LANGS) > 5 else (LANGS,)
    g = Gate(a)
    log = open(a.out, "w", encoding="utf-8")
    t0 = time.time()
    say(log, f"# diff_gate {time.strftime('%Y-%m-%d %H:%M')}; langs {LANGS} (+{REFUSED} refused); "
             f"modes {a.modes}; formats {a.formats}; servers BATCH_SIZE={a.batch_size}, MAX_RETRIES=3, "
             f"breaker 3 failures / {BREAKER_COOLDOWN:.0f} s")
    say(log, "# intended differences (anything else is red):")
    for k, v in INTENDED.items():
        say(log, f"#   {k}: {v}")
    g.start(log)
    try:
        fmts = a.formats.split(",")
        for fmt in fmts if not (a.skip_refused or a.skip_full) else ():
            g.refused(log, fmt)
        for mode in a.modes.split(","):
            say(log, f"## mode {mode}")
            before = g.fail500s()
            for fmt in fmts:
                if not a.skip_full:
                    g.full(log, mode, fmt)
                if not a.no_only_new and fmt in ONLY_NEW_FORMATS:
                    g.only_new(log, mode, fmt)
            if g.failing(mode):
                after = g.fail500s()
                seen = {pair: after[pair] - before[pair] for pair in after}
                ok = all(n > 0 for n in seen.values())
                g.row(log, "proof", f"{mode:13} HTTP 500 answered by the stub", "same" if ok else "RED",
                      "" if ok else "no-500", json.dumps(seen, sort_keys=True))
                say(log, f"# {mode}: HTTP 500 answered: {json.dumps(seen, sort_keys=True)}")
    finally:
        g.stop(log)
    cells = [r for r in g.rows if r[0] == "cell"]
    runs = [r for r in g.rows if r[0] == "run"]
    old = [r for r in g.rows if "on~" in r[1]]
    red = [r for r in g.rows if r[2] == "RED"]
    intended = [r for r in g.rows if r[2] == "intended"]
    by_tag = {}
    for r in intended:
        by_tag[r[3]] = by_tag.get(r[3], 0) + 1
    say(log, "")
    say(log, f"# intended by tag: {json.dumps(by_tag, sort_keys=True)}")
    say(log, f"# old client -> new server: {len(old)} comparisons, "
             f"{sum(1 for r in old if r[2] == 'RED')} differences")
    order = [r for r in g.rows if r[2] == "same" and r[3] == "order"]
    say(log, f"# same keys and values in another key order (batch completion order, production too): "
             f"{len(order)} ({sum(1 for r in order if 'on~' in r[1])} old client, "
             f"{sum(1 for r in order if 'nn~' in r[1])} new)")
    proofs = [r for r in g.rows if r[0] == "proof"]
    say(log, f"TOTAL {len(cells)} cells + {len(runs)} runs + {len(proofs)} failure proofs, "
             f"{len(intended)} intended, {len(red)} unintended ({time.time() - t0:.0f}s)")
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main())
