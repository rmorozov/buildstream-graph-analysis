# UX-3220: `analyze` ranks a 7 s element first where `correlate` holds an 18 s restructuring

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On examples/06 with both planes, `analyze` (and `snapshot`) end in `core.bst is the first thing to fix, worth 7.0 s`
and their `Next:` block leads with core. `correlate` on the same run says `Replaying this run with those edges removed
... finishes in 10.0 s against 28.0 s: 18.0 s`. The larger saving is in a command the analyze output never names, so a
reader who stops at the report fixes the smaller thing first (walk stall, steps 6-8).

## Decomposition

surfaces: the analyze report's key findings and `compute_next_steps` in `bga/findings.py`
inputs: a two-plane run with a never-read restructuring; a run without Plane 2; a run with no restructuring
journey: R1 reads the report and fixes the first thing it names
gap: the restructuring's saving is only in `correlate`

## Required Fix

Where Plane 2 is present and `correlate`'s restructuring projects a larger saving than the first action, the report names it with its saving, or its `Next:` block leads with `correlate`.

## Decision

Files: bga/cli.py, bga/findings.py, docs/guides/cli.md, tests/unit/test_analyze_leads_with_the_larger_restructuring.py
Guard: `tests/unit/test_analyze_leads_with_the_larger_restructuring.py`
Mutation: drop the step; invert the comparison
Model: sonnet, high

- **Cause:** confirmed. `compute_next_steps` never sees the restructuring. `report/json.py:545` already publishes it for the page, but the text path never computes it.
- **Route:** `_attach_restructuring(analyzer, result)` in `bga/cli.py`, after `_attach_plane2_capacity`. It runs only for a whole report (`section is None`) with a reliable Plane 2 report, and calls the existing `find_restructuring_findings`.
  - When `[0]`'s saving exceeds the first action's worth (`saving_us` or `replayed_delta_us`, else 0) and is at least `_REALIZABLE_SAVING_SHARE` of the build, `Next:` leads with id `check-the-never-read-edges`, argv `bga correlate RUN [passed plane2]`:
  - `18 build edges along the critical path were never read during this build. Without them a replay finishes in 10.0 s against 28.0 s, 18.0 s less: more than fixing core.bst, 7.0 s. Correlate names them.`
  - Drop the final comparison when no element leads.
- **When it leads:** omit `look-inside-the-element`, whose command is the same, and say `core.bst is the first element to fix`. Everywhere else the text is unchanged.
- **Cost:** two replays per edge group, with no new Plane 2 read. It took 0.9 ms on the walk run. The replay pair alone took 0.08 s at 2,200 tasks and 1.0 s at 22,000 (synthetic copies of the walk run). The JSON path already pays it. Put these figures in cli.md.
- **Not changed:** the Key Findings line "Start with core.bst". A new finding id would need severity, placement and page work.
- **Files:** `bga/cli.py`, `bga/findings.py`, `docs/guides/cli.md`. Use a helper, not more lines in `compute_next_steps`. Size ~45.
- **Schema:** no new key in `analyze`, but a new step id; check whether ids are enumerated in the schema or `sections.js`.
- **Guard:** `tests/unit/test_analyze_leads_with_the_larger_restructuring.py`. Fixture with `--plane2`: first step is correlate and holds the recomputed saving (24.1 s). Without Plane 2, output is byte-identical to before. With a smaller planted saving, core leads.
- **Mutations:** drop the step; invert the comparison.
- **Will need a look:** `test_the_journey_has_an_answer_key.py:526` pins "core.bst is the first thing to fix"; also any committed `next_steps` in fixtures.

## Out of Scope

Changing how the restructuring is computed (UX-3222).

## Acceptance Test

On the macro_micro fixture with Plane 2, the analyze text names the restructuring's saving or a `correlate` step before core; without Plane 2 the output is unchanged. Dropping the new line reddens it.
