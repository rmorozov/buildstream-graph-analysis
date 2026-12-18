# UX-1919: a reference can expand into an option that overrides a literal width

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Codex r4817053729 on #392 (c4005670) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Owner, 2026-12-11 (decision D7): left to `UX-1859`. If the value reading is deleted, this case no longer exists and the row closes with it.

`GNUMAKEFLAGS=-j8 $(X) X=-j1`: make 4.3 runs at -j1, the classifier reads 8 because substituting a digit for `$(X)`
leaves -j8 standing. It trades against brk392g A1 (`MAKEFLAGS+=-j8 $(E)` must name 8): an expansion the argv defines
can be read (`UX-1917`), one it does not cannot be told from an empty one.

## Decomposition

surfaces: `_folds_width` (`pool_escapes.py`)
guards: a reference after a literal -j, its value in the argv or not, on 4.4.1 and 4.3
gap: a reference is assumed never to expand into an option
track: judgement — the trade against A1

## Required Fix

A reference after a literal width is read expanded where the argv defines it; the owner decides the undefined case.

## Out of Scope

A width that needs make's version (`UX-1913`, `UX-1915`).

## Acceptance Test

Codex's argv reads 1 (or unknown); `+=-j8 $(E)` still reads 8. Mutation: the reference read as a word (red).

## Outcome (round 213, 2026-12-12) — 🟢 Done

**Premise:** held. A reference can expand into an option that overrides a literal width: `+=-j8 $(E)` still reads 8,
and a Codex argv reads 1 (or unknown). The fold read such words as rows; `UX-1859`'s track B removed the fold.

### Retirement, by Ruslan's decision D7 (2026-12-11, recorded in UX-1859's Decision)

- (a) no row: the fold is no longer a row source, so the MAKEFLAGS assignment text names nothing. Measured in UX-1859's
  mutation table: "fold restored as a row source" reddens 5 cells, `1919 (a) named at 8`.
- (b) attach width 8: the attach relay's width is the make's own, not a pool's. Measured in UX-1859's walk: the
  `_common.sh` `-j` words dropped at the `as` exec read `1919 (b) [4]` (9 of 38 cells red on that mutation).

### After

```text
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py
67 passed in 3.29s
```

The 321 cells across this file and `test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` (`389.17s`) are recorded in
UX-1859's Outcome, measured on b1ba8fcdb.

### Mutations (recorded by UX-1859's lane, not re-run by the closer)

| Mutation | Reddened |
|---|---|
| the reference read as a word (the fold restored) | 5 red, `1919 (a) named at 8` |
| `-j` words dropped at the `as` exec | `1919 (b) [4]` among 9 red |

### Deviation from the Required Fix

None against the retirement. The row's Guard was never written ("none - not started"); its Acceptance Test's mutation is
the one UX-1859's track B recorded. No new guard is claimed here.
