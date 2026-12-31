# UX-4664: a trial can only make an element instant

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4653 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_trial_is_bgas_own_answer.py`
**Raises:** `bga/cli.py` `bga/edge_whatif.py` `bga/schemas.py` `tools/bga_view.py` - the option, one replay with shorter elements and without edges, its keys, and the question over http.

## Motivation

A reader who owns a recipe asks "what if it did no link-time optimization?" or "what if its compiles came from a cache?". `bga whatif --element` answers one other question: what if the whole element took no time. The page would have to scale the element itself, and the build is not its longest chain: four builders set 1 h 42 min of it.

## Decomposition

surfaces: `bga/work_kinds.py` (programs as kinds, the replay's question, its text), `replayed_with` in `bga/edge_whatif.py`, `--left` in `bga/cli.py`, `_LEFT_HINTS` in `bga/schemas.py`; `bga/recipes.py`; `whatif_answer`, `later_payloads` and `export` in `tools/bga_view.py`
inputs: one element, several, none (every one that was read); an element nobody read; no Plane 2 at all, or a refused one; a share that is none; an unknown element or edge; an edge that prunes the element itself; all of the work left
track: judgement

## Required Fix

`bga whatif --left KIND=SHARE`, repeatable, with `--element` and `--drop-edge`. A kind of work is a set of programs. An element is taken to shrink with its CPU, and the run is replayed at its own builders. The server passes the question on and returns the same bytes. `recipes.json` holds what a page of one recipe draws: when each element ran, what beside it, its CPU by kind and the usual share of each kind.

## Out of Scope

The page (`UX-4665`). What the compiler does itself once link-time optimization is off: the answer says that its gain is at most this.

## Acceptance Test

`tests/unit/test_a_trial_is_bgas_own_answer.py`. Mutations: the server drops a kind; a run written again is answered from the one before; an element nobody read is taken as unchanged; the usual share counts elements of no weight.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — `--element` with a share was refused by the parser, and no payload held an element's CPU by kind.

### The gap and the close, measured

`20261230T030915Z`, 131 built elements at four builders, 102.3 min:

| | before | after |
|---|---|---|
| "no link-time optimization in the longest recipe" | no answer; instant instead | 24.5 to 6.2 min, the build 68.7 s shorter |
| the same in every recipe | no answer | 1 h 42 min to 1 h 14 min |
| the replay with nothing changed | 110.1 min, longest first | 102.2 min, in the order the run started them |
| one trial on the page | 1.1 s | 0.7 s the first, 0.13 s after it |

A saved report carries the 200 longest recipes, and none where no program was read: all of 4,002 would add 100 KB to one.

### Mutations verified red and reverted (9)

| # | mutation | reddened |
|---|---|---|
| A1 | the server passes on the first kind alone | `test_the_served_answer_is_the_cli_answer` |
| A2 | the loaded run is kept whatever is written | `test_a_trial_after_the_run_is_written_again_is_a_new_one` |
| A3 | an element nobody read is not refused | `test_an_element_nobody_read_is_refused_and_not_guessed` |
| A4 | the usual share counts every element | `test_a_recipe_says_what_ran_beside_it_and_where_its_cpu_went` |
| A5 | CPU no program reported is spread over the read ones | `test_cpu_no_program_reported_always_stays` |
| A6 | an element with most of its CPU unseen is answered for | the same |
| A7 | the page shows the unseen part as a kind of work | the same |
| A8 | a report that cannot tell its elements apart is read | `test_a_capture_that_cannot_tell_its_elements_apart_answers_nothing` |
| A9 | a need kept at runtime gates nobody | `test_a_need_kept_at_runtime_still_gates_whoever_builds_on_its_needer` |

A5 to A9 came from the review: a kernel count of 10 s with 1 s read made `--left compile=0` an instant element.

### Deviation from the Required Fix

The replay starts ready elements in the order the run did, not longest first as `--drop-edge` alone does: a trial that began 8 min off the build on screen would be read as its effect. Where a dropped edge prunes something, the answer also holds the replay with everything still built, as `UX-3422` asks.
