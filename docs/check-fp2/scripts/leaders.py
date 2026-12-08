"""Leaders run for check round 2 (items 5/4/7), synthetic strings only. Local, no network.

    python -I leaders.py <out_dir> <cli_checkout> <python_with_0.2.49> <python_for_branch> <i18n_check_index_js>

<python_with_0.2.49>: a clean venv with `pip install kaeris==0.2.49`. <python_for_branch>: any
Python; it runs with PYTHONPATH=<cli_checkout>. <i18n_check_index_js>: dist/bin/index.js of
`npm i @lingual/i18n-check@0.9.5`. Writes <out_dir>/cases/<id>/{en,<lang>}.json and prints,
per case, the exit code and the lines each tool said."""
import json
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
OUT, W, PY049, PYBR, LINGUAL = sys.argv[1:6]
EQ1 = "{n, plural, =1 {one event} other {{n} events}}"
C = [
    # id, truth, lang, source, translation
    ("5", "ok", "de", EQ1, "{n, plural, one {ein Termin} other {{n} Termine}}"),
    ("5r-ru", "err", "ru", EQ1, "{n, plural, one {одно событие} few {{n} события} many {{n} событий} other {{n} события}}"),
    ("5r-fr", "err", "fr", EQ1, "{n, plural, one {un événement} other {{n} événements}}"),
    ("7", "ok", "pt", "{enabled} on", "{enabled, plural, =1{1 on} other{{enabled} on}}"),
    ("7b", "ok", "de", "{n, plural, =1 {a file} other {# files}}", "{n, plural, =1 {1 Datei} other {# Dateien}}"),
    ("7r", "err", "de", "{n, plural, =1 {a file} other {# files}} in the folder",
     "{n, plural, =1 {1 Datei} other {# Dateien}} in 5 Ordnern"),
    ("7r2", "err", "de", "{n, plural, =1 {a file} other {# files}}", "{n, plural, =1 {2 Dateien} other {# Dateien}}"),
    # round 2 critic: the source arm also says 1, the translation adds or loses a 1 beside it
    ("7r3", "err", "de", "{n, plural, =1 {1 file} other {# files}}", "1 x {n, plural, =1 {1 Datei} other {# Dateien}}"),
    ("7r4", "err", "de", "1 x {n, plural, =1 {1 file} other {# files}}", "{n, plural, =1 {1 Datei} other {# Dateien}}"),
    ("7r5", "err", "de", "{count, plural, =1{Failed to edit 1 item} other{Failed to edit {count} items}}",
     "{count, plural, =1{1 Element konnte nicht bearbeitet werden} other{{count} 1 Elemente konnten nicht bearbeitet werden}}"),
    # round 3 (critic, round 2): only ONE side's arm has the digit, the other side lost or added a 1
    ("7r6", "err", "de", "1 x {n, plural, =1 {a file} other {# files}}", "{n, plural, =1 {1 Datei} other {# Dateien}}"),
    ("7r7", "err", "de", "{n, plural, =1 {a file} other {# files}} in 1 folder",
     "{n, plural, =1 {1 Datei} other {# Dateien}} im Ordner"),
    ("7r8", "err", "fr", "Max 1: {n, plural, one {1 file} other {# files}}",
     "Max : {n, plural, =1 {1 fichier} other {# fichiers}}"),
    ("7r9", "err", "de", "{n, plural, =1 {1 file} other {# files}}",
     "{n, plural, =1 {eine Datei} other {# Dateien}} in 1 Ordner"),
    ("4-vue", "ok", "es", "{'{'}Notes{'}'}", "{'{'}Notas{'}'}"),
    ("4-icu", "ok", "es", "Type '{'name'}' to insert {user}", "Escribe '{'nombre'}' para insertar {user}"),
    ("4-json", "ok", "es", 'Example: {"label": "Save"}', 'Ejemplo: {"label": "Guardar"}'),
    ("4-pct", "ok", "es", "%d percent remaining", "Quedan %d%%"),
    ("4r-vue", "err", "es", "Mail {'@'} {name}", "Correo {«@»} {name}"),
    ("4r-name", "err", "es", "Hello {name}", "Hola"),
    ("4r-pct", "err", "es", "%d%% done", "%% hecho"),
    # round 2 critic: a string with no printf token is never formatted, so `%%` shows literally
    ("4r-pct2", "err", "es", "% of parent", "%% del pare"),
]


def run(cmd, cwd, env=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    lines = [ln.strip() for ln in (r.stdout + r.stderr).splitlines() if ln.strip()]
    return r.returncode, lines


env_br = dict(os.environ, PYTHONPATH=W, KAERIS_NO_UPDATE_CHECK="1")
env_049 = dict(os.environ, KAERIS_NO_UPDATE_CHECK="1")
env_049.pop("PYTHONPATH", None)
for cid, truth, lang, src, tgt in C:
    d = os.path.join(OUT, "cases", cid)
    os.makedirs(d, exist_ok=True)
    for name, val in (("en", src), (lang, tgt)):
        with open(os.path.join(d, f"{name}.json"), "w", encoding="utf-8") as fh:
            json.dump({"k": val}, fh, ensure_ascii=False)
    print(f"=== #{cid} [{truth}] {lang}")
    args = ["check", "--source", "en.json", "--langs", lang]
    for tag, py, env in (("0.2.49", PY049, env_049), ("branch", PYBR, env_br)):
        code, lines = run([py, "-m", "kaeris", *args], d, env)
        print(f"  {tag}: exit {code}")
        for ln in lines:
            print("     ", ln[:160])
    code, lines = run(["node", LINGUAL, "--locales", d, "--source", "en", "--format", "react-intl"], d)
    print(f"  i18n-check: exit {code}")
    for ln in lines:
        if ln.startswith(("│", "Found", "No ", "Error", "error")):
            print("     ", ln[:160])
