"""Django-style python-format .po: singular without the count. 0.2.46+prod vs 0.2.47+new,
check by both CLIs. Stub normal."""
import json, re

PO = ('msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n'
      '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n"Language: en\\n"\n\n'
      '#, python-format\nmsgid "One message from %(name)s"\nmsgid_plural "%(count)d messages from %(name)s"\nmsgstr[0] ""\nmsgstr[1] ""\n\n'
      '#, python-format\nmsgid "One item"\nmsgid_plural "%(count)d items"\nmsgstr[0] ""\nmsgstr[1] ""\n\n'
      '#, python-format\nmsgid "%(count)d file"\nmsgid_plural "%(count)d files"\nmsgstr[0] ""\nmsgstr[1] ""\n\n'
      '#, c-format\nmsgid "One page"\nmsgid_plural "%d pages"\nmsgstr[0] ""\nmsgstr[1] ""\n\n'
      '#, python-brace-format\nmsgid "One cat"\nmsgid_plural "{count} cats"\nmsgstr[0] ""\nmsgstr[1] ""\n\n'
      'msgid "Inbox"\nmsgstr ""\n')
LANGS = "de,pl,ru,ar,he,ja,zh,lv"


def po_entries(t):
    out, cur = {}, None
    for line in (t or "").splitlines():
        m = re.match(r'^msgid "(.*)"$', line)
        if m:
            cur = m.group(1)
        m = re.match(r'^msgstr\[(\d)\] "(.*)"$', line)
        if m and cur:
            out.setdefault(cur, []).append(m.group(2))
    return out


def main(ctx):
    ctx.mode("normal")
    for cli, srv in (("046", "prod"), ("new", "new")):
        d = ctx.fresh(f"s12-{cli}")
        ctx.write(d, "en.po", PO)
        rc, out = ctx.run(cli, srv, ["translate", "en.po", "--langs", LANGS], d, show=False)
        print(f"== translate [{cli} -> {srv}] exit {rc}", flush=True)
        for l in out.splitlines():
            s = l.strip()
            if s.startswith("!") or re.match(r"\[[a-z]{2}\] ", s) or "Translation QA" in s:
                print("   | " + s, flush=True)
        for lang in LANGS.split(","):
            res = []
            for chk in ("046", "new"):
                crc, cout = ctx.run(chk, srv, ["check", "--source", "en.po", "--langs", lang], d, show=False)
                bad = [l.strip() for l in cout.splitlines() if "placeholder" in l and not l.strip().startswith("✓")]
                res.append(f"check{chk}={crc} {bad[:4]}")
            print(f"   {lang}: " + " | ".join(res), flush=True)
            print("      " + json.dumps(po_entries(ctx.read(d, f"{lang}.po")), ensure_ascii=False), flush=True)
