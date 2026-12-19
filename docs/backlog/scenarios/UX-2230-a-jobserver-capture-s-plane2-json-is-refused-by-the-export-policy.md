# UX-2230: a jobserver capture's plane2.json is refused by the export policy

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** implementer on UX-2223, breaker attack 2, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`plane2/v3` (which `plane2/v4` reuses) names no `jobserver*` key, so every capture run with a jobserver has a
`plane2.json` that `disclosure.gaps` refuses and `bga bundle` raises on. Measured, `report_block` over a ledger of
one acquire and one release, plus `jobserver_seed_bound`, `project_max_jobs`, `bst_patch`, `bst_patch_version`:
`gaps("plane2.json", "plane2/v3", [report])` returns 20 gaps, one per top-level key: the 16 `report_block` keys
(`jobserver`, `jobserver_seed`, `jobserver_auth`, `jobserver_pool`, `jobserver_admission_pool`, `jobserver_decisions`,
`jobserver_holds`, `jobserver_waits`, `jobserver_shares`, `jobserver_tokens_by_element`, ...) and the four beside them.
Most are nested maps and series, so this is the policy of a whole block, not three scalars.

`bga/disclosure.py` sets `POLICIES["plane2/v4"] = POLICIES["plane2/v3"]`, the same object: a fix to one changes both.

## Decomposition

surfaces: `bga/disclosure.py`'s `plane2/v4` policy
input classes: a jobserver report from `report_block` over a real ledger, with and without `--bst-patch`
journey: `capture` -> `bundle`
guards: `gaps` over that report is `[]`; the bundle of a jobserver capture is written

## Required Fix

`plane2/v4`'s policy names every key `report_block` and the tracer write, each with a class, and the bundle of a
jobserver capture is written, not refused.

## Out of Scope

`run-context/v9`, whose `jobserver.*` and `jobserver.bst_patch*` paths `UX-2223` names.

## Acceptance Test

`gaps("plane2.json", "plane2/v4", [report])` over a real jobserver report is `[]`, and `bga bundle` of a jobserver
capture writes (container).
