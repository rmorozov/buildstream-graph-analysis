# UX-1713: dash reads a response file of tens of thousands of words in quadratic time

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 198's breaker re-run on UX-1630's answer (`lin.py`, scratch) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`bga_rsp` keeps each word as its own variable, `bga_t_N`; dash hashes variables into 39 chains, so creating and
reading the Nth walks N/39 of them. Linear in practice to about 40000 words (5x to 6x CPU per 4x), quadratic past
it, old code and new. A linker @file of 50000 objects is a real size.

```text
dash, LC_ALL=C, CPU s, 20000 -> 80000 words (brk198b-h/lin.py)
a b a line              0.39 -> 7.39   x18.7
"a" b  on one line      0.61 -> 7.48   x12.2
"a" 'b' c\ d e a line   0.70 -> 12.50  x17.9   (pre-round code x19.0)
```

## Decomposition

surfaces: `bga_tokw`, `bga_rsp`'s callers that read `bga_t_N` back, in `tools/jobserver/client/wrappers/_common.sh`
guards: `tests/unit/test_a_wrappers_json_and_response_file_reads_are_linear.py`
gap: the guards stop at 40000 words, where the chain walk is still under 8x per 4x
track: judgement — where the words live instead of one variable each (a buffered string with a separator byte the
words cannot hold, or the positional parameters), and what reads them back

## Required Fix

A response file's words are kept in a store whose cost per word does not grow with the words already kept.

## Out of Scope

bash, whose variable table resizes; `bga_json`.

## Acceptance Test

`a b` a line, 20000 -> 80000 words under dash: under 8x the CPU, best of two. Mutation: the `bga_t_N` store
restored (red).

## Outcome

## Note (round 203, 2026-12-06) - reopened

Closed on PR #392 by the wrapper rewrite and reopened with it: the steward's breaker pass 4 on `03327d6b` found two
High regressions in that rewrite (an unread `MAKEFLAGS+=` keeps its literal -j; a dropped literal -j adds make's
first-word `-` before expansion), so `_common.sh` went back to main `b05a49b2` and the rewrite moved to `UX-1851`.
This row's Outcome as measured is in `git show 03327d6b:docs/backlog/scenarios/UX-1713-dash-reads-a-response-file-of-tens-of-thousands-of-words-in-quadratic-time.md`. The classifier half stayed
(`jobs_word`, `tests/unit/test_the_classifier_reads_the_width_make_uses.py`).

The next round refiles `UX-1712`..`UX-1714` as one mechanical track off `03327d6b` (architecture review, round 203,
`/mnt/project-files/wrappers-architecture/architecture-review.md`), closing its suspect S2: `bga_spec`, `bga_nc7` and
`bga_ws` imported from the environment skip their initialisation, so clear them at source time.
