# UX-1376: `correlate` on a run with no Plane 2 answers in the format it was asked for

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 6 (2026-11-03) | **Serves:** R3 | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** test_correlate.py

## Motivation

[`walk-seed-6.md`](../../audits/walk-seed-6.md) finding 3: `bga correlate
inc --format json` on a Plane 1-only run exits 2 with 0 bytes on stdout and
a text error that says to pass a Plane 2 report or use `@last`. A run
captured without Plane 2 has neither, and a script asking for JSON gets no
JSON to read.

## Decomposition

Input classes: Plane 2 absent, beside and passed; `--format` json and text.
Journey: extends the walk's seed 6 class (Plane 2 absent).

## Required Fix

Under `--format json`, the refusal is a JSON object naming the reason; the
text names what the run lacks (it was captured without Plane 2) before what
to pass.

## Out of Scope

Inferring Plane 2 facts from Plane 1.

## Acceptance Test

`bga correlate <plane1-only run> --format json` prints one JSON object with
the reason on stdout and exits non-zero; the mutation that prints the text
error instead reddens the guard.

## Outcome

### The gap, measured

```text
$ bga correlate <snapshot>/run --format json          (no plane2.json beside it; walk seed 6 finding 3)
rc 2, 0 bytes on stdout, stderr "Error: no Plane 2 report given, and none beside ... Pass one, or point this at a snapshot"
```

### The close, measured

`_refuse_without_plane2`: under `--format json` stdout carries
`{"refused": "no_plane2_report", "reason": "..."}`; stderr in both formats leads with what the run lacks
("has no Plane 2 report: the run was captured without Plane 2") before "Pass a Plane 2 report".

```text
$ python3 -m pytest -q tests/unit/test_correlate.py
32 passed in 1.84s
```

| mutation | result |
|---|---|
| print the text error instead of the JSON object | `test_omitting_it_under_format_json_refuses_in_json` red |

### Deviation

The exit stays 2. The refusal object is not schema-stamped: it is not a correlation document.
