# UX-2653: the wide-pool cells red when the user's pipe pages are spent

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, #452's CI at `2ddf872f4`, test (3.12), 2026-12-22 | **Serves:** a session reading a red pull request | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_pool_wider_than_its_pipe_is_refused_not_hung.py`

## Motivation

Seven cells of the guard red in one run: each opens a pool past 64 KiB, and once the runner's user has spent
`pipe-user-pages-soft` a new pipe is 8192 bytes and will not grow. `UX-2435` fixed the same class in one other file.

## Decomposition

surfaces: `tests/unit/test_a_pool_wider_than_its_pipe_is_refused_not_hung.py`, `tests/jobserver_harness.py`
inputs: the soft limit spent, the soft limit free, a refusal by `open_jobserver` while pipes still grow
gap: the guard could not tell a spent runner from a defect

## Required Fix

A refused width skips with the declared reason only when a plain pipe is refused the same size at that moment. The
cell that forces the refusal reads the message's need, not the 65536 a default pipe prints.

## Out of Scope

Which cells spend the pages.

## Acceptance Test

As uid 65534 with the soft pages spent, no cell fails; a refusal by `open_jobserver` alone still reds.

## Outcome (steward's chain, 2026-12-22)

**Premise:** held.

### Before and after

The file run as uid 65534 beside 193 pipes that spend the 49,152 soft pages (a fresh pipe then reads 8192):

```text
before: 7 failed, 3 passed      after: 6 passed, 6 skipped      limit free: 12 passed
```

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| M1 | `_open` skips on any refusal | `test_only_a_kernel_that_refuses_every_pipe_skips[False]` |
| M2 | `_open` never skips | `test_only_a_kernel_that_refuses_every_pipe_skips[True]` |

### Deviation from the Required Fix

None. The census baseline of 9 is counted (3 + 6), not measured on CI.
