# UX-2186: `bga extract` qualifies a junctioned target from the log's own Pipeline block

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** junction docs audit (2026-12-15), field report | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome (round 221, 2026-12-15)

**Gap measured.** The Motivation's two commands, bst 2.8.1, `main` at `336d4d30d`: the raw log failed at
`bst show` (exit 255), the wrapped one extracted the top project's `pkgs/zlib.bst`.

**Close measured.** Same stand-in (`make-acme.sh`), bst 2.8.2, this branch:

```text
$ bst build junctions/platform.bst:pkgs/dbus.bst > plain.log; bga extract . plain.log out1
Wrote run directory to out1 - targets=['junctions/platform.bst:pkgs/dbus.bst'], 3 elements, 3 dependencies, 2 spans
$ bga wrap . w.log -- bst build junctions/platform.bst:pkgs/zlib.bst; bga extract . w.log out2
Wrote run directory to out2 - targets=['junctions/platform.bst:pkgs/zlib.bst'], 2 elements, 1 dependencies, 0 spans
# both logs still print `Targets: pkgs/dbus.bst` / `pkgs/zlib.bst`
tests/unit/test_a_bare_log_keeps_its_junctioned_target.py: 7 passed (one real-bst raw-log extract)
```

| Mutation (`tools/bst_extract_run.py`) | Red |
|---|---|
| B1 the Pipeline block unread (header stands) | 5 of 7 |
| B2 no refusal on a colliding name | 1 |
| B3 `split(":")[-1]` -> `split(":")[0]` | 1 |
| B4 `--target` not passed to `extract_run` | 1 |
| B5 the wrapper's `[wrapper][...]` prefix not stripped | 1 |

Deviation: `extract --help` sat at 69 lines against its 67 cap with the new flag; the help text was cut to 67.
`ci.yml`'s bst tier count moved 55 -> 56 for the real-bst test.
