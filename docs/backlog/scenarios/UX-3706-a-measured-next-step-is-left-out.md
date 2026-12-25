# UX-3706: `compare` and `analyze` hold a measured next step and do not print it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the analysis of 2026-12-25, chosen by the owner for the next release | **Serves:** a build owner, or an agent, that follows `Next:` | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_every_printed_next_step_runs.py

## Motivation

```text
$ bga compare tests/fixtures/cutoff_pair/before tests/fixtures/cutoff_pair/comment
Refusing to compare these runs (run_mode): ...
$ bga cutoff tests/fixtures/cutoff_pair/before tests/fixtures/cutoff_pair/comment
  Skipped: 4 of 5 re-keyed elements, 1.1s of 1.1s build time
```

A full build and the rebuild after an edit are the pair `cutoff` reads, and `compare` refuses them with no word of it. `bga floors` prints the capture
that tries the pool its `Builders:` line proposes; `analyze`, which prints the same line, does not.

## Decomposition

surfaces: `bga/next_steps.py`, `bga/findings.py`, `bga/cli.py`; `cli.md`'s table of steps
gap: a step is chosen by verdict or diagnosis; none by the pair's outputs, and none by the cores that were idle under a full element
track: bounded

## Required Fix

`compare` ends in `bga cutoff` on its pair where both captures recorded their outputs and at least 5% of the re-keyed build work was done again from
unchanged inputs, on a refused pair too. `analyze` ends in a capture under `--jobserver auto` where the `Builders:` line proposes it with no memory
bound, the run had none, a critical-path element worth 10% of the build kept 75% of its jobs busy without waiting for a core, and one core or more was idle.

## Out of Scope

A pool trial where cores are oversubscribed, which the analysis named as its example: `docs/guides/jobserver.md`'s readings say that the pool pays where
cores are idle. New measurements.

## Acceptance Test

On three real builds the step follows the comment edit and not the code edit, and its figure is `cutoff`'s. Each condition of the pool step, taken away,
takes the step away. Dropping any one condition reddens a cell.

## Outcome (round 319, 2026-12-25)

**Premise:** held for `cutoff`. For the pool, the analysis' own case was the wrong way round; see Out of Scope.

```text
$ bga compare tests/fixtures/cutoff_pair/before tests/fixtures/cutoff_pair/comment
Refusing to compare these runs (run_mode): ...
Next:
  4 of 5 re-keyed elements were built again from unchanged inputs: 1.1 s of 1.1 s build work.
    bga cutoff tests/fixtures/cutoff_pair/before tests/fixtures/cutoff_pair/comment
```

`examples/11-serial-giant`, a real build on 4 cores: `analyze` proposed `bga snapshot --fresh-cache --jobserver auto -- bst --builders 2 ...`, and that build
took 11.0 s against 14.2 s (`giant.bst` 7.1 s against 11.0 s). One pair, so it shows that the step can be followed and not what it saves elsewhere.

| # | mutation | reddened |
|---|---|---|
| M1 | one condition of the pool step taken away, 14: slots, kind, share, over-width, one job, a waited core, idle cores, no reading, memory, mode, `auto`, worth | `TestAnalyzeTriesThePool`, `TestEachConditionOfThePoolStep`, 1 to 2 each |
| M2 | the 5% share at 4% and 6%; no gate on a saving of 0 | `test_the_share_it_takes`, 1 each |
| M3 | a capture with no recorded outputs read from a cache | `test_nor_does_a_capture_that_recorded_no_output`, 4 cells |
| M4 | an exception of a damaged record not caught, 2 | `test_a_damaged_record_costs_the_step_alone`, 1 each |
| M5 | an alias for a run that has none, or of another store | `test_a_run_with_no_alias_keeps_both_as_paths`, 1 each |
| M6 | the step left out of the compared, or of the refused, pair | `TestCompareLeadsToCutoff`, 1 and 2 |
| M7 | the file view's cores left out of the idle ones, or of the reason, 2 | `TestEachConditionOfThePoolStep`, 1 each |

The verifier found seven conditions that no test held, a pool offered to an element whose kind never joins one, and both runs loaded a second time. `compare`
now hands over the runs it loaded:

```text
$ bga compare A B --allow-mismatch -q      # two synthetic runs of 1,202 elements, three times each
main                  3.40 s  3.23 s  3.06 s
both loaded again     3.45 s  3.15 s  3.12 s
as it is now          3.14 s  3.12 s  3.19 s
```

The verifier's own reading, 4.4 s to 6.7 s on 1,200 elements and 72 s to 118 s on 5,000, was not reproduced at 1,202; 5,000 was not timed again.

**Codex on PR 551**: `cores_busy` leaves out the CPU of `buildbox-fuse`, so a build with 1.6 cores of its own and 2.3 of file view on 4 cores was told that it
had idle ones. Both are counted now, and the reason names the file view's share.
A record without its list of outputs, `{"elements": null}`, passed for one, and `cutoff` then read the machine's cache; the step asks `cutoff`'s own reader now.
