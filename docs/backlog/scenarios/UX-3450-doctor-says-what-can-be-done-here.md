# UX-3450: `bga doctor` says what can be done here

**Priority:** Medium | **Status:** ⚪ Not Started | **Found by:** a field report on 2026-12-24, and the documentation walk that followed it | **Serves:** R1, R2, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_doctor_says_what_can_be_done_here.py`

## Motivation

On a machine without `bst`, `bga doctor` prints `FAIL`, exits 1 and says nothing about reading a finished capture,
which works there. With a capture beside it, it does not say what that capture can answer, or which switch was off
when it was taken.

## Decomposition

surfaces: `bga doctor` text and `--format json`; its help; `bga --help`; `docs/guides/cli.md`; `README.md`
inputs: no project; a project with no capture, or only an unfinished one; another project's; one recorded with
`--no-inject`; a store that cannot be listed; a capture with each recording missing or each switch off; `--jobserver`
journey: a reader with a capture and no BuildStream asks what works
gap: the checks answer only whether a capture can be taken

## Required Fix

Above the checks: whether a capture can be read, whether one can be taken and what blocks it, and for the newest
finished capture each question it cannot answer, why, and what would. A later unfinished one is named; switches that
were not recorded are unknown. The same under `can` in the JSON. Decided from file names, `capture-context.txt` and one
byte of the raw log, so its cost does not grow with the capture.

## Out of Scope

The checks, their statuses and the exit code: 1 still means that a capture cannot be taken here.

## Acceptance Test

One case per recording removed and per switch off, each against a whole capture as its control; the printed command for
a missing report makes the report, and every printed snapshot command parses with a build in it.
Mutations: "read" fixed to yes; a gap dropped; `@last` for another project's capture.
