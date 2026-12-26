# UX-1710: a command-line GNUMAKEFLAGS, or a shell-assigned or conditional MAKEFLAGS, carries a width the wrapper does not read

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1632` | **Found by:** UX-1632's track, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1848; the guard is that row's

## Motivation

`UX-1632` reads a command-line `MAKEFLAGS=`, `+=`, `:=`, `::=` and `:::=`. make 4.4.1 reads two more spellings
`bga_make_scan` and `pool_escapes.jobs_word` pass as plain words: `GNUMAKEFLAGS=-j8`, and `MAKEFLAGS!=echo -j8`,
whose value is a shell command's output, and `MAKEFLAGS?=-j8`, read when nothing is inherited.

```text
probe2.py (UX-1632's scratch), make 4.4.1, 12 sleeping jobs, peak at once:
GNUMAKEFLAGS=-j8 8 (MAKEFLAGS a recipe sees: " -j8 --jobserver-auth=fifo:/tmp/GMfifo1861 -- GNUMAKEFLAGS=-j8")
MAKEFLAGS!=echo -j8 8
MAKEFLAGS?=-j8 8 with no MAKEFLAGS inherited (verifier, round 194); under a FIFO pool make 4.4.1 segfaults (rc -11) on it
```

## Decomposition

surfaces: `bga_make_mf` in `tools/jobserver/client/wrappers/_common.sh`; `jobs_word` in
`tools/native_trace/pool_escapes.py`
guards: none yet
gap: no `ASSIGNED` row in `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` names either spelling
track: judgement (how GNUMAKEFLAGS merges with MAKEFLAGS; whether a `!=` assignment is relayed, refused or said)

## Required Fix

A width make 4.4.1 reads from a command-line `GNUMAKEFLAGS=` is read and relayed as `UX-1632`'s are; a `!=` assignment
is left to make and said on stderr.

## Out of Scope

The five spellings `UX-1632` reads.

## Acceptance Test

`make GNUMAKEFLAGS=-j8 all` under a FIFO pool of 4 peaks at most 4 with every row the relay's, read in
`tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`. Mutation: the GNUMAKEFLAGS branch dropped (red).

## Note (round 203, 2026-12-06) - reopened

Closed on PR #392 by the wrapper rewrite and reopened with it: the steward's breaker pass 4 on `03327d6b` found two
High regressions in that rewrite (an unread `MAKEFLAGS+=` keeps its literal -j; a dropped literal -j adds make's
first-word `-` before expansion), so `_common.sh` went back to main `b05a49b2` and the rewrite moved to `UX-1851`.
This row's Outcome as measured is in `git show 03327d6b:docs/backlog/scenarios/UX-1710-a-command-line-gnumakeflags-or-a-shell-assigned-makeflags-carries-a-width-the-wrapper-does-not-read.md`. The classifier half stayed
(`jobs_word`, `tests/unit/test_the_classifier_reads_the_width_make_uses.py`).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1848`](UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): harness flags/h.py, pool of 4, 12 jobs, wrappers on PATH; GNUMAKEFLAGS=-j8 and MAKEFLAGS!=echo -j8: 8 without gate, 4 with. MAKEFLAGS?=-j8: 4.4.1 segfaults under a FIFO pool, gate or not, wrapper or not.

```text
1710-GNU 4.4.1 gate=1 peak=4 | gate=0 peak=8
1710-GNU 4.3 gate=1 peak=4 | gate=0 peak=8 (4.2.1: 4/4)
1710-bang 4.4.1, 4.3 gate=1 peak=4 | gate=0 peak=8
1710-query 4.4.1 gate=1 rc=-11 ran=0 | gate=0 rc=-11 (nowrap rc=-11; nopool rc=0)
1710-query 4.3 gate=1/0 peak=4
```
