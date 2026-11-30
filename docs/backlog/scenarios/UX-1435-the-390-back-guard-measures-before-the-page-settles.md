# UX-1435: the 390px Back guard reads its place while the page is still laying out

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `make push-check` on `97378d8b` (#355), red in four runs of four (2026-11-29) | **Serves:** R8 | **Topic:** guards | **Area:** bga/viewer | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_narrow_page_keeps_its_place.py::test_back_after_a_rail_link_or_expand_all_lands_where_the_reader_read`

## Motivation

`make push-check` on `97378d8b` failed four times, each on one case of
this guard, a different case each run (`big-chapter-steps` and
`macro_micro-all-steps`, `big-all-jump`, `big-chapter-jump`,
`big-all-steps`): `drift` 2,874 px on `big`, 278 px on `macro_micro`,
against `LINE_PX` 24. `back` read 6,691, the same value as a passing
run's. The diff under test touched only the tracer. The file passes
41/41 alone, under six CPU burners, and beside all 101 browser files at
`-n 4` (1,079 passed). It also passed in a plain full suite (13,147
passed). The drive reads the place from fixed waits (1 s, then 1 s after
`popstate`) while `content-visibility` sections are still settling.

## Required Fix

Read the place, and the landing, once the page's height and `scrollY`
have held for 250 ms, not after a fixed wait.

## Out of Scope

The page's restore itself (`app.js` `popstate`).

## Acceptance Test

The guard still reddens on a restore that skips its line correction, and
`make push-check` passes on the branch that carries it.

## Outcome (round 177, 2026-11-30) — 🟢 Done

**Gap measured.** Four `make push-check` runs on `97378d8b`, one red
each in this guard (above); no reproduction outside the gate.

**Close measured.** A `settle()` in the drive waits until
`scrollHeight` and `scrollY` hold for 250 ms (at most 10 s), after the
first scroll, after the reread, and after `popstate`; `y` is then the
settled `scrollY`. The file reads 41/41 at `-n 4` in 68.8 s.

| mutation | reddened |
|---|---|
| `popstate` skips the line correction (`scrollBy` to `lineTop`) | 18 of 27 cases failed |

**Deviation.** The red was not reproduced outside the gate, so the
close is the gate passing on the branch, not a before/after pair.
