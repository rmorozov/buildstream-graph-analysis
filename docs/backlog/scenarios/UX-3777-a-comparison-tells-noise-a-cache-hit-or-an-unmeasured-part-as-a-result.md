# UX-3777: a comparison tells noise, a cache hit or an unmeasured part as a result

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · wrong-figure

**Guard:** `tests/unit/test_every_printed_next_step_runs.py`, `tests/unit/test_which_elements_caused_the_regression.py`, `tests/unit/test_the_cpu_floor_divides_by_cores.py`

## Motivation

After a machine-wide slowdown `compare` sends the reader to an element that did not grow, and beside an incremental run it says that elements "disappeared" when they came from the cache. Both are ordinary pairs of runs and both answers are wrong, so the row is High by `UX-3751`'s bar. A build with nothing traced also reads a CPU floor of 0.

The lines that wait with it: `dev_lows.py --group report wrong-figure`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-2908`](UX-2908-a-uniform-slowdown-makes-compare-name-a-blast-step-on-noise.md) a uniform slowdown makes `compare` name a blast step on noise. *Filed after 2026-12-13, not run again.*
- [`UX-3724`](UX-3724-compare-says-a-cached-element-disappeared.md) `bga compare` says an element served from the cache disappeared. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `bga/compare.py`, `bga/next_steps.py`, `bga/floors/cpu.py`, `bga/producer.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

What was not measured is said to be not measured; what lies inside the noise band is not named as a cause.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

The uniform x1.3 pair names no element; a pair with one cached and one removed element reads one of each; an untraced run has no CPU floor. Mutation: the noise band not asked.

## Outcome (round 329, 2026-12-26) — 🟢 Done

**The gap, measured** on `tests/fixtures/macro_micro/run` at `e41c358d4`, against a copy with every time x1.3, and against a copy whose graph lacks `lib-a.bst`
and whose trace lacks `lib-a.bst` and `lib-b.bst`:

```text
every element x1.3    Next:  lib-f.bst grew the most beyond the median ratio x1.300        (residual +0.05 s of a 46.13 s build)
one cached, one gone         2 disappeared
nothing measured             lb_cpu_us 0
```

**The close**, the same three:

```text
every element x1.3    no `blast` step; `correlate` alone where Plane 2 is beside the candidate
one cached, one gone         1 disappeared, 1 not built in the candidate
nothing measured             no lb_cpu_us
```

- `compare` names a grower only where what it grew by is outside the noise its verdict is judged against: half the width of the baseline runs' band, or 1% of the
  baseline total. A build that many elements slowed by less than that each gets no `blast` step; the table still lists them.
- `element_deltas.rows[].presence` has two more values, `not_built_in_candidate` and `not_built_in_baseline`: both graphs hold the element and one run did not build it.
  `appeared` and `disappeared` now mean that it joined or left the graph. A graph with no elements shows neither. The text and the page say it in words.
- Where the total grew and no element did, the sentence said that what moved was in elements added or removed, also where there were none. It now says that it is outside
  the elements' own time.
- A CPU floor is absent where no process was measured. Over measured processes 0 stays a measurement.

**No verdict and no gate moved**, by [`old_and_new.py`](../../audits/data/round-329/old_and_new.py) (seeds 0 to 599; elements cached, added, removed, re-keyed) in two worktrees:

```text
$ python3 old_and_new.py answer <e41c358d4> 600 o.json; python3 old_and_new.py answer <017294e49> 600 n.json; python3 old_and_new.py differ o.json n.json
600 pairs: {'improved': 219, 'different_work': 138, 'no_significant_change': 41, 'host_speed': 56, 'regressed': 146}
verdict: 0 differ
gate at 1, 5, 20%: 0 differ
passed by shift: 0 differ
rows but presence: 0 differ
different-work line: 0 differ
steps: 35 differ
counts: 278 differ
pairs with a step: 106 71
```

### Mutations verified red and reverted (13)

| mutation | failed |
|---|---|
| the noise band not asked; the baseline runs' band ignored | 2; 1 |
| what left the graph not asked; what joined it; an empty graph believed | 4; 3; 1 |
| the different-work line reads `disappeared` alone; the new counts not cited as evidence | 1; 2 |
| the gate for an unchanged project reads `appeared` alone | 1 |
| the earlier run asked for the elements that the candidate had cached | 1 |
| nothing measured keeps its floor; a measured 0 loses it | 3; 1 |
| the page prints the key | 1 |
| the sentence for a total alone names elements only one run built | 1 |

The ninth passed at first: no test had a cached element in a store of three runs. That test was added.

### Deviation from the Required Fix

One line of the group leaves the row: `54a881d`, an older capture extracted again is stamped as a new one. Its cause is another, the extraction signs for a capture that it
did not make, and the fix belongs in the capture, which would have to record how it read the peaks. It stays in `dev_lows.py`.

The sentence behind a verdict that was read against the machine's ratio still names the elements past that ratio, each with its seconds.

### Codex on PR 560

One finding, on `017294e491`: the 600 pairs had no command. Fixed: the script is committed, was run again from there, and its output stands above.

### CI on `acc9903ca`

Two older tests red, and the push gate had left both files to CI. `test_a_rekeyed_element_too_short_to_time_still_counts[all-slower]` asserted the defect: a `bga blast`
step with every element x1.05 and 0.00 s beyond the ratio. It now asserts that there is none, and that the other case still names `e11.bst`.
`test_the_changed_list_leads_with_the_longest` looked for `appeared` on elements that both graphs hold; it reads the new wording, its order unchanged.
