# UX-2193: blast and whatif exit 0 on an element they refuse

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 10, finding 3 (2026-12-15) | **Serves:** R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write (`test_a_refused_element_exits_nonzero.py`)

## Motivation

`real-project.md`'s Junctions section says a short name only a junction ships "is refused with its full name offered"
(`UX-1330`). On `tests/fixtures/nested_junctions/run`, at `78f1d598`:

```text
$ bga blast pkgs/e.bst <run>              ... Did you mean junctions/platform.bst:pkgs/e.bst?   exit 0
$ bga whatif <run> --element pkgs/e.bst   Refused: Not in this run's graph: pkgs/e.bst ...      exit 0
$ bga blast nosuch.bst <run>              No element of that name is in this run. ...           exit 0
```

A CI gatekeeper (R4) scripting `bga blast X || fail` reads a typo as an answer.

## Decomposition

Input classes: a junction-only short name; a name in no project; a whatif with one refused and one answered scenario.
Journey: `bga blast` and `bga whatif` from a CI script, exit status read.

## Required Fix

Decide the exit status of an element neither command can resolve (the store's refusals use 2 and 6), apply it to both
commands, and say it in `cli.md`. A whatif that answers some scenarios and refuses others needs its own rule.

## Out of Scope

Substituting the qualified name; `UX-1330` refuses rather than guesses, and that stays.

## Acceptance Test

Both commands exit non-zero on the three inputs above, and zero on a resolved name (container).
