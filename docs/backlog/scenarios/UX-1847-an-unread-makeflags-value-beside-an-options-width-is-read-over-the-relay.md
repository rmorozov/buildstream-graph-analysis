# UX-1847: an unread MAKEFLAGS value beside an option's width is read over the relay

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203, the fail-closed answer to the steward's breaker pass 2 on b2c9285d (UX-1711's Outcome) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1848; the guard is that row's

## Motivation

The wrapper fails closed on an assignment it cannot read: it relays at the width it did read, dropping an option's
`-jN`. Where the unread word is a MAKEFLAGS value that expands to a `-j`, make then reads that `-j` over the relay's
auth and resets: `make -j3 'MAKEFLAGS=-j$(N)' N=8` peaks 8 under a pool of 4 (make 4.4.1, 1/1), where the untouched
exec before it ran its own pool of 3 (`-j3 forced in submake`). `MAKEFLAGS=-j$(N) N=8` alone peaks 8 either way.

## Decomposition

surfaces: `bga_run_make`, `bga_make_mf` (`_common.sh`); `jobs_word` (`pool_escapes.py`)
guards: `-jN` beside an unread MAKEFLAGS and GNUMAKEFLAGS value, `$`, `\` and `!=`, on 4.2.1/4.3/4.4.1
gap: an option's -j proves make's width only while it stays in the argv, and there it resets the relay's auth
track: judgement — a width make reads from an unread value is bounded only by make

## Required Fix

An unread (GNU)MAKEFLAGS value beside an option's `-jN` never yields a make wider than `N` or the pool.

## Out of Scope

An unread word that is not a (GNU)MAKEFLAGS value (`A$(B)=1`): it relays inside the pool today. An unread value with
no option's -j: `UX-1848`.

## Acceptance Test

`-j3 MAKEFLAGS=-j$(N) N=8` and its GNUMAKEFLAGS and `!=` spellings under a pool of 4 on each make: peak ≤ 3.
Mutation: the fix undone (red).

## Note (round 203, 2026-12-06) - reopened

Closed on PR #392 by the wrapper rewrite and reopened with it: the steward's breaker pass 4 on `03327d6b` found two
High regressions in that rewrite (an unread `MAKEFLAGS+=` keeps its literal -j; a dropped literal -j adds make's
first-word `-` before expansion), so `_common.sh` went back to main `b05a49b2` and the rewrite moved to `UX-1851`.
This row's Outcome as measured is in `git show 03327d6b:docs/backlog/scenarios/UX-1847-an-unread-makeflags-value-beside-an-options-width-is-read-over-the-relay.md`. The classifier half stayed
(`jobs_word`, `tests/unit/test_the_classifier_reads_the_width_make_uses.py`).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1848`](UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): harness flags/h.py, pool of 4, 12 jobs, wrappers on PATH; -j3 'MAKEFLAGS=-j$(N)' N=8.

```text
1847-j3N 4.4.1 gate=1 peak=4 | gate=0 peak=8 '-j8 forced'
1847-j3N 4.3 gate=1 peak=4 | gate=0 peak=8
1847-j3N 4.2.1 gate=1/0 peak=4
```
