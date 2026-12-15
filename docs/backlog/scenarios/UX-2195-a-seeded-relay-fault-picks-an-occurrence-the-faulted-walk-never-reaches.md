# UX-2195: a seeded relay fault picks an occurrence the faulted walk never reaches

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** PR #422's `test (3.12)` re-run, job 152732981114 (2026-12-15) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to change (`test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`)

## Motivation

`token_fault.relay_walk` draws `nth` from `sites.count(label)` of one clean module-scoped walk, then asserts the
faulted walk reached that occurrence (`run.applied`). The number of vault reads is not fixed between runs, so a seed
can name an occurrence the faulted walk never takes. On PR #422 (docs and version only), job 152732981114:

```text
FAILED test_a_seeded_fault_at_a_relay_step_keeps_the_books[10-999999-pipe] - the step never came:
pipe width 999999, fault (('read vault', 6), 'SIGRTMIN+14', 'self'): vault b'cba', ...
1 failed, 19721 passed
```

The same parameter passed 15 of 15 in the container, and the whole file 36 of 36.

## Decomposition

Input classes: a step whose count is fixed per walk (dup, exec); a step whose count varies (`read vault`); the
CAP_MAX width. Journey: the tier the file runs in, under xdist load.

## Required Fix

Draw the occurrence only among steps whose count is stable across clean walks, or bound `nth` by the minimum count
over a few clean walks; say which in the file.

## Out of Scope

The relay's books themselves; every run that applied the fault kept them.

## Acceptance Test

`seed 10, width 999999, pipe` applies its fault on every run under 6 CPU burners, and the guard still reddens when
the relay's refund is removed (container).
