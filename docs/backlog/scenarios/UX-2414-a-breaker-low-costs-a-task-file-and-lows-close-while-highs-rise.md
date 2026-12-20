# UX-2414: a breaker Low costs a task file, and Lows close while Highs rise

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the workflow review of 2026-12-19 and its advisor pass (Ruslan's thread "Review agentic workflow cost and speed"; doc https://claude.ai/artifact/4Tzjvg2kazhEvMBWofGuou) | **Serves:** the backlog overviews and the architect, who read every open row | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_a_breaker_low_is_one_line_until_seen_twice.py; test_open_lows_are_parked_out_of_the_overview.py; test_an_areas_open_highs_are_taken_before_its_lows.py

## Motivation

From `33722626` to `df15114ab` (2026-12-06 to 2026-12-19) 193 rows were filed and 113 closed; open went from 140 to 220.
Rows whose `Found by` names the breaker: 73 filed (7 High, 21 Medium, 45 Low), 47 still open; 95 of the 220 open rows
are breaker-found and 112 are Low. Open Highs rose from 17 to 23 while 35 Lows were closed (the advisor's reading), and
24 of the 140 rows open at the start were closed. Five backlog overviews were written in the window.

## Decomposition

surfaces: `.claude/agents/breaker.md`, the round document's shape, `docs/contributing/rules.md`, `tools/dev_close_task.py` (a parked state or view)
guards: a breaker report with a Low; a round plan that schedules a Low while a High in the same area is open
gap: every severity gets the same five-section file, and nothing orders the drain
track: judgement

## Required Fix

1. A breaker's Low is one line in the round document, promoted to a row on a second sighting.
2. The open Lows are parked out of the overviews' default reading.
3. A lane's plan takes an area's open Highs before its Lows, or says why not.

## Decision

Route:     (1) A breaker Low is the line `- low · `path` · <fault class> · <what breaks> · `<input>`` under `## Breaker Lows` in the round document; its key, derived not written, is `sha1("path · class")[:7]` via `dev_bookkeeping.derive_key`, the class from breaker.md's closed list of seven. A key seen in two round documents needs a task file whose `**Low:** `path` · class` header derives it, and a breaker-found Low task file needs that second sighting. (2) `dev_close_task.py --open` prints the open index, High and Medium only, ending "N Lows parked, by area; `--open --lows` lists them"; the orient skill makes it the overview's default reading. No new glyph. (3) `outranked(ids)` maps each Low to the open 🔴/🟡 Highs of its `**Area:**` outside the batch: `--open UX-a UX-b …` exits 1 naming them at plan time; `--move` refuses an outranked Low without `--over-high <why>`, which is written into the closed row.
Rejected:  `docs/backlog/bookkeeping.md` lines (UX-994 cap, SWEEP_LIMIT=3 would drop an unseen defect); key on file + invariant (free text, fails open); a parked glyph (ripples through STATUS_WORDS, both glyph checks, `--counts`); a `## Parked` README table (placement committed beside a priority, UX-996); a guard over closed round documents (later Highs would red old documents).
Files:     .claude/agents/breaker.md, tools/dev_breaker_due.py, tools/_close_task_checks.py, tools/dev_close_task.py, docs/contributing/rules.md, .claude/skills/orient/SKILL.md, three guards below
Size:      about 140 lines of code, 150 of tests
Guard:     test_a_breaker_low_is_one_line_until_seen_twice.py; test_open_lows_are_parked_out_of_the_overview.py; test_an_areas_open_highs_are_taken_before_its_lows.py
Mutation:  sightings threshold `>= 2` to `>= 1`, or drop the first-sighting refusal (guard 1); drop the priority filter in `--open` (guard 2); `outranked()` ignoring Area or status (guard 3)
Class:     optimization: rows filed per breaker pass r228 6 over 4 passes (4 Low), r229 0 over 3, r231 4 over 4 (4 Low); a first-sighting Low files 0 after. Default reading 230 open rows to 113.
Invariant: none
Proof:     none (not systems code)
Split:     A part (1); B parts (2)+(3); overlap one CHECKS line and rules.md. Each bounded, `sonnet` at `high`.
Question:  Area granularity — `tools` holds 23 of 26 open Highs and 87 of 117 Lows, so nearly every tools Low needs `--over-high`. Session's call: keep Area (mechanical, `area_problems()` validates it); the reason line is the "or says why not" the row asks for.

## Out of Scope

The breaker's High and Medium rows; its pass budget (`UX-1905`); closing the parked Lows.

## Acceptance Test

A breaker report carrying one High and two Lows yields one task file and two lines; a plan scheduling a Low over an
open High in its area reds; the count of rows filed per breaker pass is pasted for the round before and after.

## Outcome

(1) A breaker Low is `- low · `path` · class · what breaks · `input`` under `## Breaker Lows` in the round
document, keyed `sha1("normpath · class")[:7]`; a key in two round documents needs a task file with its `**Low:**`
header, and a breaker Low task file from `UX-2470` on needs that second sighting (`low_problems()` in `--check`).
(2) `dev_close_task.py --open` shows High and Medium and parks the Lows behind one line; the orient skill names it as
the overview's default reading. (3) `outranked()` refuses an area's Low while its open 🔴/🟡 Highs wait: `--open
<ids>` exits 1 at plan time (named in the decompose skill), `--move` refuses without `--over-high <why>`, which lands
in the closed row; a Low from `UX-2470` on must name its `**Area:**`.

### The gap and the close, measured (container, real tree)

| reading | before | after |
|---|---|---|
| rows filed per breaker pass | r228 6 over 4 passes (4 Low), r229 0 over 3, r231 4 over 4 (4 Low) | a first-sighting Low files 0; a report with one High and two Lows files one task file (`test_a_report_with_one_high_and_two_lows_files_only_the_high`) |
| default reading | 230 open rows (`--index`) | 113 (`--open`): `117 Lows parked, by area: tools 87, unassigned 21, bga 6, tests 2, bga/viewer 1` |
| an outranked Low closed without a reason | allowed | rc 2, tree checksum unchanged (verifier) |

### Mutations verified red and reverted

| # | mutation | reddened |
|---|---|---|
| M1 | `SIGHTINGS_FOR_A_ROW` 2 to 1 | 6 |
| M2 | first-sighting refusal dropped | 1 |
| M3 | `--open` priority filter dropped | 2 |
| M4 | `outranked()` ignores Area / status | 6 / 3 |
| M5 | `--move` refusal removed / reason not written | 1 / 1 |
| M6 | the path not normalised (verifier) | 1 |
| M7 | the heading matched case-sensitively | 7 |
| M8 | only `- low` checked for the form | 1 |
| M9 | a new arealess Low accepted | 1 |

### Deviation from the Required Fix

The rule folds into two existing rules-card rows (the card is at its 80-line cap). Area is the ordering key: `tools`
holds 23 of 26 open Highs and 87 of 117 Lows, so a tools Low needs `--over-high` until those drain, which is the
"or says why not". The 21 arealess Lows filed before `UX-2470` are not outranked. The after count per breaker pass
is read at the next round with a breaker.
