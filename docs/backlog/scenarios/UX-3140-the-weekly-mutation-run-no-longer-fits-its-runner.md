# UX-3140: the weekly mutation run no longer fits its runner

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 279, reading job times for `UX-2759`, 2026-12-23 | **Serves:** a session reading the mutation ledger | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_mutation_run_out_of_time_names_what_it_left.py`

## Motivation

`mutation.yml` mutates the modules the week touched and publishes its ledger as its last step. Run 50613484805 (2026-12-20) was cut
at GitHub's 360 minutes with nothing published, so that week has no reading. The runs before it, newest first:

```text
360.3 cancelled   308.2   314.4   30.6   71.1   0.5   85.7   102.3   (minutes)
```

A busy week touches more modules than six hours can mutate, and every week since 2026-12-06 has been a busy one.

## Decomposition

surfaces: `tools/dev_mutation.py`, `.github/workflows/mutation.yml`
input classes: a week that fits; a week that does not
guards: a run out of time still publishes what it measured, and says what it left

## Decision

Both: the run stops itself, and it is split over four runners. `--budget` ends a run inside its own limit: a module gets an even share of what is
left, 20 min at least, and one cut short keeps the mutants it read. The modules are taken longest unread first, and the ones the last section
left are taken up again though nobody touched them, so no module waits for ever. Each runner takes every fourth module and uploads what it has
even when cut; a job after them writes one section. The runners no longer hold the `records` queue, where the old job kept CI's three adopt
jobs waiting for its six hours; the last job alone does, for a minute. Off the default branch the section goes to the run's page only.
Files: `tools/dev_mutation.py`, `.github/workflows/mutation.yml`
Class: optimization

## Required Fix

The run stops itself inside its limit, publishes the modules it finished and names the ones it left, or splits them over runners.

## Out of Scope

Gating a pull request on a survivor (`UX-703`).

## Acceptance Test

A run given less time than its modules need publishes a row per finished module and names the rest.

## Outcome

Closed 2026-12-24, round 296. A real run given 1 min for three modules, `mutmut` 3.10.0, 4 vCPU container:

```text
python tools/dev_mutation.py --budget 1 --module tools/dev_finding_coverage.py --module tools/jobserver/__init__.py --module tools/dev_track_cost.py
| `tools/dev_finding_coverage.py` | 211 of 211 | 48 | 163 | 8 | 9 |
163 survivor(s) over 1 module(s) read, of 1 run.
Left for the next run: `tools/jobserver/__init__.py`, `tools/dev_track_cost.py` (2 module(s), out of time).
```

`python3 -m pytest tests/unit/test_a_mutation_run_out_of_time_names_what_it_left.py`: 11 passed.

Mutations, each red: no stop at the budget; the first module given all of it; a slice past the end; what was left not taken up again; an old
section's unrun mutants counted as read; every shard given every module; a shard's plan not kept before its first module; the merge naming the
finished modules as left; the workflow's limit equal to its budget; the publish job skipped when a shard is cut. A process left behind not
killed: the guard hangs, no verdict.

This week is 126 modules. 4 runners of 300 min give each 9.5 min, less than the 20 min floor, so a week like this one leaves some. They come first
the next Sunday.

Trials on this branch, run 51556062792 and 51562380451, 25 min a shard: every runner ended by itself after 14 to 26 min and uploaded. The first
run's last job wrote the section to its page. The second's failed on `import pytest`, which it does not install; the plugin no longer imports it
(mutation: the import back, red).
