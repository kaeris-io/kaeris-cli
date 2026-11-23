"""s20 (critic r5): the provider fails AFTER the first request of a language, with PRODUCTION
retry settings (R5_MAX_RETRIES=3, breaker UPSTREAM_FAILURES_TO_TRIP=3 as prod default).
0.2.46+prod vs 0.2.47+new, $0 stub (stub5.py).
  A) fail500after1   : a sustained outage that starts after the first request
  B) fail500burst:1  : one transient 500 on the second request (retry absorbs it)
  C) missfold + fail500after1 on a .po of plurals only
After A, a different small job ("another customer") is started at once on the same server."""
import json, re

PO_HEAD = ('msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n'
           '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n"Language: en\\n"\n\n')
PO = PO_HEAD + (
    '#, c-format\nmsgid "%d file"\nmsgid_plural "%d files"\nmsgstr[0] ""\nmsgstr[1] ""\n\n'
    '#, c-format\nmsgid "One message from %s"\nmsgid_plural "%d messages from %s"\nmsgstr[0] ""\nmsgstr[1] ""\n\n'
    '#, python-format\nmsgid "One file"\nmsgid_plural "%(count)s files"\nmsgstr[0] ""\nmsgstr[1] ""\n\n'
    'msgid "Inbox"\nmsgstr ""\n\nmsgid "Settings"\nmsgstr ""\n\nmsgid "Sign out"\nmsgstr ""\n')
PO_PLURALS_ONLY = PO_HEAD + (
    '#, c-format\nmsgid "%d file"\nmsgid_plural "%d files"\nmsgstr[0] ""\nmsgstr[1] ""\n\n'
    '#, c-format\nmsgid "%d message"\nmsgid_plural "%d messages"\nmsgstr[0] ""\nmsgstr[1] ""\n')
OTHER = {"hello": "Hello", "bye": "Goodbye"}
LANGS = "ar,lv,ja"
CELL = [0]


def mode(ctx, m):
    CELL[0] += 1
    ctx.mode(f"{m},cell:{CELL[0]}")


def entries(t):
    out, cur = {}, None
    for line in (t or "").splitlines():
        m = re.match(r'^msgid "(.*)"$', line)
        if m:
            cur = m.group(1); out[cur] = []
            continue
        m = re.match(r'^msgstr(?:\[\d\])? "(.*)"$', line)
        if m and cur:
            out[cur].append(m.group(1))
    out.pop("", None)
    return out


def show(ctx, d, rc, out, label):
    money = re.findall(r"([\d.]+[kM]?) charged", out)
    lines = [l.strip() for l in out.splitlines()
             if re.search(r"HTTP|source text|kept|failed|✗|not delivered|Wrote|refund|nothing was charged|plural", l)]
    print(f"== {label}: exit {rc}; charged {money}", flush=True)
    for l in lines[:14]:
        print("   | " + l[:300], flush=True)
    for lang in LANGS.split(","):
        t = ctx.read(d, f"{lang}.po")
        print(f"   {lang}: " + ("<no file>" if t is None else json.dumps(entries(t), ensure_ascii=False)[:420]), flush=True)


def main(ctx):
    for name, m, body in (("A-outage", "fail500after1", PO), ("B-blip", "fail500burst:1", PO),
                          ("C-missfold-outage", "missfold,fail500after1", PO_PLURALS_ONLY),
                          ("D-blip-1lang", "fail500burst:1", PO), ("E-outage-1lang", "fail500after1", PO)):
        import os
        if os.environ.get("S20_CASES") and name[0] not in os.environ["S20_CASES"]:
            continue
        langs = "ja" if "1lang" in name else LANGS
        for cli, srv in (("046", "prod"), ("new", "new")):
            d = ctx.fresh(f"s20-{name}-{cli}")
            ctx.write(d, "en.po", body)
            mode(ctx, m)
            rc, out = ctx.run(cli, srv, ["translate", "en.po", "--langs", langs, "--no-tm"], d, show=False)
            open(f"{d}/_translate_out.txt", "w", encoding="utf-8").write(out)
            show(ctx, d, rc, out, f"{name} [{cli}->{srv}]")
            if name.startswith("A"):
                d2 = ctx.fresh(f"s20-{name}-{cli}-next")
                ctx.write(d2, "en.json", OTHER)
                mode(ctx, "normal")
                rc2, out2 = ctx.run(cli, srv, ["translate", "en.json", "--langs", "de", "--no-tm"], d2, show=False)
                print(f"   next job (another customer, normal provider) on {srv}: exit {rc2}; "
                      f"{[l.strip()[:160] for l in out2.splitlines() if re.search(r'HTTP|charged|Wrote|✓ de', l)]}", flush=True)
                if cli == "new":
                    import time
                    time.sleep(65)      # let the breaker close before the next case
