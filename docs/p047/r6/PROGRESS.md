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
