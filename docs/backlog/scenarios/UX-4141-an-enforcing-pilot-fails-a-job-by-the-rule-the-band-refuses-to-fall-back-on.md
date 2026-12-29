# UX-4141: an enforcing pilot fails a job by the 1% rule that the band refuses to fall back on

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** designing `UX-4140`, 2026-12-28 | **Serves:** R4, R6 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_pilot_kit_runs_report_only.py`

## Motivation

With fewer than four earlier builds that count, `--band-from-class` refuses (exit 8), because one build against one is a coin toss (`UX-899`). `examples/ci/bga-pilot.sh` then compares against the fixed 1% rule and, with `PILOT_ENFORCE=on`, fails
the job on that verdict. The guide's exit code table says "comments against the 1% rule" and not that it can fail the job.

It is not only the first days: a build counts only on its own CPU model. On 11 stored freedesktop-sdk captures from GitHub's runners (five models), each judged after ten orders of the others, no verdict was the band's, and 39 of 110 were red by the
1% rule. 24 of those were on captures of one cut with no slowdown put in: `20261220T085813Z` in 10 of 10 orders (+6.0% against the one kept build of its CPU model), `20261227T094249Z` in 10 of 10, `20261206T111042Z` in 4.
With `--allow-cross-host` the band judged all 110, and none of those nine captures was red.

## Decomposition

surfaces: `examples/ci/bga-pilot.sh` (`judge`), `docs/guides/pilot.md`
inputs: a red by the band; a red by the rule; nothing judged; each with enforcement on and off
track: judgement: whether a team can ask for the rule to fail a job

## Required Fix

`PILOT_ENFORCE=on` fails a job only on a verdict that the band gave. The comment is still posted, and says that the job does not fail on it.

## Out of Scope

How many builds the band needs, and which hosts count.

## Acceptance Test

With `PILOT_ENFORCE=on` and two kept builds, a slower build exits 0 and its comment names the 1% rule; with four, it exits 4. Mutation: the job fails whatever judged it.

## Decision

A team cannot ask for the rule to fail a job: no switch. `PILOT_CROSS_HOST=on` is the way to a band where the agents differ, and `verdicts.tsv` says `rule` or `band` for each build, so a team sees whether its class is gated at all.

## Outcome (round 344, 2026-12-28)

`judge` returns 4 or 5 only where `judged` is `band`. An enforced red by the rule passes, and its comment ends with "This does not fail the job: too few earlier builds of this class on this kind of machine to know its usual spread."

```text
$ python3 -m pytest -q -n4 tests/unit/test_a_pilot_kit_runs_report_only.py tests/unit/test_the_pilot_kit_is_safe_on_a_shared_machine.py
96 passed in 26.80s
```

The gap, on the 110 replays above: 39 red, all by the rule. The same 110 now pass, for none had a band: on runners of five CPU models an enforcing pilot without `PILOT_CROSS_HOST=on` gates nothing for its first weeks, which the guide now says.

**Mutations**, 39 tests of the first file:

```text
the job fails whatever judged it     2 failed
no verdict fails it                  3 failed
the verdict is not returned          4 failed
enforcing is always on               6 failed
```

**Deviation:** the acceptance cells use three slower-build cases, with 2, 3 and 4 kept builds, each with enforcement on and off.
