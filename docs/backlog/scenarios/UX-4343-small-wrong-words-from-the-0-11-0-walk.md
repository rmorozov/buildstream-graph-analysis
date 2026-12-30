# UX-4343: messages that say the wrong thing, from the 0.11.0 walk

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 14, findings 2, 4 to 8 and 10 to 12 (2026-12-30) | **Serves:** R4 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message, `capture` · message

**Guard:** none — open, no guard named yet

## Motivation

Each was printed on real builds; none changes a verdict.

1. The comment says of an element slow by the clock "That fails no gate" under a headline REGRESSED, where the total fails for that very element. `pilot.md` says that no review fails for a wait; one that built what the band's builds built does, by the total or the efficiency gate.
2. "the duration verdict is withheld rather than issued" stands under a wall-clock gate that says FAIL.
3. With both gates on, a build that used more CPU exits `5` and stderr names the efficiency gate alone; the element is named only in the comment.
4. `bga-pilot.sh` says "judged against the elements" and writes `elements` of a build that its elements passed and the total failed.
5. "No Plane 2 capture for the candidate run" is said of a run judged by its Plane 2 CPU times. What is missing is `--native-report`.
6. An all-cached build captured with `--trace-spine=on` reads "a capture taken without it" and "predates CPU accounting"; nothing was built.
7. The first kept build of a class gets no comment; `pilot.md` promises NOT JUDGED.
8. The kit's capture log prints a `bga bundle --load` line for a path under `.building-*` that is gone when the step ends.
9. "judged against the none"; "1 task are reported SHORTER"; "0 earlier builds have CPU times" where they were captured with another `--trace-spine`.

## Required Fix

Each says what is so.

## Out of Scope

Which gate is judged first.

## Acceptance Test

A guard for each line, red on today's words.
