# UX-1978: a teardown error that is not an OSError ends a good build in an unnamed traceback

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1977` | **Found by:** brk400 on #400's caught-up head 8766f8d6, 2026-12-07 (finding 1; /mnt/project-files/steward-breaker-2026-12-04/brk400/REPORT.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_recc_hits_and_misses_are_read_per_element.py::test_a_sidecar_error_of_any_parse_kind_costs_the_metrics_half_not_the_copy_out`, `::test_a_teardown_error_that_is_not_an_oserror_names_its_file`

## Motivation

brk400 ran the real `run_traced_build`, with a build that exited 0 and a 400-digit statsd line in the bind (p4.py, 2 of 2, both `--recc-metrics off` and `redirect`). Result: `OverflowError` raised, `filename` None, no decisions file and no sidecar. `_copy_invocation_log` suppresses only `OSError` around `write_sidecar`, and `_naming` names only an `OSError`. UX-1977 bounds the parse, but any other parse error would still end a good build.

## Decomposition

Surfaces: `tools/bst_native_build_tracer.py` (`_naming`, `_copy_invocation_log`). Input classes: `OverflowError`, `ValueError` and `ArithmeticError` from `write_sidecar`; a non-`OSError` inside `_naming`.

## Required Fix

A `ValueError` or `ArithmeticError` from `write_sidecar` costs the metrics half, as an `OSError` already does. `_naming` attaches `while writing <target>` as a note to any other exception.

## Out of Scope

The parse bound itself (UX-1977).

## Acceptance Test

With `write_sidecar` raising each of the three, `_copy_invocation_log` still copies the invocation log. A `RuntimeError` inside `_naming` carries the note. Each half's mutation reddens its guard.

## Outcome

Restores: nothing the capture does fails a build bst would complete, and teardown names the file it was writing.

| Mutation | Guard |
|---|---|
| `suppress(OSError, ValueError, ArithmeticError)` → `suppress(OSError)` | 3 of 3 `any_parse_kind` cases red |
| `error.add_note(...)` → `pass` | `not_an_oserror_names_its_file` red |

The end-to-end reading (brk400's p4.py through `run_traced_build`) is the breaker's re-run on this head.
