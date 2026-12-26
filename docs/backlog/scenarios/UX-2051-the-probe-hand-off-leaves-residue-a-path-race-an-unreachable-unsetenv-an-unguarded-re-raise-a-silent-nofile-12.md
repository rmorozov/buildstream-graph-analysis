# UX-2051: the probe hand-off leaves residue: a path race, an unreachable unsetenv, an unguarded re-raise, a silent nofile-12 loss

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-1859 | **Found by:** round 213, lane B close brief | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_minted_pools_books_hold_under_every_fault.py

## Motivation

Residue of UX-1859's probe hand-off, each item a finding of the review: (1) path TOCTOU between probe and exec;
(2) the `as` unsetenv of `BGA_JSGATE_PROBE` is unreachable and unguarded; (3) the gate verb's signal re-raise has no
cell; (4) RLIMIT_NOFILE 12 is a silent throughput loss (peak 1, no line); (5) a probe killed at its deadline leaves
descendants, since PDEATHSIG covers the direct child only; (6) after fail-closed, make advertises its auth over an
empty pool, so a raw `read` client hangs; (7) a relay slower than 1 s to answer `r` costs throughput.

## Decomposition

surfaces: the probe and the `as` mode (tools/jobserver/client, tools/native_trace/bwrap_shim.py)
guards: the probe cells of the minted-pool walk
gap: items 1-7 have no cell or no line
track: judgement - one row, seven items; each item is its own cell when taken

## Required Fix

Take the seven items in order. Item 7 first counts the "cannot start" lines in UX-1858's census before ANSWER_MS is
raised.

## Out of Scope

Out of scope: UX-1859's hand-off, which is closed.

## Acceptance Test

`python3 -m pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -k probe -q` passes with a cell per
item. Mutation: the `as` unsetenv removed (red on its cell).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3766`](UX-3766-a-make-that-passes-alone-fails-or-keeps-our-descriptor-at-the-edges-of-the-gate.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands-read): items 1 (probe then exec by path, token.c probe_says/as_main), 5 (only the direct child is killed), 7 (ANSWER_MS 1000) still in code; 3: no gate-verb signal cell found by name; 4: a "cannot start" line is now printed for a direct make at nofile 12 (also by the a88488bf3 gate), wrapped path not run; 2: a "stray BGA_JSGATE_PROBE" cell exists (not mutated); 6 not run.

```text
token.c:1606 unsetenv("BGA_JSGATE_PROBE"); jsgate.c:71 #define ANSWER_MS 1000
```
