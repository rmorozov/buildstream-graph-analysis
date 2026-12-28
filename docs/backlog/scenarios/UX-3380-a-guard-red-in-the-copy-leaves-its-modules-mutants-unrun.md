# UX-3380: one guard red in the unmutated copy leaves a module's mutants unrun, and the ledger files them as survivors

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3140`'s reading of the ledger, round 296, 2026-12-24 | **Serves:** a session reading the mutation ledger | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_mutant_that_never_ran_is_not_a_survivor.py`

## Motivation

`mutmut` runs a module's guards on an unmutated copy of the tree first and stops at the first red. A copy is no git checkout, so a guard that
reads `git log` or `git ls-files` is red there, and the more guards a module has the surer one is. `dev_mutation.py` then filed every mutant
as a survivor with `not checked`. The ledger's last section, 2026-12-14, and one module by hand:

```text
48,265 survivors: 45,941 not checked (95%), 1,491 survived, 613 no tests, 220 other
modules whose mutants ran: 10 of 29, none with more than 10 guard files
tools/dev_finding_coverage.py: 0 of 211 mutants run, "failed to collect stats. runner returned 1"
the ledger itself: 35.5 MB, a row repeating up to 200 guard names
```

`bga/cli.py`, `bga/findings.py` and the tracer have never been read.

## Decomposition

surfaces: `tools/dev_mutation.py`, `tools/dev_mutation_baseline.py`
input classes: a guard red in the copy; a guard file that does not import there; every guard green; no guard that calls the module
guards: a red guard costs the module that guard alone; a mutant that never ran is counted apart

## Decision

A pytest plugin of our own runs in every pytest `mutmut` starts. In the run before the mutants it records the red tests and exits 0; in every later
one it leaves them out. That first run goes over all cores (`mutmut` 3.10's `pytest_add_cli_args_stats_run`), and the second, which ran the same
guards again only as a gate, only collects. Turned down: a linked git worktree under `mutants/`, which heals the git readers and no guard that
reads the mutated file as text.
Files: `tools/dev_mutation.py`, `tools/dev_mutation_baseline.py`
Class: optimization

## Required Fix

Leave out the tests the unmutated copy fails, say how many, and count a mutant that never ran as unread.

## Out of Scope

Making the copy a checkout those guards can read. The old sections stay as they were written.

## Acceptance Test

A module with a guard red in the copy has its mutants run, and its row says how many ran, of how many, and how many tests were left out.

## Outcome

Closed 2026-12-24, round 296. `mutmut` 3.10.0, Python 3.12, 4 vCPU container:

```text
python tools/dev_mutation.py --module tools/dev_finding_coverage.py        before        after
mutants run                                                              0 of 211   211 of 211
killed / survived / no tests                                            0 / 0 / 0   48 / 41 / 122
tests left out, red in the copy                                       the first red        9
whole command                                                                20 s         44 s
bga/correlate.py, 51 guard files: its run before the mutants, now whole    aborted      4 min 37 s, 11 left out
```

`python3 -m pytest tests/unit/test_a_mutant_that_never_ran_is_not_a_survivor.py`: 14 passed.

Mutations, each red: stop at the first red; stop at a file that does not import; the first run exiting red; a red test not left out; a second
record forgetting the first; `not checked` counted a survivor; "no guard calls the module" ignored; every guard name spelled out.

The first trial on GitHub's runners (run 51556062792, 25 min a shard) read 4 of 11 modules in whole or nearly. Five stopped because the second
run, which only collects, met a guard file that reads the `Makefile` as it is imported, and the copy had none. `bga/cli.py` (229 guard files) and
`bga/findings.py` (84) spent their 20 min on their guards. So every file of the tree's root is copied, the second run passes over a file that
does not import, and the guards get a third of a module's time, quickest first, 60 s a test at most; the row says how many were not reached.
Mutations, each red: the second run stopped by that file; no clock; a late test run after all; a clock that never ends; the guards in name order;
no `Makefile` in the copy.

The second trial (run 51562380451, 25 min a shard):

```text
bga/blast.py        1,817 of 1,817    bga/bundle.py     1,274 of 1,916    bga/analyzer.py    188 of 2,885
bga/artifact_weight.py  491 of 491    bga/cmake_names.py      13 of 13    bga/findings.py      0 of 7,620
bga/cli.py: "8,466 of 8,466, 0 killed", with 4,489 of its tests not started
```

The last one was the old defect again: "no guard calls it" is not known while tests were not reached, so such a mutant is now unread (mutation:
that rule off, red). The largest modules still read nothing, for a reason of their own: `UX-3381`.

`no tests` means that no guard calls the function in its own process; a function reached only through a command a guard starts reads so too.
A row now spells five guards and counts the rest. `test_classify_names_every_verdict_mutmut_3_7_can_print` moved with the claim: it held that a
`not checked` mutant is a survivor, which is the defect.
