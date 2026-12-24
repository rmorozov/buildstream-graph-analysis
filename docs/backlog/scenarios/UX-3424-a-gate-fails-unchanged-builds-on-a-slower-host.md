# UX-3424: a gate fails builds that changed nothing when the host was slower

**Priority:** High | **Status:** 🔴 Not Started | **Found by:** the advisor's review of PR 531, 2026-12-24, re-measured on 4d8168269 | **Serves:** R3 | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`--fail-on-regression` reads the total alone, and with `--discount-shift=proven` it takes out one number, and only where every
unchanged element moved one way (`_gate_ratio`, `bga/shift.py`). One short element that rounds to the same second stops that.
Random pairs with nothing changed, thirty elements unchanged and five re-keyed, a threshold of 5%:

```text
$ PYTHONPATH=. python3 docs/audits/data/round-298/gate_rates.py 100
host x1.15, --discount-shift None: host_speed, gate fails 99; improved, gate fails 1
host x1.15, --discount-shift proven: host_speed, gate fails 28; host_speed, gate passes 71; improved, gate fails 1
```

The advisor's own mix, with more short elements, failed 126 of 150 with the switch. Since UX-3415 the text says "no change
beyond host speed" beside exit 4. A team that gates review builds on shared agents meets this daily.

## Decomposition

surfaces: `_gate_ratio` in `bga/shift.py`, `regression_exceeds_threshold` and `gate_rule_line` in `bga/compare.py`, `docs/guides/cli.md`, `docs/guides/ci-comment.md`
inputs: the switch passed and not; short elements that round alike; a real regression on a slower host; two hosts
journey: R3 reads a red gate on a build that changed nothing
gap: the verdict allows for the range and the gate does not

## Required Fix

Where the switch is passed, the gate fails only a total that is over the threshold at the control group's upper end too. Whether
the switch becomes the default for a gate is the owner's call: it changes exit codes.

## Out of Scope

The verdict's own range (UX-3415).

## Acceptance Test

Of 100 seeded pairs with nothing changed on a x1.15 host, the gate with the switch fails at most 5; a planted +25% on the
re-keyed elements that the verdict calls `regressed` still fails it; reading the median alone again reddens it.
