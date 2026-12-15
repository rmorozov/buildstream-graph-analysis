# UX-2212: a bga switch runs bst through a runtime patch that refuses any BuildStream but the pinned one

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2210 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The experiment must not edit the installed wheel or the project: bga starts `bst` in its own interpreter, imports
the patch, then calls `buildstream._frontend:cli`. Patching private code is safe only against the exact version
it was read from, and a silent no-op on another version would read as "the patch did nothing".

## Decomposition

surfaces: a new launcher module under `tools/` (entry, version check), `bga/cli.py` (`capture run`'s switch),
`docs/guides/jobserver.md`, `docs/guides/cli.md`
guards: launcher cases: pinned version, another version, bst not a Python entry point, switch absent
gap: no way to run bst with our patch
track: from UX-2210's Decision

## Required Fix

`bga capture run --bst-patch jobserver ... -- bst ...` resolves `bst` to its console script, reads its interpreter,
and runs that interpreter on the launcher with bst's argv. The launcher compares `buildstream.__version__` with
the pin in `ci.yml`'s env (2.8.2) and exits 2 naming both on a mismatch; with the switch absent bst runs stock.
One stderr line says the patch is live and which hooks it installed.

## Out of Scope

The hooks themselves (`UX-2213`, `UX-2214`).

## Acceptance Test

`tests/unit/test_the_bst_patch_refuses_another_version.py`: a stub `buildstream` at another version exits 2 naming
both; at the pin the line names the hooks; mutation: drop the version comparison and the stub case reds (container).
