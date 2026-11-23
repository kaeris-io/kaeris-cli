# Round 6 progress (executor, 21.11)

Heads at start: cli 01d0b71, server 3facd368 (code 341cab93), mcp e3730da.
Reference worktrees (scratchpad): srvprod = i18n_tool 94114a89, cli046 = kaeris-cli d5535f0.

## Design (decided before code)

1. `.po` entry folded for a language only when every slot's plausible answers pass check 0.2.46
   (strict: only msgstr[0] softened) and 0.2.47 (`_po_fold_for`). Else the language's main pass
   has the entry's keys, as 0.2.46 (ja/zh/ko Django/brace/two-conversion, lv singular without the
   number, ru/uk Django, ar/he with a count) - no fold, no second request, no message.
2. Every fold that is kept travels WITH its member keys in the main pass, in the batch of its first
   member (riders: the source keys are batched exactly as 0.2.46 batches them). An answer that
   cannot be laid out -> the members' main-pass translations (= 0.2.46). No second request
   (`_forms_one_by_one` gone), folds never reach a repair, a batch of folds only never fails the
   language.
3. `_po_slot_check_fault` reads slots past msgstr[0] as check 0.2.46 does (B9).
4. Gate: real 500 modes (fail500once, fail500burst:1, fail500after1) with prod MAX_RETRIES=3 and
   breaker threshold 3 (cooldown shortened, waited out), single-language runs in those modes,
   small BATCH_SIZE so a language has several requests; stub logs every 500, gate red when a
   failure mode saw none; content guards on intended differences.

## Log
- server tests `test_plurals_critic_round6.py`: red on 3facd368 48 failed / 89 passed
  (i18n_tool docs/p047/r6/server-r6-test-red-3facd368.txt), committed 8865623d; fix 511cb64b:
  137 passed; earlier-round plural tests 266 passed / 3 xfailed (11 tests updated, each with why).
  Test fix after first green attempt: dropmany in lv/ja (no `many` there) is a faithful answer.
- gate harness: stub logs every 500 (fail500once, fail500burst:k, fail500after1; fail500repeat gone),
  gate: prod retries/breaker threshold, --batch-size, one language per run where order matters,
  500 proof row, content guards, po-single-slot-046 gone, --port-base (19480+).
- RED gate on 3facd368 (raw in r6/): b3 normal po -> ar check046 red (B9);
  b40 fail500after1 po-python -> ar/lv/ja/zh/ko English (content) + nn 15 / op 0 HTTP 500 (B8);
  b40 missfold+fail500after1 po-printf -> every language not delivered, exit 3 vs 0 (s20-C).
- GREEN gate chunks (r6/gate/): b40-normal 0 unintended.
- 22.11: gate chunks green (r6/gate/*.txt, see TOTAL lines): model modes at batch 40 all 0 unintended;
  b3 normal / fail500once / fail500burst:1 (full + only-new) / fail500after1 (full + only-new) 0 unintended,
  500s proven per chunk. Production key order is nondeterministic with several batches
  (r6/prod-json-order-nondeterministic-batch3.txt) -> order-only pairs counted apart.
  echo:file+fail500after1 dropped (0 HTTP 500 anywhere: 0.2.46 makes no 2nd request; r6/gate-dropped-modes/).
  critic s12/s20 before (3facd368) / after: r6/critic5/ - after: s12 all check046=0, no noise;
  s20 A-E exit/money/delivery = 0.2.46, next job after A exit 0 (no 503).
  check 0.2.35/0.2.46/0.2.47 on fresh files: i18n_tool docs/p047/r6/check035-046-047-on-fresh-files.txt (0 worse).
- 22.11 ~00:47 PC restart. 23.11: committed (cli acb042b, i18n_tool 301ebaf6); missfold+after1 nested
  rerun (the red was a check crash at the restart: rerun 18 cells same).
- TODO: missfold+after1 full2 + only-new, aggregate summary, docs/notes/precommit draft, CLI py/npm/parity,
  server plural + MCP + full pytest 4 groups vs 94114a89, push, CI, cleanup worktrees.
- 23.11 STOP (app closing): done = server fix 511cb64b + tests, gate chunks green except missfold+after1 full2 (android,fluent,icu-json: incomplete, rerun) and its only-new; CLI py 928/39s, npm 356/356, parity 99/0 (cli worktree at i18n_tool/cli - remove at end), plural 267, MCP 98+44 done. NEXT: rerun missfold+after1 full2 + only-new, gate_sum.py -> r6/diff-gate-summary.txt, full pytest 4 groups base 94114a89 vs branch, docs Round 6 + release notes, push, CI, remove worktrees (scratchpad cli035/cli046/srvprod/srvr5, i18n_tool/cli).
- 23.11 10:3x: missfold+after1 rerun: full2 (android,fluent,icu-json) 0 unintended, HTTP 500 81/81/81; only-new i18next,nested 2 intended (onlynew-complete) + chunk proof row; only-new icu-json 0 unintended, 500 108/54/54. gate_sum -> r6/diff-gate-summary.txt: TOTAL 3906 cells + 672 runs, 543 intended, 0 unintended; all 4 fail500 modes proven; old client 1943 comparisons, 0 differences. NEXT: full pytest, docs, cleanup.
- 23.11 full pytest 4 groups base 94114a89 vs branch (i18n_tool 77ecaa92, docs/p047/r6/full-pytest-*.txt): 105 vs 106, NEW 2, GONE 1 (no cli/ at base). NEW: CRLF test = working copy only (blobs LF), normalized -> passes; quarantine AST guard test_every_multi_key_channel_asks_the_helper[translate_file] fails since 511cb64b (_lang_batches instead of _model_batches by name) - OPEN, behaviour probe 0 mixed calls. Docs: Round 6 section in P047-PLURAL-TRANSLATE.md, release notes narrowed. NEXT: cleanup worktrees.
- 23.11 cleanup: removed worktrees scratchpad srvprod, srvr5 (i18n_tool), cli035, cli046, i18n_tool/.claude/worktrees/plural-translate-1121/cli (kaeris-cli); no servers on 19400-19599. Not pushed (push/CI on the word of Vyacheslav). Open: quarantine guard test vs _lang_batches (see full-pytest-compare).
