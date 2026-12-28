# UX-3705: the whole report is the only JSON `analyze` prints, and no help names `--schema`

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the analysis of 2026-12-25, chosen by the owner for the next release | **Serves:** an agent or a script that reads one run | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_output_schemas.py

## Motivation

```text
$ bga analyze tests/fixtures/macro_micro/run --format json | wc -c
135839
$ for c in "" analyze blast correlate; do bga $c --help | grep -c -- --schema; done
0 0 0 0
```

11 elements. On 1,202 elements it is 1.6 MB, of which the headline, findings, floors and next steps are 16 KB. A reader with a bounded context
reads the text, or cuts the document at a place it guessed.

## Decomposition

surfaces: `bga/report/json.py`, `bga/cli.py`, `bga/refusal.py`; the contract in `json-contracts.md`, `cli.md` and the specification's 32
gap: `section` restricts the document to a command's keys, and none restricts it to the conclusions
track: bounded

## Required Fix

`bga analyze --format json-brief`: `analyze/v7` with `section: "brief"`, the header, headline, findings without `copy_text` and the timeline queries, floors, next steps, confidence and
violations: a finding and a step point at the last two.
Each command that answers `--schema` says so beside its `--format`, and `bga --help` once.

## Out of Scope

The other commands' documents; a new contract; what `--format json` prints.

## Acceptance Test

On two fixtures the short document validates against `analyze/v7`, holds those keys and no other, and each value equals the long document's. A refusal
under it is `refusal/v1`. Printing the whole document, or leaving `--schema` out of one help, reddens it.

## Outcome (round 319, 2026-12-25)

**Premise:** held. `section` names what the document holds, as for `graph` or `floors`, so no contract is new.

```text
$ bga analyze tests/fixtures/macro_micro/run --format json | wc -c          135839
$ bga analyze tests/fixtures/macro_micro/run --format json-brief | wc -c     23248
$ for c in "" analyze blast correlate; do bga $c --help | grep -c -- --schema; done     1 1 1 1
```

| # | mutation | reddened |
|---|---|---|
| M1 | the whole document printed | `test_the_short_document_is_the_long_ones_own_values`, 2 |
| M2 | the readers kept | the same, 1 |
| M3 | the floors, the confidence or the violations left out, 3 | the same, 1 to 2 each |
| M4 | no command's `--format` names `--schema`; the top help does not | `test_help_is_short.py`, 1 each |
| M5 | a refusal under it not asked for, 2 | `test_a_refusal_says_what_to_do.py`, 1 each |

The verifier found a finding that says "see 1 violation below" and a step that says to read the violations, over a document without them. `confidence` and
`violations` were added for that, and the Required Fix now names them. `analyze --help` grew to 47 lines, one over its cap in `test_tab_completion.py`.
