# UX-1827: a failed small copy in the capture's copy-out skips every copy after it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1590` | **Found by:** round 202's UX-1590 verifiers (ENOSPC on the ledger and argv copies) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_failed_copy_ends_no_other_copy.py`

## Motivation

`copy_out` runs the small copies in sequence: an ENOSPC on the ledger copy skips the decisions copy, and one on
the argv copy leaves the ledger copy unlanded. The status files still land. Same order on 973fd4d6.

## Decomposition

surfaces: `copy_out` in `tools/bst_native_build_tracer.py`
guards: ENOSPC injected at each small copy
gap: one OSError ends the sequence
track: bounded

## Decision

In [`UX-2632`](UX-2632-a-torn-invocation-row-kills-the-whole-report.md): one Decision for round 251.

## Required Fix

Each small copy runs whatever an earlier one raised; the first error is reported after all ran.

## Out of Scope

The raw log's copy (`UX-157`).

## Acceptance Test

ENOSPC at each small copy in turn: every other copy lands. Mutation: stop at the first error (red).

## Outcome (round 251, 2026-12-23) — 🟢 Done

**Premise:** held: `test_every_other_book_lands_when_one_is_refused` and its two neighbours refuse each of the ten teardown writes in turn; on main each write after the refused one was lost.

### The gap and the close, measured

```text
ENOSPC at each write in turn      main  the later ones missing, no report    here  every other present, the report written
bga snapshot, 8 MiB tmpfs, 90 KB  main  a traceback                          here  the report whole, exit 1
```

### Mutations verified red and reverted

First error raised, `OSError` only, the failure unsaid, the half file kept: each reddens `test_a_failed_copy_ends_no_other_copy.py`. The whole list is in `UX-2632`'s Outcome.

### Deviation from the Required Fix

Wider: the pool's three status files and the report itself are guarded too, a refused one leaves no file, `lost_records` names it, and `bga analyze` reads no figure from it.
Codex on PR 462: the report's second write, with the resolved widths, was refused with exit 0. It exits 1 now, and so does a
run directory refused for space; three mutations, each red.
