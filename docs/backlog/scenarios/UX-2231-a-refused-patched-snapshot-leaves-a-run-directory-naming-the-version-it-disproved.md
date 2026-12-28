# UX-2231: a refused patched snapshot leaves a run directory naming the version it disproved

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** breaker on round 224's merged head, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

`take_snapshot(..., bst_patch_version="2.8.2")` with the tracer's preflight reading 2.8.3 refuses ("nothing was
captured", exit 2) yet keeps `.bga/runs/<stamp>/`, holding only `capture-context.txt` ending
`bst_patch: jobserver 2.8.2` - the version the preflight disproved. `bga-snapshot --list` counts it, and snapshot
`main` then prints "Re-run with --diagnose", which records nothing about a version refusal. `UX-1322`'s cleanup
(`tools/bga_snapshot.py` `main`, after `take_snapshot`) removes the directory only for a non-bst command; a bst
command refused before any build has no such path. The path is older than `UX-2223`; the version refusal is its new
trigger.

## Decomposition

surfaces: `tools/bga_snapshot.py` `main`'s post-`take_snapshot` cleanup
input classes: a bst command whose tracer refuses the patch version before any build; a bst command that built
journey: `capture` (`bga-snapshot --bst-patch jobserver`) -> `--list`
guards: the refused run leaves no directory and no `--diagnose` hint; a run that built keeps its directory

## Required Fix

A snapshot whose tracer refused before any `bst build` ran (no wrapped log, the refusal's exit) is removed as
`UX-1322`'s non-bst case is, with the tracer's refusal the last line, not "Re-run with --diagnose".

## Out of Scope

The preflight's version read itself (`UX-2223`); `--diagnose`'s content for a build that did run.

## Acceptance Test

`main` over a stand-in tracer that refuses with `nothing was captured` and exit 2 for a bst command leaves no
directory under `.bga/runs/`, `--list` counts 0, and stderr carries no "Re-run with --diagnose"; a stand-in that
writes the wrapped log keeps its directory.

## Decision

The session's, 2026-12-22, on main 64df99f03 (round 242, lane U).

- `tools/bga_snapshot.py` `main`'s `UX-1322` branch also takes a bst command when no wrapped log exists **and** the
  tracer's status is 2, its own refusal code. `run_wrapped` writes the log's header before it starts bst, so no
  log is no build. An interrupt before the build (130, 143) keeps its directory and its message.
- The branch prints `Nothing was kept: ... was removed.` before the tracer's refusal is lost: the refusal must be the
  last line of stderr, so for a bst command the removal is silent or comes first.

Declined: matching the refusal's text; a status and a missing file are what the tracer already promises.

## Outcome (round 242, 2026-12-22)

### Gap measured (e433d452b)

Real tracer, only `bst_patch_preflight` stubbed to read 2.8.2 then 2.8.3, `bga_snapshot.main` with
`--jobserver 2 --bst-patch jobserver -- bst build x.bst` (real bst 2.8.2 on PATH):

```text
bga: --bst-patch: BuildStream was 2.8.2 when the capture began and is 2.8.3 now; nothing was captured
No run directory was extracted - the build exited 2 and its log has no completed elements to read. ...
Re-run with --diagnose to record what the bwrap shim received and exec'd; ...
status 2 snapshots 1 [['capture-context.txt', 'tail.json']]
bst_patch: jobserver 2.8.2
```

### Close measured (same script, after)

```text
Capturing into <project>/.bga/runs/20261222T152132Z
bga: --bst-patch: BuildStream was 2.8.2 when the capture began and is 2.8.3 now; nothing was captured
status 2 snapshots 0 []
```

The same with `--diagnose` and with `--no-inject`: 0 snapshots. Real `bst build --no-such-option` (bst exits 2,
no stub): status 2, the directory kept, `build.log` beginning `Executing command: bst build --no-such-option` -
also under `--diagnose` and `--no-inject`. The guard file: 12 passed.

### Which `bst` commands keep their directory

| path to the post-`take_snapshot` branch, or past it | log | kept | why |
|---|---|---|---|
| `--bst-patch` refusal in the tracer (status 2) | none | no | the fix |
| model refusal / `ModelRefusal` (status 2); `snapshot` passes no model flag | none | no | a pre-build refusal |
| `bst` itself exits 2, with or without `--diagnose`/`--no-inject` | header | yes | a build was launched |
| interrupt before the build (128 + signal) | none | yes | status is not 2 |
| `TraceError` before the build (no bwrap, hook compile; status 1) | none | yes | not 2; still prints the `--diagnose` hint |
| missing `bst` | - | none made | refused in `main` before any write |
| `bst` gone after that check (`Popen` raises after the header) | header | yes | an exception, not a status |
| `--jobserver-auth-override @<unreadable>`: `SystemExit(2)` from `take_snapshot` | none | yes | never reaches the branch |
| the tracer's own `parser.error`: `SystemExit(2)` | none | yes | never reaches the branch (read, not run) |

The `@<unreadable>` row is measured: status 2, one directory holding `capture-context.txt` and `capture.pid`.

### Mutations (`PYTHONDONTWRITEBYTECODE=1`, the guard file, 12 tests)

| mutation in `main` | red | tests |
|---|---|---|
| fix reverted (`refused = wrapper`) | 2 failed, 10 passed | the real-tracer refusal; `refused-before-any-build` |
| status condition dropped (`refused = True`) | 1 failed, 11 passed | `interrupted-before-the-build` |
| any non-zero status refuses | 1 failed, 11 passed | `interrupted-before-the-build` |
| log check dropped (`if refused:`) | 1 failed, 11 passed | `bst-exited-2` |
| removal message printed for `bst` too | 2 failed, 10 passed | both refusal cases |

**Deviation:** none from the Required Fix; two refusals that never reach this branch are `UX-2552`.
