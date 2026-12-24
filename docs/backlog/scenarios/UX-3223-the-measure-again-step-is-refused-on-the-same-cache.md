# UX-3223: `analyze`'s printed measure-again step is refused on the same cache

**Priority:** High | **Status:** 🟢 Done | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_measure_again_pairs_with_a_full_run.py`

## Motivation

After a cold capture, `snapshot` prints `Make the change, then capture it the same way — run it in <project>.` with
`bga snapshot -- bst build all.bst`. Run as printed on the same cache, the capture is incremental, and the auto-compare
says `Refusing to compare these runs (run_mode): baseline is a full run and candidate is a incremental run`. A printed
step that the next command refuses (stall, step 18; walk raw `snap2.txt` 589-600).

## Decomposition

surfaces: `_measure_again` / `_wrapper_command` in `bga/findings.py` (round 267 owns that file), `bga/next_steps.py`
inputs: a full analyzed run; an incremental one; a wrapper build
journey: R1 makes the fix and follows the step to measure it
gap: the step omits the fresh cache a full baseline needs

## Required Fix

When the analyzed run is full, the measure-again step captures with a fresh cache (`XDG_CACHE_HOME=$(mktemp -d)`) or says it must; an incremental run keeps the plain step.

## Decision

Files: tools/bga_snapshot.py, bga/findings.py, bga/next_steps.py, docs/guides/cli.md, tests/unit/test_measure_again_pairs_with_a_full_run.py
Guard: `tests/unit/test_measure_again_pairs_with_a_full_run.py`
Mutation: drop the flag from either site; make the flag a no-op
Model: sonnet, high

- **Cause:** confirmed, at two sites: `compute_next_steps` (`bga/findings.py:3894`) and `next_steps._measure_again`. Neither reads the run mode.
- **Route:** a tool flag, `bga snapshot --fresh-cache`. The argv is then correct wherever it is printed (text, page, JSON) and needs no shell.
  - After the refusals and before `take_snapshot`, `main` sets `XDG_CACHE_HOME` to a `tempfile.mkdtemp()`, restores it afterwards, and prints `Fresh cache: PATH. It is kept; delete it when you are done.` Not sticky.
  - Help: `Build with an empty cache, so the capture is a full run. Not remembered.`
- **Steps:** when the run is `full`, argv is `bga snapshot --fresh-cache -- <build>`, with reason `Make the change, then capture it the same way, with an empty cache as this full run had — run it in {project}.` `incremental` and `unknown` stay as they are.
- **Twins to move in the same change:**
  - `_try_builders` (sweep, floors): flag in argv, `XDG_CACHE_HOME=$(mktemp -d)` out of the reason.
  - `compare._run_mode_next_step`: see UX-3224.
  - The page renders `next_steps[].argv`, so it follows with no JS change.
- **Rejected:**
  - Wording only in the reason: the walker pasted the command and was refused.
  - `env XDG_CACHE_HOME=$(mktemp -d)` in argv: quoted literally by `shlex.join`.
  - An `env` key on the step: a schema change plus every place that renders argv.
- **Files:** `tools/bga_snapshot.py`, `bga/findings.py`, `bga/next_steps.py`, `docs/guides/cli.md`. Size ~45. No schema change.
- **Guard:** `tests/unit/test_measure_again_pairs_with_a_full_run.py`:
  - (a) a stub build sees an empty, existing `XDG_CACHE_HOME`;
  - (b) analyze's and whatif's steps carry the flag if and only if the run is `full`;
  - (c) compare accepts full/full and refuses full/incremental.
  - Update pins at `test_every_printed_next_step_runs.py:449` and around `:515`, and `test_a_comparison_of_different_work_is_not_a_verdict.py:150`.
- **Mutations:** drop the flag from either site; make the flag a no-op.
- **Inputs:** full, incremental, unknown, wrapper build, store with no `capture-context.txt`.
- **State in cli.md:** a `cachedir` in the user's `buildstream.conf`, or a wrapper that clears its environment, wins over the flag. The old advice had the same limit.
- **Check:** the `test_help_is_short.py` cap (67 lines).

## Out of Scope

Changing compare's run-mode refusal.

## Acceptance Test

A guard runs the printed step's capture class against a full baseline and asserts compare accepts the pair; dropping the fresh cache reddens it.

## Outcome

### Gap, measured

The store copy of `tests/fixtures/macro_micro` (two full runs), before this change
(`git show 185e2ed3d:bga/findings.py`): measure-again was `bga snapshot -- bst build all.bst`
for any run mode, and `sweep`/`floors` carried `(XDG_CACHE_HOME=$(mktemp -d))` in the reason only.

### Close, measured

`bga analyze @last`, then `bga sweep @last`, in that store:

```text
  Make the change, then capture it the same way, with an empty cache as this full run had — run it in .../proj.
    bga snapshot --fresh-cache -- bst build all.bst
  The sweep's knee is where more builders stop paying. Capture a build at 2 to check it, with an empty cache — run it in .../proj.
    bga snapshot --fresh-cache -- bst --builders 2 build all.bst
```

`test_measure_again_pairs_with_a_full_run.py` runs the printed step over a stand-in tracer that is
incremental on a warm cache: `compare @baseline @last` exits 0 with the flag, refuses `run_mode`
without it. 22 passed.

### Mutations

| mutation | reddened |
|---|---|
| plain argv at `compute_next_steps` | 4 failed, 18 passed |
| plain argv at `_measure_again` | 4 failed, 18 passed |
| flag dropped in `_try_builders` | 1 failed, 21 passed |
| `_fresh_cache(False, …)` (flag is a no-op) | 5 failed, 17 passed |
| `XDG_CACHE_HOME` not restored | 3 failed, 19 passed |
| empty directory left behind | 1 failed, 21 passed |
| recorded `fresh_cache: yes` ignored | 2 failed, 20 passed |
| the `fresh_cache: yes` line not written | 1 failed, 21 passed |
| flag written into `.bga/config` | 1 failed, 21 passed |

### Deviation

The capture records `fresh_cache: yes` in `capture-context.txt`, and a run so captured gets the flag
whatever its mode reads (a remote cache makes a fresh capture read as incremental). The cache
directory is removed where the capture kept no snapshot. `--no-compare` and `--diagnose` help
shortened to hold the 67-line cap. `compare`'s own `mktemp` sentence moved with UX-3224.

### Held by the verifier, fixed

On a real build the step dropped `-o arch x86 --builders 8` and `--jobserver` under "as this full
run had"; `--help` promised a full run; a full stderr's `ENOSPC` could replace the build's exit
code. The step now repeats what `capture-context.txt` records and says "the same way" only then:

```text
Make the change, then capture it the same way, with an empty cache as this full run had — run it in .../proj.
  bga snapshot --fresh-cache --jobserver 4 -- bst -o arch x86 build --builders 8 all.bst
```

Printed argv is `shlex.join`ed (the text `Next:` block and copied findings joined on a space).

| mutation | reddened |
|---|---|
| a captured-fresh run called "this full run" | 1 failed, 38 passed |
| recorded `argv=` ignored / jobserver / patch dropped | 13, 2, 2 failed of 39 |
| a plan that is gone still called the same way | 1 failed, 38 passed |
| "the same way" claimed with nothing recovered | 4 failed, 35 passed |
| the `ENOSPC` suppression dropped / the old help text | 1, 1 failed of 39 |
| `' '.join` in the `Next:` block / copied finding | 4 failed of 39; 1 failed of 40 |

At the join with main 1a1f8ffce the step carries UX-3042's `--jobserver-fit` too, which a capture now records as
`jobserver_fit: yes`. Mutation: recorded from `fresh_cache` instead, 1 failed of 70.
