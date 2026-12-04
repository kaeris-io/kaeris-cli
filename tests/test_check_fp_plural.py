"""False positives of `check` in plural branches (study of 100 public projects, 04.12, class (a)).

Every case is a minimal synthetic string; none copies a project's text. Each false positive has
a reverse case beside it: the real error of the same kind is still reported.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kaeris import check as C  # noqa: E402
from kaeris import detectors as det  # noqa: E402
from kaeris import formats as fm  # noqa: E402


def msgs(src, tgt, lang):
    return [f["msg"] for f in det.string_faults(src, tgt, lang)]


def ph(src, tgt, lang):
    return [m for m in msgs(src, tgt, lang) if "placeholder" in m]


SRC_FILES = "{count, plural, one {{count} file} other {{count} files}}"


# (a1) CLDR word forms: Arabic zero/one/two and Hebrew one/two name exactly one number ---------
def test_arabic_word_forms_may_leave_the_count_out():
    tgt = ("{count, plural, zero {لا ملفات} one {ملف واحد} two {ملفان} "
           "few {{count} ملفات} many {{count} ملفا} other {{count} ملف}}")
    assert ph(SRC_FILES, tgt, "ar") == []


def test_arabic_few_without_the_count_is_still_reported():
    tgt = ("{count, plural, zero {لا ملفات} one {ملف واحد} two {ملفان} "
           "few {ملفات} many {{count} ملفا} other {{count} ملف}}")
    assert any("{count} is missing from some plural/select arms" in m for m in ph(SRC_FILES, tgt, "ar"))


def test_hebrew_word_forms_may_leave_the_count_out():
    tgt = "{count, plural, one {קובץ אחד} two {שני קבצים} other {{count} קבצים}}"
    assert ph(SRC_FILES, tgt, "he") == []


def test_russian_one_without_the_count_is_still_reported():
    # Russian `one` is 1, 21, 31...: a word alone renders "файл" for 21.
    tgt = "{count, plural, one {файл} few {{count} файла} many {{count} файлов} other {{count} файла}}"
    assert any("{count} is missing from some plural/select arms" in m for m in ph(SRC_FILES, tgt, "ru"))


def test_a_word_form_still_owes_the_other_placeholders():
    src = "{count, plural, one {{count} file in {folder}} other {{count} files in {folder}}}"
    tgt = "{count, plural, one {קובץ אחד} two {שני קבצים ב-{folder}} other {{count} קבצים ב-{folder}}}"
    assert any("{folder} is missing from some plural/select arms" in m for m in ph(src, tgt, "he"))


# (a2) the count of a placeholder is per ICU branch, not a sum ---------------------------------
def test_plain_source_with_a_plural_translation_is_not_a_duplicate():
    src = "{enabled} of {total} tasks on"
    tgt = ("{total, plural, =0{{total} tarefas} =1{1 tarefa} other{{total} tarefas}} · "
           "{enabled, plural, =0{{enabled} ligadas} =1{1 ligada} other{{enabled} ligadas}}")
    assert ph(src, tgt, "pt") == []


def test_a_placeholder_repeated_after_the_plural_is_still_a_duplicate():
    src = "{count, plural, one {# file} other {# files}}"
    tgt = "{count, plural, one {# Datei} other {# Dateien}} {count}"
    assert any("{count} appears 2× vs 1× in source (duplicated)" in m for m in ph(src, tgt, "de"))


def test_a_placeholder_repeated_inside_one_branch_is_still_a_duplicate():
    src = "{n} of {total} tasks on"
    tgt = "{n} von {total, plural, one {{total} Aufgabe} other {{total} {total} Aufgaben}}"
    assert any(m.startswith("placeholder {total} appears") and m.endswith("(duplicated)")
               for m in ph(src, tgt, "de"))


# (a3) languages without a singular do not owe `=1` -------------------------------------------
SRC_EXACT = "{n, plural, =0 {no events} =1 {one event} other {{n} events}}"


def test_chinese_japanese_korean_may_drop_the_exact_one():
    for lang, tgt in (("zh", "{n, plural, =0 {没有事件} other {{n} 个事件}}"),
                      ("ja", "{n, plural, =0 {イベントなし} other {{n} 件のイベント}}"),
                      ("ko", "{n, plural, =0 {이벤트 없음} other {이벤트 {n}개}}")):
        assert not any("=1" in m for m in msgs(SRC_EXACT, tgt, lang)), lang


def test_german_dropping_the_exact_one_is_still_reported():
    tgt = "{n, plural, =0 {keine Termine} other {{n} Termine}}"
    assert any("exact-match branch =1" in m for m in msgs(SRC_EXACT, tgt, "de"))


def test_chinese_dropping_the_exact_zero_is_still_reported():
    tgt = "{n, plural, =1 {一个事件} other {{n} 个事件}}"
    assert any("exact-match branch =0" in m for m in msgs(SRC_EXACT, tgt, "zh"))


# (a4) gettext: a Hebrew msgstr[0]/[1] is one number, written with a named Python spec ---------
PO_SRC = '''msgid ""
msgstr ""
"Content-Type: text/plain; charset=UTF-8\\n"

msgid "%(num)d year"
msgid_plural "%(num)d years"
msgstr[0] ""
msgstr[1] ""
'''

HE_HEADER = ('"Language: he\\n"\n"Content-Type: text/plain; charset=UTF-8\\n"\n'
             '"Plural-Forms: nplurals=3; plural=(n == 1 && n % 1 == 0) ? 0 : '
             '(n == 2 && n % 1 == 0) ? 1: 2;\\n"\n')


def run_po(target_text, lang):
    src = fm.read_po(PO_SRC, "source")
    tgt = fm.read_po(target_text, "target", lang)
    return C.check_locales(src, [lang], lambda _l: tgt)


def test_hebrew_po_word_forms_may_leave_a_named_count_out():
    tgt = ('msgid ""\nmsgstr ""\n' + HE_HEADER + '\n'
           'msgid "%(num)d year"\nmsgid_plural "%(num)d years"\n'
           'msgstr[0] "שנה"\nmsgstr[1] "שנתיים"\nmsgstr[2] "%(num)d שנים"\n')
    r = run_po(tgt, "he")
    assert r["faults"] == [] and r["placeholder_issues"] == [], r
    assert r["ok"] is True


def test_hebrew_po_last_form_without_the_count_is_still_reported():
    tgt = ('msgid ""\nmsgstr ""\n' + HE_HEADER + '\n'
           'msgid "%(num)d year"\nmsgid_plural "%(num)d years"\n'
           'msgstr[0] "שנה"\nmsgstr[1] "שנתיים"\nmsgstr[2] "שנים"\n')
    r = run_po(tgt, "he")
    assert r["ok"] is False
    assert any("%(num)d" in f["msg"] for f in r["faults"]) or r["placeholder_issues"], r


def test_russian_po_few_without_the_count_is_still_reported():
    ru_header = ('"Language: ru\\n"\n"Content-Type: text/plain; charset=UTF-8\\n"\n'
                 '"Plural-Forms: nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && '
                 'n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);\\n"\n')
    tgt = ('msgid ""\nmsgstr ""\n' + ru_header + '\n'
           'msgid "%(num)d year"\nmsgid_plural "%(num)d years"\n'
           'msgstr[0] "%(num)d год"\nmsgstr[1] "года"\nmsgstr[2] "%(num)d лет"\n')
    r = run_po(tgt, "ru")
    assert r["ok"] is False, r
