kaeris 0.2.47

## Translate writes every plural form the target language needs

In 0.2.46 an ICU plural got the Polish `few`/`many` forms, but an i18next `items_one`/`items_other`
pair or a nested `one`/`other` object came back with only the source's two forms. For an i18next
pair `kaeris check` then failed on the file translate had just written; for nested JSON and YAML it
printed a warning. Now:

- i18next `items_one`/`items_other`, nested JSON and Rails YAML `items.one`/`items.other` get
  the forms `kaeris check` asks for: Polish, Russian and Ukrainian `few` and `many`, Arabic all
  six, Czech and Slovak `few`. A form check does not ask for (French `many`) is not written.
- `.po`: each `msgstr[i]` gets its own form, in the order the target's `Plural-Forms` numbers
  them (Polish, Russian or Latvian `%d` entries, for example). Polish
  `msgstr[2]` is the `many` form, not a copy of `msgstr[1]`. This is done only for an entry
  where every form the model can give passes the placeholder comparison of `kaeris check`
  0.2.46 and 0.2.47 for its slot.
- Where the source and the language already show that this cannot hold, the entry is
  translated exactly as 0.2.46 translated it, in the same request, and translate says nothing
  about it:
  - Arabic and Hebrew entries with a number (`%d`, `%(count)s`, `{count}`): their slots for one
    number may leave the number out, and `kaeris check` 0.2.46 calls that a lost placeholder;
  - Russian and Ukrainian Django entries (`%(count)s`): `msgstr[0]` also stands for 21, 31… and
    would need `%(count)s`, which `check` compares with a msgid that has none;
  - Latvian, when the singular has no number ("One message"): `msgstr[1]` also stands for 21,
    31… and needs the number;
  - Japanese, Chinese, Korean, Vietnamese, Thai, Indonesian and Malay, when the singular lacks
    the plural's number: Django `%(count)s`, brace `{count}`, or two conversions ("One message
    from %s" / "%d messages from %s"). The one slot keeps the singular, as 0.2.46 wrote it.
- Japanese, Chinese, Korean, Vietnamese, Thai, Indonesian and Malay `.po` with a lone `%d`:
  `msgstr[0]`, the only slot, now holds the plural form ("%d files"). 0.2.46 put the singular
  there ("One file"), which these languages then showed for every number. This is a fix.
- When the model's answer cannot fill every slot of an entry with its own form, that entry
  gets the translations of its msgid and msgid_plural from the same request, as 0.2.46 wrote
  it (`msgstr[2]` repeats `msgstr[1]`), and translate says so (below). No second request is
  made for it.
- JSON and YAML in Japanese, Chinese, Korean, Vietnamese, Thai, Indonesian and Malay: nothing is
  added, and each key is translated on its own, as in 0.2.46.
- i18next `_zero` and Rails `zero` mean "the count is 0" in every language, so they are
  translated as that, as in 0.2.46. "Your cart is empty" stays "Your cart is empty".
- A form is never filled with the text of another form without a word. The plural's own keys
  go to the model in the same request as the plural, in the batches 0.2.46 makes. If the
  model's answer misses a form, or is not a usable plural at all, those keys' translations are
  written, as in 0.2.46: no second request, the same money, the same exit code. A form the
  language needs that the source lacks is then missing (JSON: `kaeris check` names it, as with
  0.2.46), or a `.po` slot repeats `msgstr[1]`: translate names that plural.
- When the model writes the number as `#`, translate puts the plural's own count placeholder
  there: `{{count}}`, `%{count}`, `{count}`, `%d`. When it cannot tell which placeholder is the
  number, the plural's own keys' translations are written, as in 0.2.46.
- A plural whose source text holds a `#` of its own ("{{count}} posts in #general") is
  translated key by key, as in 0.2.46, and gets no new forms: a `#` in the answer could not be
  told from the number.
- i18next ordinals (`place_ordinal_*`) are translated key by key, as before.
- Android XML and Fluent are translated exactly as before, for every client.

What translate prints when a plural could not get every form of its own:

```
! 1 plural(s) not written in every form of their own:
    [pl] '%d file': the answer had no many form; written as before 0.2.47: msgstr[0] (one) holds the singular, msgstr[2] (many) repeats msgstr[1] (few)
```

The exit code does not change: the file is what 0.2.46 wrote, and `kaeris check` cannot see
which word stands in a slot, so it passes such a `.po` as it did with 0.2.46.

The forms come from the KAERIS server. The CLI asks for them in every request; a server that
does not add them translates the file as it did for 0.2.46.

## What it costs

- The first `--only-new` run after the update sends every plural set that lacks a form its
  language needs, once, and those strings are charged. This hits Polish, Russian, Ukrainian,
  Czech, Slovak, Croatian, Serbian, Lithuanian, Romanian, Latvian, Slovenian, Hebrew and Arabic.
  German, French, Spanish and Japanese sets are not sent again.
- If the forms still are not there after that run (the model lost one, or wrote the number in a
  way no placeholder can stand for), the set is written into `kaeris.lock` and not sent again
  until its source text changes. Translate says so; `kaeris check` names the missing forms, as
  with 0.2.46. A set the server never completes (a form with an unbalanced brace, an ICU select
  inside, a `#` of its own) is not sent for that at all.
- An edited form sends its whole set only where that adds forms (Polish, Arabic…); in German
  or Japanese the edited key goes alone, as in 0.2.46.
- A full run (`--no-only-new`) pays for those sets every time. The project memory holds the
  source's forms, so a Polish set is never complete from memory.
- Without project memory (`--no-tm`, or a first run) a full run makes the requests 0.2.46
  makes and is charged the same: the plurals ride in the requests of their own keys. With
  project memory, a plural whose own keys all come from memory has no request of theirs to ride
  in, so it goes in one extra request of plurals only at the end. That request failing never
  fails the language: each such plural falls back to its keys.
- When the provider fails (HTTP 500, retries, a provider outage), the files, the exit code and
  the charge are those of 0.2.46 in the same failure.
- The GitHub Action (v2) installs `kaeris>=0.2.39`, so it picks up 0.2.47 on its next run with no
  change on your side. Its first run in these languages will cost more than usual.

## `--only-new`

- A plural set that lacks a form the target language needs is sent again, whole, and
  `kaeris check` is green afterwards. An edit to one form re-sends its set.
- A new form is written next to its siblings (`items_few` inside `cart`), not at the top
  of the file as a key named `"cart.items_few"`.
- Against a server that does not add forms, a set is not sent just to complete it, so a run
  costs nothing when nothing changed.
- "N of them come from the project memory" no longer counts plural sets the server translates
  again (a Polish set: the memory has only the source's forms).

## Check: `.po` slots that stand for one number

A `.po` slot may leave the number out when the file's `Plural-Forms` formula picks it for
exactly one value of n: Arabic `msgstr[1]` (one) and `msgstr[2]` (two), Hebrew `msgstr[1]`
(two). `msgstr[1] "ملف واحد"` passes; 0.2.46 called it a lost `%d`. This holds only when:

- the formula is sound (every slot it gives exists),
- it gives the same slot for every n as the formula KAERIS writes for the file's language,
- the file's `Language:` is the language you check it as (`--langs`),
- the formula is at most 1000 characters and plainly written, with ASCII spaces, tabs and
  digits only (a no-break space, a BOM or Arabic-Indic digits are not read).

Otherwise the 0.2.46 reading applies.

| In a target `.po` | 0.2.46 | 0.2.47 |
|---|---|---|
| `ar` `msgstr[1]` / `msgstr[2]`, `he` `msgstr[1]` without `%d` | fails | passes |
| a slot that covers many numbers (Polish `msgstr[1]`, Arabic `msgstr[4]`) without `%d` | fails | fails |
| `nplurals=3; plural=n;`, a slot without `%d` | fails | fails |
| `ru.po` with Hebrew's formula, or with `Language: he`, a slot without `%d` | fails | fails |

Nothing that passed 0.2.46 fails 0.2.47.

Translate 0.2.47 writes no `.po` that an older check rejects where 0.2.46's file passed: it
writes Arabic and Hebrew entries with a number as 0.2.46 did (see above), so a CI that still
runs `kaeris check` 0.2.46 stays green.

If you pin kaeris in a pre-commit hook, as the recipe on kaeris.dev does (`kaeris==0.2.35`), keep
the pin at the version you translate with, or newer. Check 0.2.35 reads a Japanese, Chinese or
Korean `.po` plural, which has one slot, as a missing key, in files of 0.2.46 and 0.2.47 alike.
It also does not read i18next or nested plural sets, so it misses a Polish set that lacks
`few`/`many`.

`msgfmt -c` is looser: it lets a slot go without the number when the formula picks it for
fewer than five values of n in 0..1000 (Czech and Slovak `few`, Irish `msgstr[2]` and
`msgstr[3]`, Scottish Gaelic `msgstr[1]`), and it does not compare the formula with the
language. KAERIS asks for the number there.

## npm

`npx kaeris check` reads `.po` slots the same way. `npx kaeris translate` asks for the plural
forms too.

## For kaeris-mcp

`kaeris.check.plural_set_faults` reads plural sets the way `kaeris check` does. kaeris-mcp uses
it so that `kaeris_status` does not call a Polish `items_few` an extra key, and
`kaeris_list_missing_keys` lists the forms a file lacks (`plural_faults`). Its next release
requires `kaeris>=0.2.47`.

---

## For the release team (not for publication): what round 6 narrowed

Critic round 5 (`ops-logs/critic-p047-1121/round5/VERDICT.md`) did not accept the round-5
candidate (B8, B9). Round 6 (server 511cb64b, details in `docs/P047-PLURAL-TRANSLATE.md`,
"Round 6") made 0.2.47 narrower. The notes above describe the narrowed package.

Still new in 0.2.47:
- JSON/YAML plural sets (i18next, nested JSON, Rails YAML) get the forms the target language
  needs (gate tag `cldr-forms`: pl ru ar lv he);
- `.po` slot by slot where every possible answer passes check 0.2.46 and 0.2.47 (gate tag
  `po-slots`: pl ru lv, and ja zh ko with a lone `%d`);
- `--only-new` completes such a set once (`onlynew-complete`), `plural_incomplete` in the lock;
- check reads Arabic/Hebrew one-number `.po` slots without the number as passing.

Back to 0.2.46 (same request, same file, nothing printed):
- `.po` entries whose outcome is known from source and language: Arabic/Hebrew with a number
  (B9: check 0.2.46 called their one-number slots a lost placeholder), Russian/Ukrainian
  Django, Latvian singular without the number, ja/zh/ko/vi/th/id/ms Django/brace/two
  conversions (B8: the fold was a request thrown away, and the second request that followed
  left English in the file when the provider failed);
- the second, form-by-form request is gone for every format: a fold rides in the request of
  its own keys, batched as 0.2.46 batches them, and an answer that cannot be laid out falls
  back to those keys' translations (B8). Requests, money and exit code equal 0.2.46's in
  every provider failure the gate makes.

How it was checked, and what the server changed besides:
- the gate now fails requests for real: HTTP 500 modes `fail500once`, `fail500burst:1`,
  `fail500after1` (also with `missfold`) under production's MAX_RETRIES=3 and provider breaker
  threshold 3, and a failure mode in which some server saw no HTTP 500 is red
  (`docs/p047/r6/diff-gate-summary.txt`);
- `DAILY_COUNTERS_FILE` (server env, unset in production = the same file as before) moves the
  keyless daily counter out of the worktree, so test servers do not share one allowance;
- production writes a JSON/YAML file's keys in the order its batches come back when a
  language has more than one batch (`docs/p047/r6/prod-json-order-nondeterministic-batch3.txt`:
  0.2.46 -> 94114a89 twice on the same input, other key order). Not from 0.2.47; the gate
  counts such pairs apart as "order";
- the pre-commit recipe on the site pins check 0.2.35, which already fails on 0.2.46's own
  ja/zh/ko `.po`. Draft of the change (not applied): i18n_tool
  `docs/p047/PRECOMMIT-RECIPE-DRAFT.md`; measurements: i18n_tool
  `docs/p047/r6/check035-046-047-on-fresh-files.txt` (no fresh 0.2.47 file worse than
  0.2.46's for check 0.2.35, 0.2.46 or 0.2.47).

Closed before release: the server's full pytest (i18n_tool
`docs/p047/r6/full-pytest-compare-94114a89-vs-branch.txt`) had one new failure that was not the
environment:
- the quarantine guard `test_every_multi_key_channel_asks_the_helper[translate_file]` read the
  code and wanted `_model_batches` called by name, while round 6 counts the calls through
  `_lang_batches`, which calls it on every path;
- i18n_tool 55cfbfbf: the guard accepts `_lang_batches` as the one named wrapper, only while it
  slices through `_model_batches` itself. A canary where translate_file goes through a plain
  split fails it. The guard is green, and the probe finds 0 calls that mix a quarantined key with
  a clean one.
