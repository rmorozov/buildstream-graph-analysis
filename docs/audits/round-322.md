# Round 322 - each reader's question in the CLI, with the command that answers it

Run on 2026-12-26 on `claude/project-thread-ant8j6`, base main `415f9cee5`. Ruslan asked whether the terminal serves the roles as the page does, and chose
all six proposals of the audit.

```text
closed        UX-3730 (eight questions first in `bga --help`), UX-3731 (the wait in the queue), UX-3732 (settings in help), UX-3733 (no task numbers in
              print, commands under each Direction), UX-3734 (`--reader`, readers in the short JSON), UX-3735 (core-hours in terminal and page)
filed         UX-3730..UX-3735, all closed here
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was measured

The questions, keys, answers, script and scores are in [`data/round-322-role-questions`](data/round-322-role-questions/README.md).

- **The gap was in finding, not in features.** A small model with the installed `bga` alone, asked in each role's words: R1-R5 29 of 30, R6-R8 6 of 18. What
  serves R6-R8 existed, and no help named it.
- **Titles or questions.** On ten new questions, three times each: no block 19.5 of 30, job titles 29, questions 29.5, with 1007k characters read against
  588k and 586k. Six answers there used a command that the key does not name; without them 26 and 26.5. The two serve an agent equally, and Ruslan chose the
  questions.
- **Prices**: the owner does not want them tied to a currency, so a saving is now core-hours, time x the CPUs a build reserves. Asked again: 18 of 18 on six
  questions about compute. The 9 currency answers below belong to the version before.
- **The built version**, before the prices changed: 96 of 96 over 32 questions, 79.5 by the letter of a key that expected JSON and the page (64 before, 63 by
  the letter); the ten new ones 30 of 30, 24 by the letter, with 488k characters read. A command with a setting is judged as written,
  because the rig refuses to run it.

## Checks

- **Verifier**: held all six rows. The worst was `--reader`, an option the fingerprint did not know, which stopped every published analysis from being reused.
  Seven guards could not fail on the defect they name. On the second pass all six held, with seven Lows, six of them corrected.
- **Full suite**: 28,500 passed and 82 failed on the first version, with `time` and `bwrap` missing on the machine. Every file that failed passes on the last one.
- **Mutations**: 74, each one red, two of them after a test was added.
- **Tracer**: the rule calls for a breaker, since `bst_native_build_tracer.py` and `native_trace/bazel_clients.py` changed. None ran: their syntax trees equal
  those of main with strings blanked.
- **Codex**, on `411c3166fa`: one finding, that the question test had no evidence in the repository. Added.
- **The owner's review**: four findings, each fixed with a test: a builders step had no price in the terminal, a failed build was priced as whole, and an
  oversized queue wait or rate reached a float. Then six on the core-hours: they took a visible CPU for a reserved one, found no CPUs in a capture without
  a host manifest, and took a damaged count; a damaged tail stopped `--list`; the scores did not follow from the key; `AGENTS.md` still said money.
- **Advisor**, asked for by Ruslan: merge, no must-fix. Its wording, older captures and score points were the same as the review's, and are done. Later: the
  CPU a build used (Plane 2) as a second figure.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-3730 to UX-3735 | held all six, right on each; verified on the second pass | 599k | 72 | 50.2 m | $2.70 |
| advisor | fable-5-2 | - | PR 556 | merge, no must-fix; ten optional points, six taken | 97k | 15 | 2.4 m | $1.60 |
| session | opus-5-6 | - | UX-3730 to UX-3735 | audit, wording test, built, corrected, closed | 870k | 165 | 97.1 m | $13.64 |
