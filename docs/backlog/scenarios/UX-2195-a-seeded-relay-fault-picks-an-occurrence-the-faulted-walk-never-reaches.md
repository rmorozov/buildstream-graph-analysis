# UX-2195: a seeded relay fault picks an occurrence the faulted walk never reaches

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** PR #422's `test (3.12)` re-run, job 152732981114 (2026-12-15) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`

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

On main's f49a4c261 (2026-12-23) 8 `pipe` cells redded at once, each at a fourth occurrence, each with 3 acquires, 3
releases, a full vault and exit 0. The next commit passed.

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

## Outcome

No step is lost. Where jobs end some 50 ms apart, the relay offers a returned token mid-build (UX-2672) and takes it
back: a fourth acquire and a fourth release. The clean walk's count had it, the faulted walks' did not. At CAP_MAX the
reads of an empty vault vary too (9 to 13). `relay_walk` now draws only among the first `len(SEED)` occurrences: each
walk takes each token of the pool once.

```text
clean walks, width 4, by `read vault` count
jobs end together                  3: 40 of 40 idle, 60 of 60 beside 12 busy processes on 4 cores
jobs end 50 ms apart               4: 12 of 12 idle, 20 of 20 beside them; books whole in each
$ python3 -m pytest -q -k seeded $F       the clean walks' jobs ending 50 ms apart, the faulted walks' together
before   12 failed, 24 passed
after    36 passed
```

Under 6 busy processes all 37 cells pass, 4 runs as shipped and 3 with the staggered clean walks.

| mutation | reddened |
|---|---|
| the draw over the clean walk's whole count | the new cell, and with staggered clean walks 12 seeded ones |
| `relay_give` closes its row and writes no token home | all 36, at the clean walk: `(0, b"c")`, two tokens short |

```text
$ sed -i 's/min(sites.count(label), tokens)/sites.count(label)/' tests/token_fault.py
FAILED ...::test_a_seed_never_draws_an_occurrence_only_an_offer_adds
```

**Deviation:** a fault at an occurrence past the third is no longer drawn; it was only when the clean walk happened to
have one.
