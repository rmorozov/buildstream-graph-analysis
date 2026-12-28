# UX-3732: `BGA_RATE`, `BGA_REQUESTED_AT` and `builds_per_day` are named by no help page

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the role audit of 2026-12-26, chosen by the owner | **Serves:** R6 and R8, whose answers depend on them | **Topic:** docs | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_help_answers_each_role.py

## Motivation

```text
$ for c in "" analyze whatif view snapshot; do bga $c --help | grep -cE 'BGA_RATE|BGA_REQUESTED_AT|builds_per_day'; done
0 0 0 0 0
```

Asked for a price, a small model answered that `bga` has no such setting.

## Decomposition

surfaces: `bga/needs.py`, `bga/cli.py`, `bga/tools_dispatch.py`; `cli.md`
gap: the settings are in one table of a 230 KB guide
track: bounded

## Required Fix

`needs.SETTINGS`: a `Set:` line that ends the help of `analyze`, `whatif`, `view`, `snapshot` and `capture run`, with an example each that parses as written.

## Out of Scope

A flag for any of them; the settings that change how `bga` runs rather than what it answers.

## Acceptance Test

Each example is read by the setting's own parser. A wrong unit, key or instant in the text reddens it.

## Outcome (round 322, 2026-12-26)

**Premise:** held. The model that said there was no price setting now writes `BGA_RATE='90 USD/machine-hour' bga analyze @last`, 3 of 3.
`UX-3735` then priced in core-hours, so the help names `builds_per_day` for prices and no longer `BGA_RATE`.
`capture run` printed the lines before its own flags; the verifier found it, and `cli.capture_run_epilog` ends with them now.

| # | mutation | reddened |
|---|---|---|
| M1 | `BGA_RATE` named again | `test_the_help_answers_each_role.py` |
| M2 | a wrong key | `test_the_help_answers_each_role.py` |
| M3 | an instant that does not parse | `test_the_help_answers_each_role.py` |
| M4 | the line left out for a dispatched tool, or printed first, 3 | `test_the_help_answers_each_role.py` |
