"""False positives of `check` from the study of 100 public projects (04.12): class (b) a Rails
variable the code passes to every key of a section, class (c) a placeholder issue repeating an
empty translation. Synthetic strings only; each case has its reverse beside it.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kaeris import check as C  # noqa: E402
from kaeris import formats as F  # noqa: E402

# The section rule is Rails', so the source is read as Rails YAML (review 04.12, item 2).
SRC = F.read_yaml('en:\n  pager:\n    empty: "No %{model} found"\n    single: "Showing <b>1</b> entry"\n'
                  '    all: "Showing <b>all %{n}</b> entries"\n  other:\n    title: "Hello %{user}"\n')


def run(tgt, lang="eo"):
    return C.check_locales(SRC, [lang], lambda _l: tgt)


def tgt_with(single):
    return {"pager": {"empty": "Neniu %{model} trovita", "single": single,
                      "all": "Montras <b>ĉiujn %{n}</b> erojn"},
            "other": {"title": "Saluton %{user}"}}


# (b) a variable the source passes to a sibling key of the same section -----------------------
def test_a_section_variable_is_a_warning_not_an_error():
    r = run(tgt_with("Montras <b>1</b> %{model}"))
    assert r["placeholder_issues"] == [], r
    assert not any("%{model}" in f["msg"] for f in r["faults"]), r
    warned = [w for w in r["warnings"] if w.get("key") == "pager.single" and "%{model}" in w["msg"]]
    assert warned, r["warnings"]
    assert r["ok"] is True


def test_a_variable_no_sibling_has_is_still_an_error():
    r = run(tgt_with("Montras <b>1</b> %{count}"))
    assert any(i["key"] == "pager.single" and i["added"] == ["{count}"] for i in r["placeholder_issues"]), r
    assert any("invented placeholder %{count}" in f["msg"] for f in r["faults"]), r
    assert r["ok"] is False


def test_a_variable_of_another_section_is_still_an_error():
    r = run(tgt_with("Montras <b>1</b> %{user}"))
    assert any(i["key"] == "pager.single" and "{user}" in i["added"] for i in r["placeholder_issues"]), r
    assert r["ok"] is False


def test_a_lost_section_variable_is_still_an_error():
    tgt = tgt_with("Montras <b>1</b> eron")
    tgt["pager"]["empty"] = "Nenio trovita"
    r = run(tgt)
    assert any(i["key"] == "pager.empty" and i["missing"] == ["{model}"] for i in r["placeholder_issues"]), r
    assert r["ok"] is False


# (c) an empty translation is reported once, as an empty translation -------------------------
def test_an_empty_translation_is_not_also_a_placeholder_issue():
    for empty in ("", "   "):
        tgt = tgt_with("Montras <b>1</b> eron")
        tgt["other"]["title"] = empty
        r = run(tgt)
        assert r["placeholder_issues"] == [], r
        assert [w for w in r["warnings"] if w.get("key") == "other.title"
                and w["msg"] == "empty translation — the source has text"], r["warnings"]


def test_a_translation_that_drops_the_placeholder_is_still_an_issue():
    tgt = tgt_with("Montras <b>1</b> eron")
    tgt["other"]["title"] = "Saluton"
    r = run(tgt)
    assert any(i["key"] == "other.title" and i["missing"] == ["{user}"] for i in r["placeholder_issues"]), r
    assert r["ok"] is False
