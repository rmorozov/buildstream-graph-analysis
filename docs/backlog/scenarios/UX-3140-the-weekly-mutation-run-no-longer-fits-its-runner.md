# UX-3140: the weekly mutation run no longer fits its runner

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 279, reading job times for `UX-2759`, 2026-12-23 | **Serves:** a session reading the mutation ledger | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names it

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

## Required Fix

The run stops itself inside its limit, publishes the modules it finished and names the ones it left, or splits them over runners.

## Out of Scope

Gating a pull request on a survivor (`UX-703`).

## Acceptance Test

A run given less time than its modules need publishes a row per finished module and names the rest.
