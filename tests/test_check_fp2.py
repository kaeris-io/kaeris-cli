"""Check false positives, round 2 (04.12): candidates 5, 4 and 7 of docs/CHECK-FP-1204-HANDOVER.md.
Each class has a correct pair (must stay silent) and a reverse pair (the real error next to it
must still be caught). Synthetic strings only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kaeris import check as C  # noqa: E402
from kaeris import detectors as D  # noqa: E402


def msgs(src, tgt, lang):
    return [f["msg"] for f in D.string_faults(src, tgt, lang)]


def errors(src, tgt, lang):
    return [f["msg"] for f in D.string_faults(src, tgt, lang) if f["severity"] == "error"]


def dropped(src, tgt, lang, ex="=1"):
    return [m for m in errors(src, tgt, lang) if f"exact-match branch {ex} " in m]


# 5. `one {…}` written instead of `=1 {…}` ----------------------------------------------------
SRC_EQ1 = "{n, plural, =1 {one event} other {{n} events}}"


def test_de_one_instead_of_exact_one_is_not_an_error():
    assert dropped(SRC_EQ1, "{n, plural, one {ein Termin} other {{n} Termine}}", "de") == []


def test_en_and_es_one_instead_of_exact_one_is_not_an_error():
    assert dropped(SRC_EQ1, "{n, plural, one {one event} other {{n} events}}", "en-GB") == []
    assert dropped(SRC_EQ1, "{n, plural, one {un evento} other {{n} eventos}}", "es") == []


def test_ru_one_covers_21_so_dropping_exact_one_stays_an_error():
    tr = "{n, plural, one {одно событие} few {{n} события} many {{n} событий} other {{n} события}}"
    assert dropped(SRC_EQ1, tr, "ru")


def test_fr_one_covers_0_so_dropping_exact_one_stays_an_error():
    assert dropped(SRC_EQ1, "{n, plural, one {un événement} other {{n} événements}}", "fr")


def test_source_with_its_own_one_keeps_exact_one_distinct():
    src = "{n, plural, =1 {just this one} one {# event} other {# events}}"
    assert dropped(src, "{n, plural, one {# Termin} other {# Termine}}", "de")


def test_offset_makes_one_a_different_number():
    src = "{n, plural, offset:1 =1 {only you} other {you and # others}}"
    assert dropped(src, "{n, plural, offset:1 one {nur du} other {du und # andere}}", "de")


def test_exact_one_dropped_without_one_stays_an_error():
    assert dropped(SRC_EQ1, "{n, plural, other {{n} Termine}}", "de")


def test_exact_zero_dropped_stays_an_error():
    src = "{n, plural, =0 {no events} =1 {one event} other {{n} events}}"
    tr = "{n, plural, one {ein Termin} other {{n} Termine}}"
    assert dropped(src, tr, "de", "=0")
    assert dropped(src, tr, "de", "=1") == []


# 7. a digit equal to N inside the exact arm =N ------------------------------------------------
def numbers(src, tgt, lang):
    return [m for m in msgs(src, tgt, lang) if m.startswith("number ")]


def test_digit_of_the_exact_arm_is_not_an_invented_number():
    assert numbers("{enabled} on", "{enabled, plural, =1{1 on} other{{enabled} on}}", "pt") == []
    assert numbers("{n, plural, =1 {a file} other {# files}}",
                   "{n, plural, =1 {1 Datei} other {# Dateien}}", "de") == []
    assert numbers("{n, plural, =2 {a pair} other {# items}}",
                   "{n, plural, =2 {2 Stück} other {# Stück}}", "de") == []


def test_number_outside_the_exact_arm_is_still_caught():
    r = numbers("{n, plural, =1 {a file} other {# files}} in the folder",
                "{n, plural, =1 {1 Datei} other {# Dateien}} in 5 Ordnern", "de")
    assert any("number 5 appears" in m for m in r), r
    r = numbers("{n} files",
                "1 {n, plural, =1 {1 Datei} other {# Dateien}}", "de")
    assert any("number 1 appears" in m for m in r), r


def test_other_digit_inside_the_exact_arm_is_still_caught():
    r = numbers("{n, plural, =1 {a file} other {# files}}",
                "{n, plural, =1 {2 Dateien} other {# Dateien}}", "de")
    assert any("number 2 appears" in m for m in r), r
