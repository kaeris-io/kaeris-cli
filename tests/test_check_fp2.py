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
    r = numbers("{n, plural, =1 {1 file} other {# files}}",
                "{n, plural, =1 {1 Datei, 3 Ordner} other {# Dateien}}", "de")
    assert any("number 3 appears" in m for m in r), r


# The digit N is masked on BOTH sides (critic, round 2): a source that also has N in its own
# `=N` arm must not hide an extra or a lost N outside the arm.
def test_extra_digit_outside_the_arm_when_the_source_arm_has_it_too():
    r = numbers("{n, plural, =1 {1 file} other {# files}}",
                "1 x {n, plural, =1 {1 Datei} other {# Dateien}}", "de")
    assert any("number 1 appears" in m for m in r), r


def test_lost_digit_outside_the_arm_when_the_translation_arm_has_it_too():
    r = numbers("1 x {n, plural, =1 {1 file} other {# files}}",
                "{n, plural, =1 {1 Datei} other {# Dateien}}", "de")
    assert any("number 1 from the source is missing" in m for m in r), r


def test_extra_digit_in_the_other_arm_is_caught():
    src = "{count, plural, =1{Failed to edit 1 item} other{Failed to edit {count} items}}"
    tr = ("{count, plural, =1{1 Element konnte nicht bearbeitet werden} "
          "other{{count} 1 Elemente konnten nicht bearbeitet werden}}")
    r = numbers(src, tr, "de")
    assert any("number 1 appears" in m for m in r), r


def test_one_arm_answering_exact_one_keeps_its_digit_where_one_is_only_1():
    # Item 5 with a digit: pl `one` is 1 alone, so `one {1 utwór}` is the `=1 {1 song}` case.
    assert numbers("{n, plural, =1 {1 song} other {# songs}}",
                   "{n, plural, one {1 utwór} few {# utwory} many {# utworów} other {# utworu}}",
                   "pl") == []
    # ru `one` is also 21: its literal 1 is not the arm's own number, so it is still reported.
    r = numbers("{n, plural, =1 {1 song} other {# songs}}",
                "{n, plural, one {1 песня} few {# песни} many {# песен} other {# песни}}", "ru")
    assert any("number 1 appears" in m for m in r), r


def test_source_one_arm_answered_by_an_exact_one_arm_keeps_its_digit():
    # Corpus (fr): the source's `one {1 book}` is answered by `=1 {1 livre}`; both 1s are the
    # arm's own number, though fr `one` is not 1 alone.
    src = "{count, plural, zero{No books read} one{1 book read} other{{count} books read} }"
    assert numbers(src, "{count, plural, =0{Aucun livre lu} =1{1 livre lu} other{{count} livres lus} }", "fr") == []
    # a number really lost beside it is still reported
    r = numbers("{count, plural, one{1 book} other{{count} books on 2 shelves}}",
                "{count, plural, =1{1 livre} other{{count} livres}}", "fr")
    assert any("number 2" in m for m in r), r


# Critic, round 2: the early exit compared the counts BEFORE the mask, so the digit of one side's
# exact arm made up for an N lost or added outside the arm and nothing was reported. The counts
# with and without the arm's own digit differ exactly there.
def test_arm_digit_on_one_side_does_not_hide_a_lost_digit_outside():
    r = numbers("1 x {n, plural, =1 {a file} other {# files}}",
                "{n, plural, =1 {1 Datei} other {# Dateien}}", "de")
    assert any("number 1 from the source is missing" in m for m in r), r
    r = numbers("{n, plural, =1 {a file} other {# files}} in 1 folder",
                "{n, plural, =1 {1 Datei} other {# Dateien}} im Ordner", "de")
    assert any("number 1 from the source is missing" in m for m in r), r


def test_arm_digit_on_one_side_does_not_hide_an_added_digit_outside():
    r = numbers("{n, plural, =1 {1 file} other {# files}}",
                "{n, plural, =1 {eine Datei} other {# Dateien}} in 1 Ordner", "de")
    assert any("number 1 appears" in m for m in r), r


def test_source_one_arm_digit_does_not_hide_a_lost_digit_outside():
    r = numbers("Max 1: {n, plural, one {1 file} other {# files}}",
                "Max : {n, plural, =1 {1 fichier} other {# fichiers}}", "fr")
    assert any("number 1 from the source is missing" in m for m in r), r



def test_label_of_a_broken_construct_is_not_a_number():
    # The ICU check reports the broken construct; its `=0` label is syntax, not an invented 0.
    src = "{n, plural, =0 {Nothing} one {# item} other {# items}} in {place}"
    for tr, lang in [("{N, PLURAL, =0 {NOTHING} ONE {# ITEM} OTHER {# ITEMS}} IN {PLACE}", "pt-BR"),
                     ("{n, compte, =0 {Nothing} Suivant {# item} Autre {# items}} in {place}", "fr"),
                     ("{n, plural, =0  one {# item} other {# items}} in {place}", "de"),
                     ("{n, plural, = 0 {Nichts} one {# Ding} other {# Dinge}} in {place}", "de"),
                     ("{n, number, =0}Nichts in {place}", "de")]:
        assert numbers(src, tr, lang) == [], (tr, numbers(src, tr, lang))
    # a real 0 in prose is still a number
    r = numbers("{n, plural, =0 {Nothing} other {# items}}", "{n, plural, =0 {Nichts} other {# Dinge}} (0)", "de")
    assert any("number 0 appears" in m for m in r), r


# Critic, round 3: the plain-text label `= N {` was blanked anywhere, so a real number in prose
# before a placeholder (`1 {base} = 40 {quote}`) vanished on both sides. 0.2.49 reported each of
# these; the label is syntax only at the arm level of an ICU construct `{arg, word, …}`.
def test_prose_equals_number_before_a_placeholder_is_a_number():
    for src, tr, lang, added, lost in [
            ("1 {base} = 40 {quote}", "1 {base} = 4 {quote}", "de", "4", "40"),
            ("Price = 10 {currency}", "Preis = 100 {currency}", "de", "100", "10"),
            ("Rate {x}", "Rate = 5 {x}", "de", "5", None),
            ("Total = 5 USD {suffix}", "Gesamt = 50 USD {suffix}", "de", "50", "5"),
            ("Total =\n5 {unit}", "Gesamt =\n7 {unit}", "de", "7", "5"),
            ("Speed = 5 {unit}", "Tempo = 6 {unit}", "de", "6", "5"),
            ("Limit = 5 {unit}", "الحد = ٦ {unit}", "ar", "٦", "5")]:
        r = numbers(src, tr, lang)
        assert any(f"number {added} appears" in m for m in r), (tr, r)
        if lost:
            assert any(f"number {lost} from the source is missing" in m for m in r), (tr, r)


def test_native_digits_after_equals_are_the_same_number_in_every_port():
    # The label pattern reads ASCII digits only, in Python as in JavaScript (`\d` was Unicode in
    # Python and ASCII in JavaScript, so ۵ was a label in one port and a number in the other).
    # Outside a construct nothing is a label: 5 and ۵ / ٥ / ५ are one value, as 0.2.49 said.
    for tr, lang in [("حد = ۵ {unit}", "fa"), ("الحد = ٥ {unit}", "ar"), ("सीमा = ५ {unit}", "hi")]:
        assert numbers("Limit = 5 {unit}", tr, lang) == [], (tr, numbers("Limit = 5 {unit}", tr, lang))


def test_label_of_a_construct_with_a_translated_keyword_is_not_a_number():
    # corpus rows: the keyword and the separators translated, the construct left unclosed
    for src, tr, lang in [
            ("{count, number, =0} no photos in this area", "{count, number, =0}這個區域裡面沒有照片", "zh-Hant"),
            ("{number, plural, =0 {# user} one {# user} other {# users}}",
             "{number، plural، = 0 {# user} واحد {# user} آخر {# users}}", "ar"),
            ("{number, plural, =0 {# users} one {# user} other {# users}} with this role",
             "{സംഖ്യ, ബഹുവചനം, = 0 {# ഉപയോക്താക്കൾ} ഈ റോളുള്ള ഒരു {# ഉപയോക്താവ്} മറ്റൊരാൾ {# ഉപയോക്താക്കൾ}", "ml")]:
        assert numbers(src, tr, lang) == [], (tr, numbers(src, tr, lang))


def test_broken_construct_label_does_not_hide_a_lost_number_beside_it():
    r = numbers("{n, plural, =0 {Nothing} other {# items}} max 5",
                "{n, plural, = 0 {Nichts} other {# Dinge}} max", "de")
    assert any("number 5 from the source is missing" in m for m in r), r


def test_label_blanking_is_linear_on_long_strings():
    import time
    for s in ["{a, b, " * 30000, "{a, b, =1 {" * 20000, ", =1 x" * 30000, "{" * 100000 + "=1 {" * 20000,
              "{a, plural, " + " " * 200000 + "=1 {", "{a, b, " + "}" * 200000]:
        t = time.perf_counter()
        D._numeric_faults(s, s + " 7", "de")
        assert time.perf_counter() - t < 2, s[:20]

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
    assert ph_issues("%d%% done", "%d %% hecho") == []
    assert ph_issues("%d percent left", "Quedan %d%%") == []
    assert ph_issues("%s: 50%% off", "%s: 50 % de descuento") == []
    assert ph_issues("%(n)s files, 100%% done", "%(n)s archivos, 100%% hecho") == []


def test_double_percent_in_a_string_that_is_never_formatted_is_reported():
    # gettext `no-python-format`: no printf token, so `%%` would show literally
    assert ph_issues("% of parent", "%% del pare")
    assert ph_issues("Save 50%% now", "Ahorra 50 % ahora")


def test_real_lost_placeholders_are_still_reported():
    assert ph_issues("Hello {name}", "Hola")
    assert ph_issues("%s files", "archivos")
    assert ph_issues("%d%% done", "%% hecho")
    assert ph_issues("100%%s %s", "100%%s")


def test_number_seen_only_after_the_arm_mask_is_named_not_a_crash():
    # Found in round 4: the raw text reads `=1 {x} 2` as one run "1   2" (key 12); without the
    # arm's label the translation has 2, a key the raw display table does not hold. Python raised
    # KeyError and JavaScript printed "number undefined"; 0.2.49 had no mask and said "1   2".
    r = numbers("{n, plural, =1 {one {x}} other {#}}", "{n, plural, =1 {x} 2 other {#}}", "de")
    assert r == ["number 2 appears in the translation but not the source"], r
    r = numbers("{n, select, =5 {name} 3}", "{n, select, =5 {a}}", "de")
    assert r == ["number 3 from the source is missing or changed in the translation"], r


LOST5 = "number 5 from the source is missing or changed in the translation"
ADDED6 = "number 6 appears in the translation but not the source"


def test_quoted_brace_does_not_hide_prose_after_the_construct():
    # Critic, round 4: `'{'` is a quoted literal in ICU, not an open brace; counted as one, the
    # construct never closed and `= 5 {unit}` after it read as its arm label (0.2.49 reported it)
    q = "{n, plural, one {a '{' b} other {#}}"
    r = numbers(q + " = 5 {unit}", q + " = 6 {unit}", "de")
    assert ADDED6 in r and LOST5 in r, r
    r = numbers("{n, plural, one {#} other {#}} = 5 {unit}", q + " = 6 {unit}", "de")
    assert ADDED6 in r and LOST5 in r, r
    # `''` is a literal apostrophe and opens no quote; `'` before a letter is a literal too
    for q in ("{n, plural, one {l''{x}} other {#}}", "{n, plural, one {it's {x}} other {#}}"):
        r = numbers(q + " = 5 {unit}", q + " = 6 {unit}", "de")
        assert ADDED6 in r and LOST5 in r, (q, r)
    # a quoted brace inside an arm keeps the construct whole: its labels are still syntax
    r = numbers("{n, plural, =0 {a '{' b} other {#}}", "{n, plural, = 0 {a '{' b} other {#}}", "de")
    assert not any("number 0" in m for m in r), r


def test_one_set_of_spaces_around_a_label_in_every_port():
    # Critic, round 4: U+FEFF is `\s` in JavaScript but not str.isspace in Python
    for ws in ("﻿", " ", "　", "​"):
        r = numbers("{n, plural, =0 {none} other {#}}", "{n, plural," + ws + "= 0 {kein} other {#}}", "de")
        assert not any("number 0" in m for m in r), (hex(ord(ws)), r)


def test_cjk_commas_and_offset_in_the_head_of_a_construct():
    # Critic, round 4: `，` / `、` as separators and `offset:N` after the head; 0.2.49 was silent on 0
    for src, tr, lang in [
            ("{n, plural, =0 {No items} other {# items}}", "{n，plural，=0 {没有项目} other {# 个项目}}", "zh"),
            ("{n, plural, =0 {No items} other {# items}}", "{n、plural、=0 {項目なし} other {# 項目}}", "ja"),
            ("{n, plural, offset:1 =0 {nobody} other {# people}}",
             "{N, PLURAL, offset:1 =0 {NIEMAND} other {# LEUTE}}", "de"),
            ("{n, plural, offset:1 =0 {nobody} other {# people}}",
             "{n, plural, offset:1 = 0 {niemand} other {# Leute}}", "de"),
            ("{n, plural, =0 {none} other {# items}}", "{n, множественное число, =0 {ничего} other {# штук}}", "ru")]:
        r = numbers(src, tr, lang)
        assert not any("number 0" in m for m in r), (tr, r)
    # a real number after such a construct is still a number
    r = numbers("{n，plural，=0 {无} other {#}} 共 5 {unit}", "{n，plural，=0 {无} other {#}} 共 6 {unit}", "zh")
    assert ADDED6 in r and LOST5 in r, r
