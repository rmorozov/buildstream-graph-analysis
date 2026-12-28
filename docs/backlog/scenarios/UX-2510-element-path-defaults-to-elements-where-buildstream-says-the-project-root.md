# UX-2510: a project that declares no `element-path` is read as `elements/`, where BuildStream reads the project root

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** UX-1800's verifier, 2026-12-22, against BuildStream 2.8.2 | **Serves:** R1, R3 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_undeclared_element_path_is_the_project_root.py`

## Motivation

`element_path` (`tools/bst_native_build_tracer.py`) returns `elements` when `project.conf` has no `element-path`.
BuildStream's default is `.`: such a project's `elements/x.bst` is the element `elements/x.bst`. `bga churn`
printed `x.bst`, a name bst does not know, until `UX-1800` gave it its own reading. `bga blast`, the doctor's
census and the capture's element discovery still use the shared one.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (`element_path`), its callers in `bga/blast.py` and `tools/bga_doctor.py`
inputs: no `element-path` with elements at the root, with elements under `elements/`; `element-path: .`; declared
journey: the capture journey's census; extends `UX-142`
gap: the default was assumed, never read from BuildStream

## Decision

In [`UX-2632`](UX-2632-a-torn-invocation-row-kills-the-whole-report.md): one Decision for round 251.

## Required Fix

`element_path` in `tools/bst_native_build_tracer.py` returns `.` when the key is absent, and every caller names
elements relative to it, reading the project's own directory without descending into `.bst` state or `.git`.

## Out of Scope

`bga churn`, which reads the default already.

## Acceptance Test

`tests/unit/test_an_undeclared_element_path_is_the_project_root.py`: a project with no `element-path` and
`elements/x.bst` lists `elements/x.bst` in `discover_element_names` and in `bga blast`; a mutation restoring the
`elements` default reddens it.

## Outcome (round 251, 2026-12-23) — 🟢 Done

**Premise:** held: BuildStream 2.5.0's own `projectconfig.yaml` says `element-path: .`.

### The gap and the close, measured

```text
no element-path, elements/x.bst    main  x.bst    here  elements/x.bst, in the capture, the census and bga blast
```

### Mutations verified red and reverted

The `elements` default restored, and the walk into a nested project or a dot directory: each reddens `test_an_undeclared_element_path_is_the_project_root.py`. The whole list is in `UX-2632`'s Outcome.

### Deviation from the Required Fix

A directory with no `project.conf` lists no elements, and `census` refuses it; `public_names` reads a root path too.
