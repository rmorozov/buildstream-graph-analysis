# UX-2186: `bga extract` qualifies a junctioned target from the log's own Pipeline block

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** junction docs audit (2026-12-15), field report | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_bare_log_keeps_its_junctioned_target.py`

## Motivation

UX-1356 qualified the `Targets:` header only from a typed command and left a log without one
header-only. Every documented `extract` path is such a log: a raw `bst build` log, a `bga wrap`
log, and re-extracting a snapshot (`bga extract . @stamp out`). Measured on real bst 2.8.1, a
three-project stand-in with two levels of local junctions:

```text
$ bst build junctions/platform.bst:pkgs/dbus.bst > plain.log; bga extract . plain.log out
Error: graph extraction failed: bst show failed (exit 255) for targets ['pkgs/dbus.bst']
$ bga wrap . w.log -- bst build junctions/platform.bst:pkgs/zlib.bst; bga extract . w.log out
Wrote run directory to out - targets=['pkgs/zlib.bst'], 2 elements, 1 dependencies, 0 spans
```

The second is the top project's own `pkgs/zlib.bst`: a different element, extracted with no
warning, which a CI gate then compares. The log's `Pipeline` block names every element of the
session qualified (`cached <key> junctions/platform.bst:pkgs/zlib.bst`).

## Decomposition

Input classes: a raw log; a `bga wrap` log; a snapshot's own `build.log`; a top-level target; one
junction; nested; two junctions shipping one name; a short name a top-level element also has, in
one build; a log with no Pipeline block; typed targets given. Journey: `bga extract PROJECT LOG RUN`,
the run directory's `bst show`.

## Required Fix

With no typed targets, each header name takes the Pipeline block's names whose part after the
last `:` is that name: as many as the header prints it, in block order. When the block carries
more of them than the header asks for, refuse, naming them, and point at `--target`. A new
repeatable `bga extract --target NAME` hands typed targets in, as `bga snapshot` already does.

## Out of Scope

A log with no Pipeline block (a build that failed while loading): the header stands as printed.

## Acceptance Test

A raw log and a wrapped log of `subproj-junction.bst:libfoo.bst` on `tests/fixtures/bst_show_project`
extract it qualified; a colliding name refuses naming both; `--target` resolves it (container).
