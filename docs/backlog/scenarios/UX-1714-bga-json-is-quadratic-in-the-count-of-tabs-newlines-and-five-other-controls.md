# UX-1714: bga_json is quadratic in the count of tabs, newlines and five other controls

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 198's breaker and blind verifier on UX-1630 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3765; the guard is that row's

## Motivation

UX-1630 made `bga_json` one IFS split per special, except for \t \n \v \f \r \001 \177, which an IFS split cannot
read exactly in bash (white space collapses; \001 and \177 are its quoting bytes). Those go one at a time, each a
copy of the rest - the deviation Ruslan's call named. A value dense in them is quadratic in their count.

```text
bga_json "abcdefghi\t" x N, CPU s (round 198 blind verifier, LC_ALL=C)
dash  40k 0.246   160k 3.342 (x13.6)   640k 53.2
bash  40k 0.512   160k 8.444 (x16.5)   640k over 100
```

## Decomposition

surfaces: `bga_json` in `tools/jobserver/client/wrappers/_common.sh`
guards: `tests/unit/test_a_wrappers_json_and_response_file_reads_are_linear.py`
gap: `JSON_INPUTS` holds no tab
track: judgement — map the seven to a byte an IFS split reads exactly, in bounded pieces, or cap the value

## Required Fix

`bga_json` on a value dense in any of the seven is linear in its length.

## Out of Scope

`bga_rsp`, whose blanks already split by IFS.

## Acceptance Test

`"abcdefghi\t"` and `"abcdefghi\001"` repeated to 10000 and 40000 characters, dash and bash: under 8x the CPU.
Mutation: the one-at-a-time loop restored (red).

## Note (round 203, 2026-12-06) - reopened

Closed on PR #392 by the wrapper rewrite and reopened with it: the steward's breaker pass 4 on `03327d6b` found two
High regressions in that rewrite (an unread `MAKEFLAGS+=` keeps its literal -j; a dropped literal -j adds make's
first-word `-` before expansion), so `_common.sh` went back to main `b05a49b2` and the rewrite moved to `UX-1851`.
This row's Outcome as measured is in `git show 03327d6b:docs/backlog/scenarios/UX-1714-bga-json-is-quadratic-in-the-count-of-tabs-newlines-and-five-other-controls.md`. The classifier half stayed
(`jobs_word`, `tests/unit/test_the_classifier_reads_the_width_make_uses.py`).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3765`](UX-3765-the-wrappers-read-text-in-shell-where-bytes-are-lost-and-time-grows-with-the-square.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): bga_json on "abcdefghi<TAB>" repeated, child CPU s; 4x length costs over 8x.

```text
dash tab 10k/40k [0.024, 0.259] x10.7 ; 40k/160k [0.265, 3.987] x15
bash tab 10k/40k [0.058, 0.618] x10.6
```
