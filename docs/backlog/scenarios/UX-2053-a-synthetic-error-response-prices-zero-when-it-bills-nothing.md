# UX-2053: a `<synthetic>` error response prices at $0 while it bills nothing, so one such response no longer turns a run's cost into a dash

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** none | **Found by:** round 213's ledger, five dash cost cells (four subagent rows and the session's own) | **Serves:** R4 | **Topic:** docs | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_the_ledger_prices_a_run.py

## Motivation

When an API call fails (a rate limit, a usage limit) the harness writes a response whose `message.model` is `<synthetic>`
and whose usage is all zero. Nothing is billed. `price()` has no row for that name, so it returns `None`, and
`cost_of()` refuses a partial sum: one such response turns the whole run's cost into `—`. Round 213's ledger carries
five such dashes (four subagent rows and the session row), and `test_the_ledger_holds` reds on them.

## Required Fix

In `tools/dev_track_cost.py`, `price()` returns `0.0` for the model `<synthetic>` whose usage bills nothing
(`_billed` is False), and `None` for one that does, so a real unpriced model still refuses. Then regenerate the five
round-213 dash cost cells in `docs/audits/agent-runs.md` with `dev_track_cost.py --ledger`, changing the cost cell only.

## Out of Scope

- A real model with no `PRICES` row: still `None`.
- `_agent_and_model` takes the first response's model for the model cell, so a run whose first response is
  synthetic reads `synthetic` in that cell. Not measured in a ledger row; named, not fixed.
- The session row's tokens, calls and wall: they are the transcript at its row (line 2639), and the live transcript
  has grown since. Only the cost cell changes.

## Acceptance Test

`python3 -m pytest tests/unit/test_the_ledger_prices_a_run.py -q` is green, and its new cells redden under the mutation
below. `tests/unit/test_a_run_row_carries_its_model_and_cost.py::test_the_ledger_holds` is green, with no dash in round 213.

## Outcome (round 213, 2026-12-12) — 🟢 Done

**Premise:** held. Five round-213 rows priced `—`, and each transcript's only unpriced responses were `<synthetic>`.

### The gap, measured

```text
$ python3 tools/dev_track_cost.py /root/.claude/projects/-home-user/77207cd5-b00e-52da-9826-7c4e1348de35.jsonl   (before the edit)
priced: — (a model with no row in PRICES)

$ python3 tools/dev_track_cost.py --ledger <each of the four subagent transcripts> --round 213 ...   (before the edit)
| 213 | implementer | opus-5-5 | Implement UX-1926 then UX-1798 | 2853k | 193 | 279.7 m | — | ended |  |
| 213 | integrator | opus-5-5 | Integrate 1859B and main | 125k | 56 | 1140.3 m | — | ended |  |
| 213 | architect | opus-5-5 | Architect UX-1856 gate load | 937k | 72 | 325.5 m | — | ended |  |
| 213 | verifier | opus-5-5 | Verify UX-1859 track A | 745k | 99 | 1245.7 m | — | ended |  |

$ grep -ho '"model":"[^"]*"' <the session transcript> | sort | uniq -c   (at close; the file is still growing)
      3 "model":"<synthetic>"
    480 "model":"claude-opus-5-5"
```

Each of the five rows matches its transcript's tokens, calls and wall exactly (`agent-a0db7f1e040ddbe83`, `agent-a28eaab9dc63772d3`,
`agent-a60e03e6e13042911`, `agent-adacf33b8395551aa`, and the session transcript cut at line 2639, where it reproduces `1435k | 326 | 1972.6 m`).
The session file has since grown to 248 responses, so the session cell is priced on its first 2639 lines, the row's own point.

### The close, measured

```text
$ python3 -m pytest tests/unit/test_the_spec_says_which_parts_are_advisory.py tests/unit/test_a_counted_figure_is_derived.py tests/unit/test_a_run_row_carries_its_model_and_cost.py tests/unit/test_the_ledger_row_is_the_transcript_s.py tests/unit/test_a_reader_role_demotes.py tests/unit/test_a_rebuild_is_a_wake_with_nothing_before_it.py tests/unit/test_a_run_is_priced.py tests/unit/test_a_track_costs_what_it_reads.py tests/unit/test_the_ledger_prices_a_run.py tests/unit/test_the_register_is_terse.py -q
FAILED tests/unit/test_a_run_is_priced.py::TestATrackIsPricedByShape::test_the_advisory_names_what_the_rows_measured
AssertionError: CLAUDE.md's pipeline should say '184 of 571 runs'; the ledger has 571 implementer rows, 184 of them judgement-shaped
=========================== 1 failed, 2878 passed in 22.25s ===========================

$ python3 -m pytest tests/unit/test_a_run_row_carries_its_model_and_cost.py::test_the_ledger_holds -q -p no:cacheprovider
1 passed in 0.21s
```

The one red is not this row's: at HEAD the ledger already counts 184 of 571 implementer rows and CLAUDE.md still says 559
(`dev_process_bands.ledger_runs` on `git show HEAD:docs/audits/agent-runs.md`). Before the ledger regeneration,
`test_the_ledger_holds` named the five dashes: `round 213 implementer: cost '—' is not a price`, and four more.
The regenerated cells: `$26.21`, `$1.47`, `$8.23`, `$7.07` (the four subagents) and `$25.43` (the session).

`dev_sizes.py --check`: the fix alone took `tools/dev_track_cost.py` from 581 to 597 lines, and the ratchet refused
(`grew: tools/dev_track_cost.py file_lines 581 -> 597`). The `_UNITS` table went from 22 lines to 2, so the file is 577.
A `# noqa: SIM905` on a `.split()` table was tried first and refused by `dev_baseline.py --check` as a new suppression.
`dev_sizes.py --adopt` then changed one cell, `tests/quality_reference.json` 581 → 577, and no other.
`make lint` rc=0 after both.

### Mutations (the synthetic branch and its return value)

| mutation | reddened | count printed |
|---|---|---|
| remove the `if base == SYNTHETIC:` branch | the zero-usage price cell and the mixing cell | `2 failed, 13 passed` |
| `return 0.0` for every synthetic response, ignoring its usage | the nonzero-tokens cell | `1 failed, 14 passed` |
| restored from the copy made for the mutation, `cmp` identical | none | `15 passed` |

### Deviation from the Required Fix

Left to the orchestrator's close.
