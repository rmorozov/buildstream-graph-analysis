# UX-3749: the tier targets select the tests that need root

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the retro of 2026-12-21, proposal 1; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** whoever runs a tier, and main's CI | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`make test` leaves out `lab_root` tests; `make test-small`, `-medium`, `-large` and `-fast` do not. On `415f9cee5` 11 tests are both small and `lab_root`:

```text
$ python3 -m pytest --collect-only -q -m "small and lab_root" tests
11/28649 tests collected (28638 deselected)
```

On 2026-12-21 one of them turned main red through a step that runs a tier and that no pull request runs.

## Decomposition

surfaces: `Makefile`, the four tier targets
inputs: a root and an ordinary user
gap: the filter is written on two of six targets
track: judgement: the filter on each target, or one variable they share

## Required Fix

The four tier targets leave out `lab_root` as `make test` does.

## Out of Scope

The root step in CI, which stays the one place they run.

## Acceptance Test

A test reads each pytest target in the `Makefile` and is red when one that selects by tier lacks the filter; removing it from `test-small` reddens it.

## Outcome (round 328, 2026-12-26)

**Premise:** held. The four tier targets take `and not lab_root`. CI's daily single-process run uses `test-small`; the root-only cells keep their own step.

```text
$ python3 -m pytest --collect-only -q -m "small and lab_root" tests      10 collected: `make test-small` ran them before, and does not now
```

| # | mutation | reddened |
|---|---|---|
| M1 | the filter taken from `test-small`, or from `test-fast` | `test_no_makefile_run_selects_the_root_only_cells`, 1 each |
