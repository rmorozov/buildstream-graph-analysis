# UX-1711: a MAKEFLAGS assignment make expands hides a width the wrapper cannot read

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1632` | **Found by:** breaker on round 194 (`UX-1632`), 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1848; the guard is that row's

## Motivation

`UX-1632` reads a command-line MAKEFLAGS assignment as written. make 4.4.1 expands it first, so a width the text
does not spell still reaches make beside the relay's auth, and make resets the jobserver.

```text
breaker, round 194 (/tmp/claude-0/brk194/e2e.py), make 4.4.1, FIFO pool of 4, the test module's _build:
MAKEFLAGS=-j$(N) N=8 / MAKEFLAGS=$(J) J=-j8 / MAKE$(E)FLAGS=-j8 / MAKEFLAGS=-j\8   peak 8, "resetting jobserver mode", 0 relay rows
-j3 MAKEFLAGS=-j$(N) N=8 / -j3 MAKEFLAGS=-j\8                                    peak 8, 2 relay rows (the option relayed)
MAKEFLAGS+=-j8 under an inherited "-- N=8": make reads no -j (peak 1), the wrapper reads 8 and relays it
```

## Decomposition

surfaces: `bga_make_mf` in `tools/jobserver/client/wrappers/_common.sh`; `jobs_word` in
`tools/native_trace/pool_escapes.py`
guards: none yet
gap: no `ASSIGNED` row holds a `$` or a backslash
track: judgement (an assignment holding `$` or `\` is unknown to the wrapper: leave make alone and say it, refuse
the relay, or pin)

## Required Fix

An assignment whose name or value holds `$` or `\` is never passed beside a relayed auth unread: the wrapper says so
and takes a stated, measured choice; `+=` reads on from the inherited MAKEFLAGS as make does.

## Out of Scope

GNUMAKEFLAGS and `!=` (`UX-1710`).

## Acceptance Test

The five spellings above under a FIFO pool of 4 peak at most 4 or are named on stderr, read in
`tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`. Mutation: the `$`/`\` branch dropped (red).

## Note (round 203, 2026-12-06) - reopened

Closed on PR #392 by the wrapper rewrite and reopened with it: the steward's breaker pass 4 on `03327d6b` found two
High regressions in that rewrite (an unread `MAKEFLAGS+=` keeps its literal -j; a dropped literal -j adds make's
first-word `-` before expansion), so `_common.sh` went back to main `b05a49b2` and the rewrite moved to `UX-1851`.
This row's Outcome as measured is in `git show 03327d6b:docs/backlog/scenarios/UX-1711-a-makeflags-assignment-make-expands-hides-a-width-the-wrapper-cannot-read.md`. The classifier half stayed
(`jobs_word`, `tests/unit/test_the_classifier_reads_the_width_make_uses.py`).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1848`](UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): harness flags/h.py, pool of 4, 12 jobs, wrappers on PATH; MAKEFLAGS=-j$(N), =$(J), MAKE$(E)FLAGS, -j\8: 8 without gate, 4 with (4.4.1 and 4.3). Inherited '-- N=8' with +=-j8: wrapper reads 8, make reads none.

```text
1848-N gate=1 peak=4 | gate=0 peak=8
1711-J gate=1 peak=4 | gate=0 peak=8
1711-name, 1711-bs gate=1 peak=4 | gate=0 peak=8
1711 inherited nowrap nopool peak=1; bga_make_scan prints [8]
```
