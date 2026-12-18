# UX-1904: a systems lane is built before its design is attacked, so the breaker finds the design's holes one patch at a time

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the workflow review of 2026-12-06 (Ruslan's thread "Assess jobserver readiness for a real project"; doc https://claude.ai/artifact/Q4aB6HKicQHbaT9PZuoCmu) | **Serves:** every systems lane from the pilot lanes on | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_systems_lane_is_designed_before_it_is_built.py`

## Motivation

The six jobserver lanes since round 197 closed 37 rows and filed 68; 7 more reopened when two
reworks were reverted. The lanes that started from a written design converged: #398's gate
(`/mnt/project-files/below-make-enforcement/design.md`) took four breaker passes finding 3, 1, then 0,
and #380 stopped finding Highs only after the architect's "install, never empty" redesign at pass 5.
The lanes that patched each finding (round 203's wrapper rewrite, #392's classifier) went 4 + 3 passes
and fell back to main's code. 44 of the 64 open code rows UX-1741..1925 came from breaker passes,
30 of them in code the lanes themselves wrote.

## Required Fix

1. The architect's Decision gains `Proof:`: for each "has X left" or "is this mine" question, the one
   state that answers it and who can change it.
2. The breaker gains a design pass: it attacks the Decision before code exists; its list is pasted as
   `## Attacks` and becomes the lane's first guards.
3. `tools/dev_breaker_due.py --design TASK...` exits 1 for a task file whose Decision writes a systems
   path and has no `Proof:` line or no `## Attacks` section. CLAUDE.md's pipeline runs it before any
   implementer of a systems lane.

## Out of Scope

Shaping the three pilot lanes themselves; enforcing `--design` in a hook (a lane runs it by hand first).

## Acceptance Test

`python3 -m pytest -q -p no:xdist tests/unit/test_a_systems_lane_is_designed_before_it_is_built.py tests/unit/test_an_agent_rule_has_a_card_row.py`
in this checkout: green, and each mutation in the Outcome reddens it.

## Outcome

Gap: the lane table and the Found by count in the workflow review (round docs 197-206, the 64 open task files' Found by lines), 2026-12-06.

Close:

```text
$ python3 tools/dev_breaker_due.py --design docs/backlog/scenarios/UX-1860-*.md     # the DTLTO lane's hook row
docs/backlog/scenarios/UX-1860-a-process-that-leaves-by-exit-writes-no-end.md: no ## Decision: nothing says it stays out of systems code
rc=1      (the first draft printed "designed" here: a row with no Decision was read as outside systems code)
```

| mutation | reddened | count |
|---|---|---|
| the `Proof:` check -> `if False` | `test_a_systems_row_with_no_proof_is_refused`, `..._outside_the_decision_...`, `..._continued_files_line_...`, `test_the_command_exits_one_on_a_refusal` | 4 failed |
| the `## Attacks` check -> `if False` | `test_a_systems_row_with_no_attacks_is_refused` | 1 failed |
| the no-Decision refusal -> `if False` | `test_a_row_with_no_decision_is_refused` | 1 failed |
| Codex r4818722818: `Proof:[ \t]*` -> `Proof:\s*` | `test_a_blank_proof_does_not_borrow_the_next_line` | 1 failed |
| reverted | — | 29 passed (both guards) |

Deviation: whether the gate saves passes is read on the pilot lanes; the review proposes "more than three passes with new Highs on the next two designed lanes" as the reading that would show it wrong.
