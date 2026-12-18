# UX-2192: a capture with no build roots says it credits by short name

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2187 verifier (deviation judgement) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write (`test_a_capture_with_no_build_roots_says_so.py`)

## Motivation

When the pre-build `bst show` gives no build roots (a wrapper-script command, the show failing, or
PyYAML missing so `_show_variables` returns `{}`), UX-2187 leaves every decision row as written,
`qualified: false`, and credits held tokens by the shim's short spelling. That is the pre-fix
behaviour, and nothing says so: `qualify_warnings` prints nothing for it and no reader consumes
`qualified`, so a junctioned build on that path reads `unknown_kind` with no explanation.

## Decomposition

Input classes: no roots with junctioned names in the show; no roots and no junctions (silent);
PyYAML absent. Journey: `bga snapshot --jobserver auto -- ./build.sh`, the capture's stderr and the
Jobserver table.

## Required Fix

One line when rows are `qualified: false` and the show named a junctioned element: the rows and held
tokens are keyed by short name, and why (no roots read).

## Out of Scope

Reading roots from a wrapper script.

## Acceptance Test

A no-roots capture with a junctioned name prints the line; one without junctions prints none
(container).
