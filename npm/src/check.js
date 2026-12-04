// check — the "i18n firewall": a local, static comparison of a source (base-language) locale
// file against each target locale file. No network. Exits non-zero (see cli.js) when a locale
// is untranslated or a translated string lost or gained a placeholder.
import * as det from "./detectors.js";
import { flattenAll } from "./flatten.js";
import { loneCountToHash } from "./formats.js";
import * as ftl from "./ftl.js";
import { rx, strip, sorted, setDiff, setEq, cmp } from "./py.js";

// Percent-style placeholders (positional and %@ are tried before the bare %s/%d/... class)
const PERCENT_RE = rx("%\\d+\\$[@a-zA-Z]|%@|%[sdifxocegpnXOCEGP%]", "g");
// ${name} template-literal placeholders, scanned (and masked) before the brace scanner so a
// ${x} span is not also counted as a bare {x}: they are different families.
const DOLLAR_RE = rx("\\$\\{[\\w\\d]+\\}", "g");

// Balanced top-level {...} spans: plain named ({name}), doubled ({{name}}) and ICU
// ({count, plural, one {# item} other {# items}}) as one opaque span each.
function braceSpans(text) {
  const spans = [];
  let i = 0;
  const n = text.length;
  while (i < n) {
    if (text[i] === "{") {
      let depth = 1;
      let j = i + 1;
      while (j < n && depth > 0) {
        if (text[j] === "{") depth++;
        else if (text[j] === "}") depth--;
        j++;
      }
      if (depth === 0) {
        spans.push([i, j]);
        i = j;
        continue;
      }
    }
    i++;
  }
  return spans;
}

// A brace span reduced to the argument name: '{{name}}' -> '{name}', '{count, plural, ...}' -> '{count}'.
function braceIdentity(spanText) {
  let inner = strip(spanText, "{}");
  while (inner.startsWith("{") && inner.endsWith("}")) inner = inner.slice(1, -1);
  const name = strip(inner.split(",")[0]);
  return "{" + name + "}";
}

// The set of placeholder identities found in a string.
export function findPlaceholders(text) {
  if (typeof text !== "string") return new Set();
  const found = new Set();
  const chars = text.split("");
  const mask = (from, to) => {
    for (let i = from; i < to; i++) chars[i] = " ";
  };
  for (const m of text.matchAll(DOLLAR_RE)) {
    found.add(m[0]);
    mask(m.index, m.index + m[0].length);
  }
  // Escaped or literal text is not a placeholder (round 2, 04.12, item 4): an ICU-quoted single
  // brace `'{'` / `'}'` is blanked first, then a vue-i18n literal `{'@'}` is kept whole as a token.
  for (const m of chars.join("").matchAll(ICU_QUOTED_BRACE_RE)) mask(m.index, m.index + m[0].length);
  for (const m of chars.join("").matchAll(LITERAL_INTERPOLATION_RE)) {
    found.add(m[0]);
    mask(m.index, m.index + m[0].length);
  }
  const masked = chars.join("");
  const spans = braceSpans(masked);
  for (const [s, e] of spans) if (!isObjectLiteral(masked.slice(s, e))) found.add(braceIdentity(masked.slice(s, e)));
  for (const [s, e] of spans) mask(s, e);
  // `%%` is the printf escape of a literal percent sign, read so only when the string has
  // another printf token (plainly a format string); otherwise `%%` stays a token.
  const raw = chars.join("");
  let tokens = [...raw.replace(/%%/g, "  ").matchAll(PERCENT_RE)];
  if (!tokens.length) tokens = [...raw.matchAll(PERCENT_RE)];
  for (const m of tokens) found.add(m[0]);
  return found;
}

// vue-i18n literal interpolation: `{'@'}`, `{'{'}`, `{'it''s'}`
const LITERAL_INTERPOLATION_RE = rx("\\{'(?:[^']|'')*'\\}", "g");
// ICU MessageFormat quoting of a single brace: `'{'` and `'}'` are the characters themselves
const ICU_QUOTED_BRACE_RE = rx("(?<!\\{)'\\{'|'\\}'(?!\\})", "g");
const OBJECT_KEY_RE = rx("^\\s*[A-Za-z_$][\\w$]*\\s*:");

// `{"user_id": "int"}` or `{title: { text: "My Chart" }}`: a JSON / JS object shown in the text
function isObjectLiteral(spanText) {
  const inner = spanText.slice(1, -1);
  if (strip(inner).startsWith('"')) return true;
  return OBJECT_KEY_RE.test(inner) && inner.includes('"');
}

// A .po plural has msgstr[0], [1] and, for languages with more forms, [2]... Only the first two
// have a counterpart in the source; the rest are read against its plural form.
const EXTRA_FORM_RE = rx("⟦plural:\\d+⟧$");

// The source key this target key is compared against: itself, or for an extra plural form the
// source's plural form. null when there is none.
function sourceTwin(key, sourceFlat) {
  if (sourceFlat.has(key)) return key;
  const twin = key.replace(EXTRA_FORM_RE, "⟦plural⟧");
  return twin !== key && sourceFlat.has(twin) ? twin : null;
}

const SPEC_ANY_RE = rx("%(?:\\d+\\$)?[-+ #0]*[\\d.*]*(?:hh|h|ll|l|q|L|z|t|j)?[@dioupxXeEfgGcsSaAn]");
const NAMED_INT_RE = rx("^%\\([\\w\\d_]+\\)[-+ #0]*\\d*[diouxX]$");
const NAMED_ANY_RE = rx("%\\(([\\w\\d_]+)\\)[-+ #0]*\\d*(?:\\.\\d+)?[a-zA-Z]", "g");

// loneCountToHash, plus Python's named integer (`%(num)d years`) when it is the only specifier:
// the form may name its one number in words. See _lone_count in kaeris/check.py.
// In a translation (`source` given) the named integer is read as `#` only under the source's own
// name: a renamed `%(count)d` for `%(num)d` stays itself and is reported as renamed.
function loneCount(text, source = null) {
  const out = loneCountToHash(text);
  if (out !== text) return out;
  const m = loneNamed(text);
  if (m === null) return text;
  if (source !== null) {
    const sm = loneNamed(source);
    if (sm === null || sm[1] !== m[1]) return text;
  }
  return text.slice(0, m.index) + "#" + text.slice(m.index + m[0].length);
}

// The match of a Python named integer (`%(num)d`) that is the only specifier of `text`.
function loneNamed(text) {
  const named = [...text.matchAll(NAMED_ANY_RE)];
  if (named.length === 1 && NAMED_INT_RE.test(named[0][0]) && !SPEC_ANY_RE.test(text.replace(NAMED_ANY_RE, ""))) return named[0];
  return null;
}

// [key, source value, target value] for every key both sides have, in the source's order, then
// the extra plural forms the target has.
function* pairs(sourceFlat, targetFlat, optional = new Set()) {
  for (const [key, srcVal0] of sourceFlat) {
    if (targetFlat.has(key)) {
      let srcVal = srcVal0;
      let tgtVal = targetFlat.get(key);
      if (optional.has(key) && typeof srcVal === "string" && typeof tgtVal === "string") {
        [srcVal, tgtVal] = [loneCount(srcVal), loneCount(tgtVal, srcVal)];
      }
      yield [key, srcVal, tgtVal];
    }
  }
  for (const [key, tgtVal0] of targetFlat) {
    const twin = sourceTwin(key, sourceFlat);
    if (twin !== null && twin !== key) {
      let srcVal = sourceFlat.get(twin);
      let tgtVal = tgtVal0;
      if (optional.has(key) && typeof srcVal === "string" && typeof tgtVal === "string") {
        [srcVal, tgtVal] = [loneCount(srcVal), loneCount(tgtVal, srcVal)];
      }
      yield [key, srcVal, tgtVal];
    }
  }
}

// [missing, extra, placeholder issues] for one target locale.
export function diffLocale(sourceFlat, targetFlat, pair = true, optional = new Set()) {
  const missing = sorted([...sourceFlat.keys()].filter((k) => !targetFlat.has(k)));
  const extra = sorted([...targetFlat.keys()].filter((k) => sourceTwin(k, sourceFlat) === null));
  const issues = [];
  if (!pair) return [missing, extra, issues];
  for (const [key, srcVal, tgtVal] of pairs(sourceFlat, targetFlat, optional)) {
    if (typeof srcVal !== "string" || typeof tgtVal !== "string") continue;
    if (!strip(srcVal)) continue; // an empty source has nothing to compare against
    if (!strip(tgtVal)) continue; // an empty translation is reported as one (checkLocales)
    const srcPh = findPlaceholders(srcVal);
    const tgtPh = findPlaceholders(tgtVal);
    if (!setEq(srcPh, tgtPh)) issues.push({ key, missing: sorted(setDiff(srcPh, tgtPh)), added: sorted(setDiff(tgtPh, srcPh)) });
  }
  return [missing, extra, issues];
}

const CLDR_ORDER_LOCAL = ["zero", "one", "two", "few", "many", "other"];
// i18next v4 suffixes (`item_one`, `item_few`). The Rails / nested-object shape (`items.one`,
// `items.other`) is found by its parent instead: see pluralSets.
const I18N_SUFFIX_RE = /^(.+)_(zero|one|two|few|many|other)$/;
// i18next ordinals (`place_ordinal_one`) have their own categories; never held to cardinal ones.
const ORDINAL = "_ordinal";
const PLURAL_KEY = "⟦plural⟧";

// [[base, separator, forms]] for every plural set of the source, sorted by base then separator.
// A set needs both `one` and `other`; a dotted set also needs every key under its base to be a
// CLDR category. See _plural_sets in kaeris/check.py.
function pluralSets(sourceFlat) {
  const sets = new Map();
  const add = (base, sep, forms) => sets.set(`${base}\u0000${sep}`, [base, sep, forms]);
  const children = new Map();
  for (const key of sourceFlat.keys()) {
    const m = I18N_SUFFIX_RE.exec(key);
    if (m) {
      if (!sets.has(`${m[1]}\u0000_`)) add(m[1], "_", new Set());
      sets.get(`${m[1]}\u0000_`)[2].add(m[2]);
    }
    const dot = key.lastIndexOf(".");
    if (dot !== -1) {
      const head = key.slice(0, dot);
      if (!children.has(head)) children.set(head, new Set());
      children.get(head).add(key.slice(dot + 1));
    }
  }
  const nested = new Set(); // bases with something deeper than a direct child
  for (const key of sourceFlat.keys()) {
    const parts = key.split(".");
    for (let i = 1; i < parts.length - 1; i++) nested.add(parts.slice(0, i).join("."));
  }
  for (const [head, leaves] of children) {
    if ([...leaves].every((l) => CLDR_ORDER_LOCAL.includes(l)) && !nested.has(head)) add(head, ".", new Set(leaves));
  }
  return [...sets.values()]
    .filter(([, , f]) => f.has("one") && f.has("other"))
    .sort((a, b) => cmp(a[0], b[0]) || cmp(a[1], b[1]));
}

// [forms the language must have, or null when not known; true if `other` is all it has]
function languageForms(lang) {
  const baseLang = (lang || "").replace(/_/g, "-").split("-")[0].toLowerCase();
  if (det.NO_SINGULAR.has(baseLang)) return [new Set(["other"]), true];
  const required = det.CLDR_REQUIRED.get(baseLang);
  return [required && required.size ? new Set([...required, "other"]) : null, false];
}

// [faults, missing, extra] once every plural set is read by the TARGET language's forms: a
// Polish `item_one`/`item_other` pair lacks `item_few`/`item_many`; a Japanese file without
// `item_one` (or `items.one`, a .po msgid_plural, an ordinal's `_ordinal_one`) misses nothing.
// See _plural_set_faults in kaeris/check.py.
function pluralSetFaults(sourceFlat, targetFlat, missing, extra, lang) {
  const baseLang = (lang || "").replace(/_/g, "-").split("-")[0].toLowerCase();
  const [forms, single] = languageForms(lang);
  const faults = [];
  const owned = new Set();
  const optional = new Set();
  for (const [base, sep, srcForms] of pluralSets(sourceFlat)) {
    const other = `${base}${sep}other`;
    if (sep === "_" && base.endsWith(ORDINAL)) {
      if (targetFlat.has(other)) for (const c of srcForms) optional.add(`${base}${sep}${c}`);
      continue;
    }
    if (single && targetFlat.has(other)) for (const c of srcForms) optional.add(`${base}${sep}${c}`);
    if (!forms) continue;
    // 0.2.43 judged i18next `_` sets in its own table only: a dotted (Rails) or Welsh set warns.
    const old = sep === "_" && det.PLURAL_RED_SINCE_043.has(baseLang);
    for (const cat of sorted(forms)) {
      const key = `${base}${sep}${cat}`;
      owned.add(key);
      if (!sourceFlat.has(key) && !targetFlat.has(key)) {
        faults.push([`plural form missing: ${key} — ${baseLang} needs the ${CLDR_ORDER_LOCAL.filter((c) => forms.has(c)).join("/")} forms of '${base}'`,
          old ? det.ERROR : det.WARN]);
      }
    }
  }
  if (single) {
    // gettext: msgid_plural is the second form, and a one-form language has no second.
    for (const k of missing) {
      if (k.endsWith(PLURAL_KEY) && targetFlat.has(k.slice(0, -PLURAL_KEY.length))) optional.add(k);
    }
  }
  return [faults, missing.filter((k) => !optional.has(k)), extra.filter((k) => !owned.has(k))];
}

const onlyText = (flat) => new Map([...flat].filter(([, v]) => typeof v === "string"));

const RUBY_VAR_RE = rx("%\\{([\\w\\d_]+)\\}", "g");
const INVENTED_RUBY_RE = rx("^invented placeholder %\\{([\\w\\d_]+)\\} \\(not in source\\)$");
const sectionOf = (key) => (key.includes(".") ? key.slice(0, key.lastIndexOf(".")) : "");
const rubyVars = (text) => new Set([...text.matchAll(RUBY_VAR_RE)].map((m) => m[1]));

// {section: Rails `%{name}` variables its source strings use}. See _section_vars in kaeris/check.py.
function sectionVars(sourceFlat) {
  const out = new Map();
  for (const [key, val] of sourceFlat) {
    if (typeof val !== "string" || !key.includes(".")) continue;
    const sec = sectionOf(key);
    if (!out.has(sec)) out.set(sec, new Set());
    for (const v of rubyVars(val)) out.get(sec).add(v);
  }
  return out;
}

// The `%{name}` variables the translation adds that its source string lacks but a source string
// of the same section uses: a warning, not an error. See _sibling_vars in kaeris/check.py.
function siblingVars(key, srcVal, tgtVal, secVars) {
  if (typeof srcVal !== "string" || typeof tgtVal !== "string") return new Set();
  const inSrc = rubyVars(srcVal);
  const known = secVars.get(sectionOf(key)) ?? new Set();
  return new Set([...rubyVars(tgtVal)].filter((v) => !inSrc.has(v) && known.has(v)));
}

// Run the check across every target language. `loadTarget(lang)` returns the parsed locale for
// that language, or null if the file does not exist. Returns exactly what --json prints.
export function checkLocales(sourceObj, langs, loadTarget, glossary = null) {
  const sourceFlat = flattenAll(sourceObj);
  const optional = sourceObj.countOptional ?? new Set();
  const secVars = sourceObj.railsSections ? sectionVars(sourceFlat) : new Map();

  const result = {
    ok: true,
    missing: new Map(),
    extra: new Map(),
    placeholder_issues: [],
    missing_files: [],
    faults: [],
    warnings: [],
  };

  for (const lang of langs) {
    const targetObj = loadTarget(lang);
    if (targetObj === null) {
      result.missing_files.push(lang);
      result.missing.set(lang, sorted(sourceFlat.keys()));
      result.ok = false;
      continue;
    }
    const targetFlat = ftl.foldSingleForm(sourceFlat, flattenAll(targetObj));
    const pair = !targetObj.skipPairwise;
    // A .po target adds the slots its own Plural-Forms gives a single number (formats.readPo).
    const langOptional = new Set([...optional, ...(targetObj.countOptional ?? [])]);
    for (const note of targetObj.notes ?? []) {
      const rec = { lang, key: note.key ?? "", msg: note.msg };
      if (note.severity === "error") {
        result.faults.push({ ...rec, severity: "error" });
        result.ok = false;
      } else result.warnings.push({ ...rec, severity: "warn" });
    }
    const [missingAll, extra, issuesAll] = diffLocale(sourceFlat, targetFlat, pair, langOptional);
    const issues = [];
    for (const issue of issuesAll) {
      const twin = sourceTwin(issue.key, sourceFlat);
      const sib = siblingVars(issue.key, twin === null ? undefined : sourceFlat.get(twin), targetFlat.get(issue.key), secVars);
      const added = issue.added.filter((a) => !sib.has(a.slice(1, -1)));
      if (issue.missing.length || added.length) issues.push({ ...issue, added });
    }
    // A .strings entry the reader could not parse is reported by its note above, once, as a
    // parse error: not also as a missing key (formats.stringsUnread).
    const unread = targetObj.unread ?? new Set();
    const missingRead = missingAll.filter((k) => !unread.has(k));
    const [pluralFaults, missing, extraLeft] = pluralSetFaults(sourceFlat, targetFlat, missingRead, extra, lang);
    if (missing.length) {
      result.missing.set(lang, missing);
      result.ok = false;
    }
    for (const [msg, severity] of pluralFaults) {
      if (severity === det.ERROR) {
        result.faults.push({ lang, key: "", msg, severity: "error" });
        result.ok = false;
      } else result.warnings.push({ lang, key: "", msg, severity: "warn" });
    }
    if (extraLeft.length) result.extra.set(lang, extraLeft);
    for (const issue of issues) result.placeholder_issues.push({ lang, ...issue });
    if (issues.length) result.ok = false;
    // Per-string detectors on shared keys (RED faults + YELLOW warnings).
    if (pair) {
      for (const [key, srcVal, tgtVal] of pairs(sourceFlat, targetFlat, langOptional)) {
        if (typeof srcVal !== "string" || typeof tgtVal !== "string") continue;
        if (strip(srcVal) && !strip(tgtVal)) {
          result.warnings.push({ lang, key, severity: "warn", msg: "empty translation — the source has text" });
          continue;
        }
        const sib = siblingVars(key, srcVal, tgtVal, secVars);
        for (const f of det.stringFaults(srcVal, tgtVal, lang, glossary)) {
          const rec = { lang, key, msg: f.msg };
          const m = INVENTED_RUBY_RE.exec(f.msg);
          if (m && sib.has(m[1])) {
            const section = sectionOf(key) || "(top level)";
            result.warnings.push({ ...rec, severity: "warn", msg: `placeholder %{${m[1]}} is not in the source string, but other source strings of '${section}' use it: check that the code passes it here too` });
            continue;
          }
          if (f.severity === det.ERROR) {
            result.faults.push({ ...rec, severity: "error" });
            result.ok = false;
          } else result.warnings.push({ ...rec, severity: "warn" });
        }
      }
    }
    // File-level detectors (overflow / register / consistency) — YELLOW. They read text, and a
    // locale legitimately holds numbers, booleans, lists and nulls.
    if (pair) {
      for (const f of det.fileFaults(onlyText(sourceFlat), onlyText(targetFlat), lang))
        result.warnings.push({ lang, msg: f.msg, severity: "warn" });
    }
  }
  return result;
}
