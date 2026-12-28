# UX-1611: the opens reader keeps a cut final OPENS block

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1564` | **Found by:** the round 188 breaker on da2526ea2, 2026-12-04 (F3) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_torn_run_still_leaves_its_report.py`

## Motivation

`OpensReader`'s fast path (`tools/bst_native_build_tracer.py:3424-3430` at da2526ea2) splits an OPENS block whose
text lacks its final newline and keeps the partial last path. `unshare -rm sh enospc_opens.sh $W 7300`
(`/mnt/project-files/round-188-breaker/`, 8 KiB tmpfs, short writev): header `unique=9 dropped=0`, reader keeps 7
paths including `/usr/include/errn`; at fill 7400 it keeps the bare `/usr`. The `dropped=0` header still claims the
set is whole. Pre-existing; the same invariant `UX-1564` closed for START and END.

## Decomposition

surfaces: `OpensReader` in `tools/bst_native_build_tracer.py`
guards: a cut final OPENS block is dropped, or read as incomplete, never as a whole set
gap: no test for a short OPENS writev
track: judgement (drop the block, or keep its whole paths and mark the set incomplete)

## Decision

In [`UX-2632`](UX-2632-a-torn-invocation-row-kills-the-whole-report.md): one Decision for round 251.

## Required Fix

A cut final OPENS block never yields a partial path, and never reads as a complete read set.

## Out of Scope

The splice onto a following record (`UX-1610`).

## Acceptance Test

`enospc_opens.sh` at fills 7300 and 7400 yields no partial path and no complete-set claim. Mutation: the newline check
removed (red).

## Outcome (round 251, 2026-12-23) — 🟢 Done

**Premise:** held: `/usr/include/errn` and `/usr` were read as paths, under a header that says `dropped=0`.

### The gap and the close, measured

```text
enospc_opens.sh, fills 7300 and 7400    main  a partial path, no cut    here  no partial path, 1 cut, every element withheld
```

### Mutations verified red and reverted

The newline check, the count against `unique=` and each mark removed redden `test_a_torn_run_still_leaves_its_report.py`. The whole list is in `UX-2632`'s Outcome.

### Deviation from the Required Fix

Wider: a cut withholds the unused-dependency verdict of its element, or of every element when the cut may have hidden another's block.
