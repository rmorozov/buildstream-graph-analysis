# UX-1976: a foreign row in the recc sidecar loses the whole Plane 2 report

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker's code pass 2 on round 208 (recc lane), 2026-12-06; scratch b2* under the lane session's scratchpad | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_recc_counter_lands_on_its_own_sandbox.py`

**Invariant:** no row of the sidecar or of the sandbox-writable invocation log ends the report.

## Motivation

Beside a live cold capture, one sidecar row `{"nonce":"x-1","hits":"7"}` makes `load_and_summarize` die with `TypeError: unsupported operand type(s) for +: 'int' and 'str'`; `{"nonce":["x"]}` dies unhashable; `hits: 1e400` publishes `inf`. `read_sidecar` says a foreign line is skipped.

## Decision

```text
Route:     A sidecar row is read when `nonce` is a str and the counters are ints of 0 or more, not bools. Any other line is
           one `unparsed_lines` of `recc_metrics_unattributed`, with no counters, a line nested too deep included. The
           invocation log is read through one door, `read_sandbox_rows`: a field of another type than the shim gives it is
           absent for every reader.
Rejected:  A new `unreadable` key: a contract move for a file the host writes itself. Checking types at each reader: the
           correlation and the junction names read the same rows first.
```

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (and its tracer glue). Input classes: the reproduction above; the
UX-1808 fixtures, which must not move.

## Attacks

- High: `started_at` as text, or `commands_digest` as a list, ended the report before the recc half saw the row. Fixed: one door.
- High: a line of 100,000 `[` was a RecursionError there. Fixed: one unreadable row.
- Low: a FIFO or directory at the sidecar's name. Fixed: a regular file or no rows.
- High (code): the live CPU sampler reads the same log by a reader of its own, so a list as `dir_tag` still ended the report, and a
  deep line ended the sampler. Fixed: a name is text, and that line is skipped.

## Required Fix

Validate each sidecar row's types (str nonce, finite non-negative int counters) and skip the rest into an unparsed count.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

The three rows leave the report whole with the foreign rows counted; a mutation skipping the validation reddens it.
