# UX-3411: one wrong-typed member of a run context stops every command

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** round 284 (`docs/audits/round-284.md`, "left"), re-measured on main 5baf534a9 | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

## Out of Scope

Checking values, such as a negative core count. The other files of a run.

## Acceptance Test

For every typed member, the wrong type makes `analyze` and `compare` exit with a message holding the file's path and the member's
name, and no `object has no attribute` or `not supported between`; dropping the check reddens it.
