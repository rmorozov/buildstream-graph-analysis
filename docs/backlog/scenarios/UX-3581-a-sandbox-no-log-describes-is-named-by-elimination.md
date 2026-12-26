# UX-3581: a sandbox no log describes is named after the one element whose log was cut

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3430`'s breaker, round 310, 2026-12-25, pre-existing | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_sandbox_no_log_describes_is_nobodys.py`

## Motivation

`UX-1399` rules out each element whose whole log does not hold a sandbox's commands, and timing names the one left. A plugin that runs a sandbox with no
label leaves no block, so its whole log does not describe it. a.bst's second sandbox is such a one, and c.bst, building beside it, has a cut log:

```text
by_element         {"c.bst": 9, "a.bst": 3}      a.bst ran 7 of c.bst's 9
unused_candidates  a.bst: dep.bst                which that sandbox alone opened
```

`UX-3430`'s doubt takes the same rule: beside two cut logs such a sandbox stays nameless and withholds those two
elements alone.

## Decomposition

surfaces: the timing branch of `correlate_invocations` in `tools/bst_native_build_tracer.py`
inputs: commands no log holds beside one unsettled element, beside two, beside none; a log cut inside its block
journey: read an element's cost in a capture whose project has a plugin of its own
gap: a whole log is taken to describe every sandbox of its element
track: judgement

## Decision

`Route:` no name by elimination. Commands that no log holds name a sandbox only where one element alone was building and its log is not whole; beside others it is ambiguous, whatever
the logs ruled out. Measured over the real captures (`docs/audits/data/round-327/by_elimination.py`): the rule gives no name in a whole capture;
with one element's log lost, each in turn, it gives 92 of that element's 107 sandboxes, and 16 of 25. Those become nameless.
`Rejected:` trust the logs when exactly one sandbox and one cut log are left over: an element that runs no sandbox and lost its log takes the plugin's.
`Files:` `tools/bst_native_build_tracer.py`
`Guard:` `tests/unit/test_a_sandbox_no_log_describes_is_nobodys.py`
`Mutation:` name the one left; call it unmatched where one is left
`Class:` product
`Invariant:` a sandbox is named after an element by its commands, its project and tag, or because no other element was building
`Proof:` every sandbox of the real captures with one log lost: none named wrongly, and its owner among the doubted

## Attacks

Breaker, on the design (opus, 2026-12-26; 22 findings over the round's five rows), **new Highs: 0**. The design answers them.

1. **Medium · proxy** - `UX-3430`'s doubt took the same rule, so an element whose whole log lacks the commands was not doubted. A: with commands no log holds, `_could_be` doubts every element that was building.
2. **Low** - one element building, its log whole, without these commands. A: it stays unmatched, as before.

## Required Fix

Commands that no log holds are named by elimination only when the logs can be trusted to describe every sandbox. Measure on the real captures how many
names that rule gives today.

## Out of Scope

A sandbox with no commands digest at all.

## Acceptance Test

The capture above names the second sandbox after nobody. Naming it after c.bst reddens it.

## Outcome

Closed in round 327, 2026-12-26. The capture of the Motivation, main then this row:

```text
by_element         c.bst: 9, a.bst: 3      -> the plugin's sandbox under unknown
unused_candidates  a.bst: dep.bst          -> a.bst and c.bst uncovered
```

`PYTHONPATH=. python docs/audits/data/round-327/by_elimination.py CAPTURE...` over real freedesktop-sdk captures, the names the old rule gave and this one does not:

```text
54c4b504-incremental   whole 0; one log lost, each in turn, 16 of 25
615ab47f-cold          whole 0; one log lost, each in turn, 92 of 107
783dba2b-incremental   whole 0; one log lost, each in turn, 0 of 1
each sandbox in turn made a plugin's: 0 named wrongly, 0 whose owner is not doubted
```

`docs/audits/data/round-310/who_owns_it.py` agrees: whole captures name 25 of 25 and 107 of 107 as before; with one log lost 526 to 510 of 575 and 10826 to 10734 of 11021, wrongly 0
in each. With one log lost the elements doubted rise from a median of 2 to 7, and of 0 to 6. The old rule was right in all 108; the price is those names in a capture that lost a log.

4 mutations, each red over a green baseline: the one left is named; it is called unmatched; only unsettled elements are doubted; one alone with a whole log is named.

Deviation: `test_overlapping_sandboxes_resolve_by_their_commands.py` and `test_an_element_that_may_own_a_nameless_sandbox_is_not_judged.py` held the old rule and hold this one now.
