"""Review of the check false-positive fixes (04.12): each fix must not hide the real error next
to the false positive it removed. Synthetic strings only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kaeris import check as C  # noqa: E402
from kaeris import formats as F  # noqa: E402

HDR = 'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n'
PO_SRC = HDR + '\nmsgid "%(num)d file"\nmsgid_plural "%(num)d files"\nmsgstr[0] ""\nmsgstr[1] ""\n'
DE_HDR = ('msgid ""\nmsgstr ""\n"Language: de\\n"\n"Content-Type: text/plain; charset=UTF-8\\n"\n'
          '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n')
HE_HDR = ('msgid ""\nmsgstr ""\n"Language: he\\n"\n"Content-Type: text/plain; charset=UTF-8\\n"\n'
          '"Plural-Forms: nplurals=3; plural=(n == 1 && n % 1 == 0) ? 0 : '
          '(n == 2 && n % 1 == 0) ? 1: 2;\\n"\n')


def run_po(src_text, tgt_text, lang):
    src = F.read_po(src_text, "source")
    tgt = F.read_po(tgt_text, "target", lang)
    return C.check_locales(src, [lang], lambda _l: tgt)


# 1. a renamed named count in a loose .po slot is still a renamed placeholder ----------------
def test_po_renamed_named_count_in_the_singular_is_reported():
    tgt = DE_HDR + ('\nmsgid "%(num)d file"\nmsgid_plural "%(num)d files"\n'
                    'msgstr[0] "%(count)d Datei"\nmsgstr[1] "%(num)d Dateien"\n')
    r = run_po(PO_SRC, tgt, "de")
    assert r["ok"] is False, r
    assert any("%(count)d" in f["msg"] for f in r["faults"]) or r["placeholder_issues"], r


def test_po_singular_in_words_still_passes():
    tgt = DE_HDR + ('\nmsgid "%(num)d file"\nmsgid_plural "%(num)d files"\n'
                    'msgstr[0] "Eine Datei"\nmsgstr[1] "%(num)d Dateien"\n')
    assert run_po(PO_SRC, tgt, "de")["ok"] is True


def test_po_hebrew_renamed_named_count_is_reported():
    tgt = HE_HDR + ('\nmsgid "%(num)d file"\nmsgid_plural "%(num)d files"\n'
                    'msgstr[0] "%(cnt)d קובץ"\nmsgstr[1] "%(num)d קבצים"\nmsgstr[2] "%(num)d קבצים"\n')
    r = run_po(PO_SRC, tgt, "he")
    assert r["ok"] is False, r


# 2. the Rails section rule is for a YAML source and a real section only ---------------------
def test_flat_json_variable_used_elsewhere_is_still_an_error():
    r = C.check_locales({"a": "Hello %{user}", "b": "Bye"}, ["de"],
                        lambda _l: {"a": "Hallo %{user}", "b": "Tschüss %{user}"})
    assert r["ok"] is False, r
    assert any(i["key"] == "b" for i in r["placeholder_issues"]), r


def test_po_variable_used_elsewhere_is_still_an_error():
    src = HDR + '\nmsgid "Hello %{user}"\nmsgstr ""\n\nmsgid "Bye"\nmsgstr ""\n'
    tgt = DE_HDR + '\nmsgid "Hello %{user}"\nmsgstr "Hallo %{user}"\n\nmsgid "Bye"\nmsgstr "Tschüss %{user}"\n'
    assert run_po(src, tgt, "de")["ok"] is False


def test_yaml_top_level_key_has_no_section():
    src = F.read_yaml("en:\n  a: \"Hello %{user}\"\n  b: Bye\n")
    tgt = F.read_yaml("de:\n  a: \"Hallo %{user}\"\n  b: \"Tschüss %{user}\"\n")
    assert C.check_locales(src, ["de"], lambda _l: tgt)["ok"] is False


def test_yaml_section_variable_is_still_a_warning():
    src = F.read_yaml("en:\n  pager:\n    empty: \"No %{model} found\"\n    one: \"1 entry\"\n")
    tgt = F.read_yaml("eo:\n  pager:\n    empty: \"Neniu %{model}\"\n    one: \"1 %{model}\"\n")
    r = C.check_locales(src, ["eo"], lambda _l: tgt)
    assert r["ok"] is True and any("%{model}" in w["msg"] for w in r["warnings"]), r


# 3. an unquoted .strings key (InfoPlist.strings) is an entry, not a parse error -------------
def test_unquoted_strings_keys_are_entries():
    src = 'CFBundleDisplayName = "App";\n/* camera */\nNSCameraUsageDescription = "Needs the camera";\n'
    tgt = 'CFBundleDisplayName = "Aplikace";\n'
    s, t = F.read_strings(src), F.read_strings(tgt)
    assert s.notes == [] and t.notes == [], (s.notes, t.notes)
    assert s["CFBundleDisplayName"] == "App"
    r = C.check_locales(s, ["cs"], lambda _l: t)
    assert r["missing"] == {"cs": ["NSCameraUsageDescription"]}, r
    assert not any(f["msg"].startswith("parse error") for f in r["faults"]), r


# 4. a dropped =1 is forgiven in zh only when `other` still shows the number -----------------
def test_zh_other_without_the_number_is_still_reported():
    src = "{n, plural, =1 {one event} other {{n} events}}"
    r = C.check_locales({"a": src}, ["zh"], lambda _l: {"a": "{n, plural, other {事件}}"})
    assert r["ok"] is False, r


def test_zh_other_with_the_number_or_hash_passes():
    src = "{n, plural, =1 {one event} other {{n} events}}"
    for tgt in ("{n, plural, other {{n} 个事件}}", "{n, plural, other {# 个事件}}"):
        r = C.check_locales({"a": src}, ["zh"], lambda _l: {"a": tgt})
        assert r["ok"] is True, (tgt, r)
