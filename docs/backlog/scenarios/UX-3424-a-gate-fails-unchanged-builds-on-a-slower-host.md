# UX-3424: a gate fails builds that changed nothing when the host was slower

**Priority:** High | **Status:** 🟢 Done | **Found by:** the advisor's review of PR 531, 2026-12-24, re-measured on 4d8168269 | **Serves:** R3 | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_gate_does_not_fail_what_only_the_host_did.py`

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

## Decision

Files: bga/shift.py, bga/compare.py, bga/cli.py, bga/schemas.py, docs/guides/cli.md, docs/guides/ci-comment.md, tests/unit/test_a_gate_does_not_fail_what_only_the_host_did.py
Guard: `tests/unit/test_a_gate_does_not_fail_what_only_the_host_did.py`
Mutation: the range not read; the median taken out; the switch needed again

- **Route:** the gate fails a total over the threshold with the control group's ratio taken out, and still 1% slower with the
  high end of its range taken out. At the default threshold that is exactly what the verdict calls `regressed`.
- Not the row's own proposal, the threshold at the high end: it fails as few unchanged builds and misses more real changes.
- **Default:** the gate does this unasked where same-key elements measured the machine, since the verdict beside it does.
  `always` and the two-host ratio are no measurement of the machine, so those still need the switch.
- Where nothing in the project changed (every key the same, five or more timed, nothing more built) the gate passes: the verdict
  still says `regressed`, for that is news of the machine.
- `gate_ratio`, an hour old and in no release, goes: the gate reads `ratio` and `ratio_high`.

## Out of Scope

The verdict's own range (UX-3415).

## Acceptance Test

Of 100 seeded pairs with nothing changed on a x1.15 host, the gate with the switch fails at most 5; a planted +25% on the
re-keyed elements that the verdict calls `regressed` still fails it; reading the median alone again reddens it.

## Outcome (round 306, 2026-12-24)

Gap and close, `PYTHONPATH=. python3 docs/audits/data/round-298/gate_rates.py 100`, a threshold of 5%:

```text
host x1.15                      ed29a58e3    now
no switch                       100 fail     0 fail
--discount-shift=proven          29 fail     0 fail
```

Rules compared, `PYTHONPATH=. python3 docs/audits/data/round-306/gate_power.py 300 0.02`, % of pairs that fail at 5%. `known` takes out the
host's true speed, the best a gate could do; `both` is the rule taken:

```text
unchanged + re-keyed  host   change   total  median  high  both  known
30 + 5, ~15 s         x1.15   none      100       9     0     0      1
                      x1.15   +25%      100      32    11    21     24
60 + 5, ~3 s          x1.15   none      100     100     0     0      0
                      x1.15   +50%      100     100     3    12     24
6 + 5, ~15 s          x1.15   none      100      32     0     1      4
                      x1.15   +25%      100      73    45    57     63
```

**The price:** at the default 1%, on a host that did not change speed (30 + 5): unchanged builds failed in 24% and now in none; +25% on
the five failed in 76% and now in 34%. With 10% noise per element, +50% at 5% goes from 59% to 22%. `UX-3425` is the way to win that back.

`python3 -m pytest -q tests/unit/test_a_gate_does_not_fail_what_only_the_host_did.py` with the guards of `UX-3415` and `UX-2850`: 200 passed.

| mutation | failed |
|---|---|
| the switch needed again / any shift taken out unasked | 19 / 1 |
| the median taken out | 33 |
| the range not read | 22 |
| the threshold read at the high end only / not at the ratio | 1 / 1 |
| 1% asked of the high end whatever the threshold; no slowdown counts as one | 1 / 1 |
| a gate on the band reads the ratio, not the high end | 1 |
| an unchanged project gated / a short re-keyed element ignored / lost cache passes | 1 / 1 / 1 |
| a pass over the limit says nothing / without `never` / without the range | 6 / 5 / 5 |
| that line reads the threshold, not the band / drops the band | 1 / 1 |
| `never` offered on a failure / ignored | 1 / 27 |
| the comment calls a total over the limit "within" it | 5 |
| a faster total that fails is called slower without a word why | 1 |
| `judges_gate` true with nothing taken out | 1 |

The verifier held it: a build of which nothing changed still failed, the pass line named the ratio where the range had decided, five mutations
survived, and seven sentences said the old rule. All fixed. `gate_rates.py` reads the gate's rule and not the exit code; the guards read both.

Changed on purpose in the older guards: `UX-3415`'s "never the range" cells and `UX-2850`'s "only when it is passed" expected
exit 4 for the builds this row is about.

Not fixed: with fewer than five same-key elements, or with other settings, nothing measures the machine and the total alone
is gated, as before. On two hosts the gate never runs, whatever `--allow-cross-host` says: filed as `UX-3560`.
