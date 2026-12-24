# UX-3220: `analyze` ranks a 7 s element first where `correlate` holds an 18 s restructuring

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_analyze_leads_with_the_larger_restructuring.py`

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

## Outcome

### Gap, measured

At 185e2ed3d, `analyze` on `macro_micro` with Plane 2 opened `Next:` on `core.bst is the first
thing to fix, worth 12.1 s` while `correlate` on the same run holds 24.1 s; no step said so.

### Close, measured

```text
Next:
  18 build edges along the critical path were never read during this build. Without them a replay finishes in 19.1 s against 43.2 s, 24.1 s less: more than fixing core.bst, 12.1 s. Correlate names them. lib-b.bst: holds 9.3% of the critical path …
    bga correlate tests/fixtures/macro_micro/run
  core.bst is the first element to fix, worth 12.1 s: the longest thing on the critical path at 19.1 s, 44.1% of it.
    bga blast core.bst tests/fixtures/macro_micro/run
```

`diff` of the text report against 185e2ed3d: empty with `--no-plane2`; with Plane 2 only these
lines. 16 passed.

### Mutations

| mutation | reddened |
|---|---|
| the step dropped | 3 failed, 13 passed |
| comparison inverted | 11 failed, 5 passed |
| the 5% floor dropped | 1 failed, 15 passed |
| `look-inside-the-element` kept beside it (green until the reason was asserted) | 1 failed, 15 passed |
| `first thing` kept | 1 failed, 15 passed |
| unreliable attribution priced | 1 failed, 15 passed |
| a single section replayed | 1 failed, 15 passed |
| the passed report not passed on | 1 failed, 15 passed |

### Deviation

A second `correlate` step's sentence (`below-granted-width`) joins the leading step, one command
once. `test_the_journey_has_an_answer_key.py` accepts `first element to fix`; it needs `bst` and was
skipped here.

### Held by the verifier, fixed

On a real build "4.0 s less" led over "core.bst is the first element to fix … 10.1 s": the first
action stated no saving and was read as 0. And with two groups of edges `analyze` counted only the
largest. Every figure the block states is now compared, unknown is not 0, and groups are counted
together (`macro_micro`, `unused_candidates` = the `lib-a..f` chain and `core -> app`):

```text
6 build edges along the critical path were never read during this build, in 2 separate groups. Without the 5 edges of the group worth most a replay finishes in 29.2 s against 43.2 s, 14.0 s less: more than fixing core.bst, 12.1 s. Correlate names them. …
```

| mutation | reddened |
|---|---|
| an unknown first saving read as 0 | 1 failed, 27 passed |
| `replayed_delta_us` ignored | 2 failed, 27 passed |
| the path's saving ignored / only the first action compared | 2, 1 failed of 28 |
| the longest element's time dropped / compared over a printed saving | 1, 2 failed of 28 |
| the unused width's saving dropped | 1 failed, 27 passed |
| the smallest group counted / priced | 3, 1 failed of 28 |
| only the largest group counted / groups not said | 3, 3 failed of 28 |
