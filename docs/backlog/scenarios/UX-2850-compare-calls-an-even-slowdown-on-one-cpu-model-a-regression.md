# UX-2850: `bga compare` calls an even slowdown on one CPU model a regression

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_shift_is_the_machines_where_same_key_elements_prove_it.py`

## Motivation

Two freedesktop-sdk captures on the same CPU model read "REGRESSED +6.0%". The median element ratio is ×1.050; 15
elements grew and 2 shrank. That is a slower machine or a busier neighbour, the case `UX-1579` made "NO CHANGE BEYOND
HOST SPEED", but only where the two host classes differ. Shared runners of one model differ by more than this: the
project's own container drifted by 20% within a day.

## Decomposition

surfaces: `bga/compare.py`'s verdict
inputs: one model with an even shift, one with a few elements slower, two models, fewer than ten common elements
journey: did my change make it slower; extends `UX-1579`
gap: the machine's speed is taken out only when the machine's name changed

## Required Fix

The verdict says how much of the change is the median shift on any pair of hosts. On one host class an even shift is
named as such and is not called an improvement or a regression by the total alone; the gate's exit status says which
rule it used.

## Out of Scope

A change that slows every element alike, a compiler flag for one, looks the same. The line says so, and `UX-1754`
holds the documentation.

## Acceptance Test

An even ×1.05 on one host class does not read REGRESSED; one element ×2 among even ones does. Restoring the host-class
condition reddens the first.

## Outcome (round 264, 2026-12-23)

The first close called an even shift "no change beyond host speed" by its shape alone. Asked by Ruslan for a switch, it
was read again: 0 of the 23 timed elements of the pair below kept their cache key, because the project's revision moved,
so nothing there shows that the machine did it. The rule is now a control group and a switch.

- `--discount-shift=proven`, the default: the total is read against what elements with the same cache key in both runs
  moved. Under five of them, with every element's key unchanged, with other builders or max-jobs, or with the same-key
  elements standing still, nothing is taken out; the total's verdict stays and a line gives the shared shift and why.
- `always` reads it against the shift the slowest elements share, `never` against nothing.
- The gate follows the switch where it is passed, and reads the total alone where it is not, as before.

`python3 -m bga.cli compare /root/walk5/F/run /root/walk5/E/run`, two freedesktop-sdk captures on one CPU model:

```text
before   REGRESSED  (total duration +184.87s, +6.0%, 3057.98s -> 3242.85s)
proven   REGRESSED  the slowest elements share a +5.4% shift of the total's +6.0%: the machine, or a change that
                    reaches them all (0 of the 23 timed elements kept their cache key, too few to tell which; ...)
always   NO CHANGE BEYOND HOST SPEED   total x1.060, the shift the slowest elements share x1.054
never    REGRESSED
```

Two hosts keep `UX-1579`'s rule. On D and C, the pair with a control group (30 of 109 timed elements), it ran x1.155
beside a median of x1.140 and a total of x1.135.

`python3 -m pytest -q -n4 tests/unit/test_a_shift_is_the_machines_where_same_key_elements_prove_it.py` prints
`14 passed`; under each mutation:

| mutation | output |
|---|---|
| every timed element is the control group | 6 failed, 8 passed |
| a few same-key elements are enough | 1 failed, 13 passed |
| differing builders are the machine's | 1 failed, 13 passed |
| a run with nothing re-keyed is discounted | 1 failed, 13 passed |
| `never` is ignored | 2 failed, 12 passed |
| elements that moved both ways share a shift | 1 failed, 13 passed |
| the gate follows a switch that was not passed | 1 failed, 13 passed |
| the gate ignores a switch that was passed | 2 failed, 12 passed |

Deviation: without a control group an even slowdown on one host class still reads REGRESSED, beside the line; the
Required Fix asked for no verdict there, and no evidence supports one. No capture at hand has a control group on one
host class, so that path is held by the fixture alone.

After review: two runs that record no builders or max-jobs compared as equal, so an unrecorded change of settings could be
called the machine's. `proven` now takes nothing out there and says so (`settings-unknown`); without it: 3 failed.

After the fourth review: a band, its disputed region and `different work` were read before the shift was taken out, so
93.7 s on a machine proved 10% faster passed a gate that should fail it. `_total_kind` now reads the total at the
baseline's speed for the verdict and the gate; a gate not told to discount reads the plain total, and the CI comment
says so where the two disagree. 30 cases (change x machine x band) get the verdict of the baseline's own machine;
without the ratio in it: 23 failed.
