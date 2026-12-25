# UX-2193: blast and whatif exit 0 on an element they refuse

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 10, finding 3 (2026-12-15) | **Serves:** R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_refused_element_exits_nonzero.py`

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

## Decision

- **Exit `2`** for a name that is not there, the code of an input that cannot be read. `6` is a comparison refused, which this is not.
- **An edge that is not there** exits `2` as well, also between two known elements: the question names what the run does not hold.
- **A mixed `whatif` exits `2` too**, when any one name (`--element`, an end of `--drop-edge`, `--split`) is unknown. It still prints what it can answer.
- **Every other refusal stays `0`**: no measured duration, an empty selection, an element this run did not build. The name was understood and the document says why it has no price.
- **`blast` on a path or a url** exits `2` only where nothing has that name; a file no element reads is an answer of zero.

## Outcome

Round 312, 2026-12-25. On `tests/fixtures/nested_junctions/run`, `main` at `698d477bb` and here:

```text
                                                     main     here
blast pkgs/e.bst                                     exit 0   exit 2
whatif --element pkgs/e.bst                          exit 0   exit 2
blast nosuch.bst                                     exit 0   exit 2
blast junctions/platform.bst:pkgs/e.bst              exit 0   exit 0
```

What is printed is unchanged, `--format json` included.

| mutation | reddened |
|---|---|
| `blast` returns 0; `whatif` returns 0 | 5 and 8 cells |
| any miss of `blast` exits 2 | `test_a_reach_of_zero_is_an_answer_and_a_file_nowhere_is_not` |
| a `.bst` path no project could look up exits 0 | `test_a_name_the_run_does_not_hold_exits_2_and_still_says_why` |
| every `.bst` path that feeds nothing exits 2 | `test_a_reach_of_zero_is_an_answer_and_a_file_nowhere_is_not` |
| `whatif` reads the elements' refusals alone; edges are not read; every refusal exits 2 | `test_a_whatif_exits_2_when_any_name_asked_is_unknown` |

Nine older test files held an exit 0. Six meant a refusal and now hold the 2. Three asked `blast` about a name their run
does not have (`toolchain.bst`, `work-a.bst`) and had checked an empty answer since they were written; they ask about `base.bst` now, and the
contract census then found `blast/v2`'s `by_element_kind` counts with no unit in the schema, which this row adds.

The verifier held this row: an element file of the project outside the run's graph exited 2 though it exists, and both `--help` texts still said "always
exits 0". Both are fixed; three clauses of `blast.unresolved` that no input reached are gone.

**Deviation from the Required Fix:** none.
