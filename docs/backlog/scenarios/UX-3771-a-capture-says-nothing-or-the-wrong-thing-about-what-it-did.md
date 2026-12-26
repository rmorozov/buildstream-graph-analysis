# UX-3771: a capture says nothing, or the wrong thing, about what it did

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · message, `capture` · message

**Guard:** `tests/unit/test_a_capture_says_why_it_has_no_build.py`

## Motivation

A finished build is told as unfinished, a shim killed before its mark as no build, a refused samples file goes unsaid, and element names fall back to the short form without a word. A reader then doubts a good capture or trusts a poor one.

The lines that wait with it: `dev_lows.py --group tracer message`, `dev_lows.py --group capture message`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-2192`](UX-2192-a-capture-with-no-build-roots-says-it-credits-by-short-name.md) a capture with no build roots says it credits by short name. *Filed after 2026-12-13, not run again.*
- [`UX-3723`](UX-3723-extract-blames-the-log-of-a-build-that-bst-refused.md) `bga extract` blames the log of a build that `bst` refused to start. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `tools/bst_native_build_tracer.py`, `tools/bst_run_wrapped.py`, `tools/bst_log_to_chrome_trace.py`, `tools/bst_extract_run.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

Each capture's last lines say whether a build ran and ended, and name each file or fact that it could not get.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case of the group prints its own sentence. Mutation: one sentence left out.

## Outcome (round 333, 2026-12-26) — 🟢 Done

**Premise:** held, with BuildStream 2.8.1 on a toy project whose element has an unknown kind.

```text
before   Could not find a 'Targets:' line in 'm.bst.log' - this log doesn't look like it came from a real `bst build`/`bst show` invocation ...
after    bst ended before it built anything, so 'm.bst.log' holds no build. It said: m.bst [line 1 column 0]: No element plugin registered for kind 'nosuchplugin'
```

- **`UX-3723`**: `bga extract` quotes the plain lines that end the log of a `bst` that failed, three at most, or the last one of a traceback. A log that lost its
  start or its end, one with an element's own line, a script's log and a file that is no log keep the old sentence.
- **`UX-2192`**: where the show named elements behind a junction and gave no build root, a warning says that the jobserver's rows go by the short name.
- **`ac23ffb`**: `bst artifact checkout --directory build` after a finished build is no unfinished build. A subcommand that is not known, with the word `build`, still is one.
- **`5f9b2d8`**: a decision row of a wheel that a make under 4.4 builds carries `wheel_scrubbed`, and the preflight says that it runs outside the pool, where it said that the auth was kept.

### Mutations verified red and reverted (16)

| mutation | failed |
|---|---|
| no quote; any failed command quoted; the first command's error quoted | 1; 1; 1 |
| a log that lost its head quoted; one with an element's line quoted; the first lines of a traceback | 1; 1; 1 |
| any word `build` is a build; the first `bst` of a command alone read | 1; 1 |
| no short-name warning; the warning on every capture | 1; 1 |
| the wheel not marked; the wheel marked under any make; its field not in the export's policy | 1; 1; 1 |
| a `bst` beside a shell's mark unread; a pipe opened again; a wheel that kept its auth marked | 3; 1; 1 |

The breaker found that a log with its head cut off was quoted as a build that never began, that a killed build after another `bst` in one command read as finished, and that
a capture with a wheel's row could not be exported anonymized. A second pass, on the finished code, found the three of the last row above. All six are fixed.

Two of the first thirteen were green at first: no log had a good command after a failed one, and the wheel's mark was read through a line that asks for the version again. Both have a clause now.

### Deviation from the Required Fix

None.
