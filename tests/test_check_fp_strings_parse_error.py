"""False positive of `check` from the study of 100 public projects (04.12), class (e): a syntax
error in a `.strings` file (an unescaped quote, a missing `;`) read as a missing key. It must be
reported once, as a parse error with its line. Synthetic files only; each case has its reverse.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kaeris import check as C  # noqa: E402
from kaeris import formats as F  # noqa: E402

SRC = ('/* Class = "NSMenuItem"; title = "Hide"; ObjectID = "Ab1-cd-234"; */\n'
       '"Ab1-cd-234.title" = "Hide";\n'
       '// a line comment\n'
       '"greeting" = "Say \\"hi\\"";\n'
       '"bye" = "Bye";\n')


def run(tgt_text):
    return C.check_locales(F.read_strings(SRC), ["cs"], lambda _l: F.read_strings(tgt_text))


def test_an_unescaped_quote_is_a_parse_error_not_a_missing_key():
    tgt = ('/* Class = "NSMenuItem"; title = "Skrýt"; ObjectID = "Ab1-cd-234"; */\n'
           '"Ab1-cd-234.title" = "Skrýt";\n'
           '"greeting" = "Řekni "ahoj"";\n'
           '"bye" = "Nashle";\n')
    r = run(tgt)
    assert r["missing"] == {}, r["missing"]
    err = [f for f in r["faults"] if f["key"] == "greeting"]
    assert err and err[0]["msg"].startswith("parse error at line 3"), r["faults"]
    assert r["ok"] is False


def test_a_missing_semicolon_is_a_parse_error_not_a_missing_key():
    tgt = ('"Ab1-cd-234.title" = "Skrýt"\n'
           '"greeting" = "Řekni \\"ahoj\\"";\n'
           '"bye" = "Nashle";\n')
    r = run(tgt)
    assert r["missing"] == {}, r["missing"]
    err = [f for f in r["faults"] if f["key"] == "Ab1-cd-234.title"]
    assert err and err[0]["msg"].startswith("parse error at line 1"), r["faults"]


def test_a_valid_file_with_comments_has_no_notes():
    tgt = ('/* Class = "NSMenuItem"; title = "Skrýt"; ObjectID = "Ab1-cd-234"; */\n'
           '// komentář "s uvozovkami"\n'
           '"Ab1-cd-234.title" = "Skrýt"; /* trailing */\n'
           '"greeting"="Řekni \\"ahoj\\"";\n'
           '"bye" =\n  "Nashle";\n')
    assert F.read_strings(tgt).notes == []
    assert F.read_strings(SRC).notes == []
    r = run(tgt)
    assert r["ok"] is True and r["faults"] == [] and r["missing"] == {}, r


def test_a_key_truly_absent_is_still_missing():
    tgt = ('"Ab1-cd-234.title" = "Skrýt";\n'
           '"bye" = "Nashle";\n')
    r = run(tgt)
    assert r["missing"] == {"cs": ["greeting"]}, r["missing"]
    assert not any(f["msg"].startswith("parse error") for f in r["faults"]), r["faults"]


def test_a_broken_line_next_to_a_good_copy_of_its_key_is_only_a_warning():
    tgt = ('"Ab1-cd-234.title" = "Skrýt";\n'
           '"greeting" = "Řekni \\"ahoj\\"";\n'
           '"greeting" = "Řekni "ahoj"";\n'
           '"bye" = "Nashle";\n')
    r = run(tgt)
    assert r["missing"] == {} and r["faults"] == [], r
    assert any(w["msg"].startswith("parse error at line 3") for w in r["warnings"]), r["warnings"]
