# UX-3360: a shared `build-root` shares one make version between every element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3064`'s design, round 295, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The shim keeps `make --version` per element in `make_probe-<element>.json`. Under a project-wide `build-root`, as freedesktop-sdk's
`/buildstream-build`, `extract_element_name` answers `buildstream-build` for all of them, so the first sandbox's make answers for the
rest of the capture: a bootstrap stage's 4.3 gives a 4.4.1 element the fd pair, and a 4.4.1 gives a 4.3 the path.
`UX-3064` keeps no answer there for ninja and for a wheel. make's file stayed, because the tracer reads it back for each row's
`sandbox_make` and `auth_style`; a wheel after a 4.3 there is reported "scrubbed to recipe -jN" while it holds the path.

## Decomposition

surfaces: `_probe_cache` in `tools/native_trace/bwrap_shim.py`; `write_decisions_with_sandbox_make` and `lto_preflight_warnings` in `tools/bst_native_build_tracer.py`
inputs: a shared root with two makes; the default layout; `x/y.bst` beside `x_y.bst`; one name in two projects
journey: turn the jobserver on for a project with its own `build-root`
gap: one file name stands for every sandbox
track: judgement

## Required Fix

The shim writes the version it read on its own decision row, the tracer reads it there, and no answer is kept where no element is named.

## Out of Scope

Naming the element under a shared root.

## Acceptance Test

Two sandboxes at `/buildstream-build`, make 4.3 then 4.4.1, each get their own style and each row its own `sandbox_make`; the reverse
order too. Sharing the file reddens it.
