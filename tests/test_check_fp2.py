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


# 4. escaped or literal text is not a placeholder ----------------------------------------------
def ph_issues(src, tgt, lang="es"):
    return C.check_locales({"a": src}, [lang], lambda _l: {"a": tgt})["placeholder_issues"]


def test_vue_literal_braces_around_translated_word():
    assert ph_issues("{'{'}Notes{'}'}", "{'{'}Notas{'}'}") == []
    assert ph_issues("Mail {'@'} {name}", "Correo {'@'} {name}") == []


def test_vue_literal_that_was_broken_is_still_reported():
    assert ph_issues("Mail {'@'} {name}", "Correo {«@»} {name}")
    assert ph_issues("{'{'}Notes{'}'}", "Notas")


def test_icu_quoted_braces_are_text():
    assert ph_issues("Type '{'name'}' to insert {user}", "Escribe '{'nombre'}' para insertar {user}") == []


def test_quoted_placeholder_outside_icu_is_still_a_placeholder():
    assert ph_issues("Delete '{name}'?", "¿Eliminar?")


def test_json_literal_in_text_is_not_a_placeholder():
    assert ph_issues('Send {"user_id": "int"} as the body', 'Envía {"id_usuario": "int"} como cuerpo') == []
    assert ph_issues('Options {title: { text: "My Chart" }}', 'Opciones {title: { text: "Mi gráfico" }}') == []


def test_double_percent_is_a_literal_percent():
    assert ph_issues("Save 50%% now", "Ahorra 50 % ahora") == []
    assert ph_issues("Save 50% now", "Ahorra 50 %% ahora") == []
    assert ph_issues("%d%% done", "%d %% hecho") == []


def test_real_lost_placeholders_are_still_reported():
    assert ph_issues("Hello {name}", "Hola")
    assert ph_issues("%s files", "archivos")
    assert ph_issues("%d%% done", "%% hecho")
    assert ph_issues("100%%s %s", "100%%s")
