# UX-3411: one wrong-typed member of a run context stops every command

**Priority:** Low | **Status:** 🟢 Done | **Found by:** round 284 (`docs/audits/round-284.md`, "left"), re-measured on main 5baf534a9 | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_wrong_typed_run_context_member_is_named.py`

## Motivation

A `run-context.json` that is not an object is an `IngestionError` that names the file (UX-3224). One wrong member is not: with
`tests/fixtures/macro_micro/run` and one member changed, `bga analyze` and `bga compare` both exit 2 with a Python message that
names neither the file nor the member.

| member | value | message |
|---|---|---|
| `host_manifest` | `"x"` | `'str' object has no attribute 'get'` |
| `native_max_jobs` | `"4"`, `[]` | `'>' not supported between instances of 'str' and 'float'` |
| `cpu_budget` | `"8"` | `'>' not supported between instances of 'str' and 'int'` |
| `resource_capacities` | `[]` | `'list' object has no attribute 'get'` |
| `max_jobs`, `host_cpu_count` | `"4"` | a `TypeError` of the same kind |

`host_memory_mb`, `run_identity`, `build_outcome` and `producer` with a wrong type did not stop either command. Only a file edited
by hand or written by another tool has shown this; no capture of bga's did.

## Decomposition

surfaces: the run context's reader in `bga/ingest/loader.py`
inputs: each published member with a wrong type; a member absent; a correct file
journey: R4 reads a run another tool wrote
gap: the error names neither the file nor the member

## Required Fix

A run context whose member has a type its schema does not allow is refused once, where it is read, by a sentence that names the
file and the member. Correct files read as today.

## Decision

`load_run_context` checks each member against the type `RunContext` declares, so a new member is checked without a second list. A
null, and the `{}` that Part 32.1 draws where a value goes, read as absent. `host` is not checked: it is text in every capture and an
object in Part 32.1, and nothing computes with it. A number may be a fraction, as a CPU quota is; `max_jobs` and the resource slots must be
whole, since a replay counts them and `4.0` stopped `analyze` on main.

## Out of Scope

Checking values, such as a negative core count. The other files of a run.

## Acceptance Test

For every typed member, the wrong type makes `analyze` and `compare` exit with a message holding the file's path and the member's
name, and no `object has no attribute` or `not supported between`; dropping the check reddens it.

## Outcome

**The gap and the close** (`macro_micro/run` with `native_max_jobs` set to `"4"`, `bga analyze`, exit 2 both):

```text
main   Error: '>' not supported between instances of 'str' and 'float'
now    Error: Malformed input - Run context file .../run-context.json: native_max_jobs must be a number, not "4"
```

The 35 run contexts at hand load as before.

```text
$ python3 -m pytest -q tests/unit/test_a_wrong_typed_run_context_member_is_named.py
188 passed
```

**Mutations**

| mutation | red |
|---|---|
| the check dropped | 214 failed |
| a `true` taken for a number | 10 failed |
| a null not read as absent | 1 failed |
| Part 32.1's `{}` refused / `host` checked | 1 failed each |
| `max_jobs` allowed a fraction | 0 at first; 1 failed after the `4.0` case was added |

**Verifier: HOLD, answered.** The first version refused Part 32.1's own example, `cpu_budget: 2.5` and `trace_epsilon_us: 50000.0`, which
main reads. `test_an_edge_what_if_splits_removed_from_moved_work.py` had two cells where a core count of `true` or `"8"` left one bound
open; the run is now refused, and the cells say so.

**Residual:** what is inside `host_manifest`, `jobserver` and the other objects is not checked; no published schema types it.
