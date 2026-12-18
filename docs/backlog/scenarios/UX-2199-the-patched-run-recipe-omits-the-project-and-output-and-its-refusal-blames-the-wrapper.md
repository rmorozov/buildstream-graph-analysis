# UX-2199: the patched-run recipe omits the project and output, and its refusal blames the wrapper

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 11, findings 1, 2 and 10 (2026-12-16) | **Serves:** R2, R3 | **Topic:** docs | **Area:** unassigned | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write (`test_the_patched_run_recipe_runs_as_printed.py`)

## Motivation

`jobserver.md`'s "Trying it on your own project" prints `bga capture run --jobserver off -- /venv/bin/bst --builders N
build TARGET` with no `PROJECT_DIR OUTPUT`. Typed as printed (walk seed 11, `bb15f7c8`): step 1 takes the `bst` path as
the project ("`.../venv/bin/bst/.bga/tmp` is not writable (Not a directory)"); step 2 exits 2 with "`--bst-patch`: needs
`bst` itself after --, not a wrapper command", which names the wrong cause. The section's "the protocol page's
patched-scheduler row" names no file (`docs/design/jobserver-protocol.md`).

## Decomposition

Input classes: both positionals missing; one missing; options after the positionals. Journey: the guide's two steps.

## Required Fix

The two steps carry `PROJECT_DIR OUTPUT`; the refusal says the positionals are missing when they are; the protocol row
is a link.

## Out of Scope

The launcher's own refusals, which `UX-2212` guards.

## Acceptance Test

Both steps parse as printed, and `--bst-patch` with no positionals names them (container).

## Decision

```text
Route:     the tracer's `run` branch, before `bst_patch_refusal`: a PROJECT_DIR or OUTPUT that `is_bst_command` reads
           as bst and is not a directory means the positionals are missing - `parser.error` names which and prints
           `PROJECT_DIR OUTPUT -- bst ...`; the guide's two steps carry `PROJECT_DIR OUTPUT`, the protocol row a link
           to `../design/jobserver-protocol.md#actors`
Rejected:  bga/cli.py's pre-pass - cannot tell an option's value from a positional; `bst_patch_refusal`
           alone - step 1 has no --bst-patch
Files:     tools/bst_native_build_tracer.py, docs/guides/jobserver.md,
           tests/unit/test_the_patched_run_recipe_runs_as_printed.py
Size:      ~50 (8 code, 4 guide, 40 test)
Guard:     test_the_patched_run_recipe_runs_as_printed.py - each `bga capture run` line of "Trying it on your own
           project", read from the guide and parsed by the tracer's own parser, has both positionals before `--` and
           bst at cmd[0]; `--bst-patch jobserver -- /venv/bin/bst build t.bst` and `P -- bst build t.bst` exit 2
           naming the missing positionals, never "needs `bst` itself"
Mutation:  delete the check -> "needs `bst` itself" returns; drop `PROJECT_DIR OUTPUT` from step 2 -> the parse reds
Class:     product
Invariant: none
Proof:     none - parsed argv and one stat, before any pool, pid or pipe exists
Split:     track A with UX-2200 (the tracer's refusals); parallel with UX-2222, UX-2201; before UX-2223, UX-2217
```

## Attacks

### Pass 1, on the Decision (breaker design pass, `e10c650d5`)

Probes run `python3 -m tools.bst_native_build_tracer run ...` and `bga capture run ...` from
`/tmp/claude-0/r224-brk-design/`; none in the repo.

1. guard · "parsed by the tracer's own parser": the guide's lines carry `--jobserver auto`, which that parser
   refuses (`argument --jobserver: invalid int value: 'auto'`, exit 2); only `bga/cli.py`'s rewrite (line 3751)
   turns it into `N`. Read as written the guard reds on a correct guide or gets loosened. **Medium.** Parse each
   line through the bga rewrite, then the tracer's parser.
2. route · OUTPUT is a file, never a directory, so a real OUTPUT ending `/bst` is refused: `run proj runs/bst --
   .../bin/bst build t.bst` runs on the base (reaches "Compiling the trace hook"). **Low.** Fire only when
   `cmd` itself is not `is_bst_command`.
3. route · a cwd holding a directory named `bst` (a BuildStream checkout) with `-- bst build t.bst`: PROJECT_DIR
   `bst` is a directory, OUTPUT is `build`, so the check skips and "needs `bst` itself" returns (reproduced on
   the base, `cwdbst/`). **Low.** Name it in the guard or accept it in Out of Scope.

Tried with no break: `--bst-patch jobserver -- /venv/bin/bst build t.bst`, `P -- bst build t.bst` and
`-- bst --builders 4 build t.bst` all reach the Route's case (PROJECT_DIR or OUTPUT reads as bst, not a
directory); options after the positionals are UX-38's refusal first; a symlinked `bst` is read by name.
