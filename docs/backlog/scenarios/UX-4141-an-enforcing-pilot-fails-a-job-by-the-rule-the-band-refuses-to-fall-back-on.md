# UX-4141: an enforcing pilot fails a job by the 1% rule that the band refuses to fall back on

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** designing `UX-4140`, 2026-12-28 | **Serves:** R4, R6 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

With fewer than four earlier builds that count, `--band-from-class` refuses (exit 8), because one build against one is a coin toss (`UX-899`). `examples/ci/bga-pilot.sh` then compares against the fixed 1% rule and, with `PILOT_ENFORCE=on`, fails
the job on that verdict. The guide's exit code table says "comments against the 1% rule" and not that it can fail the job.

It is not only the first days: a build counts only on its own CPU model. On 11 stored freedesktop-sdk captures from GitHub's runners (five models), each judged after ten orders of the others, no verdict was the band's, and 39 of 110 were red by the
1% rule. 24 of those were on captures of one cut with no slowdown put in: `20261220T085813Z` in 10 of 10 orders (+6.0% against the one kept build of its CPU model), `20261227T094249Z` in 10 of 10, `20261206T111042Z` in 4.
With `--allow-cross-host` the band judged all 110, and none of those nine captures was red.

## Decomposition

surfaces: `examples/ci/bga-pilot.sh` (`cmd_report`), `docs/guides/pilot.md`
inputs: a red by the band; a red by the rule; nothing judged; each with enforcement on and off
track: judgement: whether a team can ask for the rule to fail a job

## Required Fix

`PILOT_ENFORCE=on` fails a job only on a verdict that the band gave. The comment is still posted, and says that the job does not fail on it.

## Out of Scope

How many builds the band needs, and which hosts count.

## Acceptance Test

With `PILOT_ENFORCE=on` and two kept builds, a slower build exits 0 and its comment names the 1% rule; with four, it exits 4. Mutation: the job fails whatever judged it.
