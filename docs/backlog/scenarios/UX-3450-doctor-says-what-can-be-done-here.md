# UX-3450: `bga doctor` says what can be done here

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** a field report on 2026-12-24, and the documentation walk that followed it | **Serves:** R1, R2, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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
were not recorded are unknown. The same under `can` in the JSON. Decided from file names, `capture-context.txt` and the
first bytes of the Plane 2 files, so its cost does not grow with the capture.

## Out of Scope

The checks, their statuses and the exit code: 1 still means that a capture cannot be taken here.

## Acceptance Test

One case per recording removed and per switch off, each against a whole capture as its control; the printed command for
a missing report makes the report, and every printed snapshot command parses with a build in it.
Mutations: "read" fixed to yes; a gap dropped; `@last` for another project's capture.

## Outcome

**Premise:** held. On a store with a finished capture and no `bst`, the first line of `bga doctor` was
`[FAIL] bst-present: bst is not on PATH`, and no line named the capture.

**After**, in the store that `bga gen-synthetic --store` plants, on the same machine, above the same checks and exit code:

```text
$ bga doctor
  Read a finished capture: yes. A snapshot, run folder or bundle file needs no bst, project or build.
  Take a capture: not yet, 1 check below failed: bst-present.
  Newest finished capture here: 20260303T091500Z. `bga analyze @last` reads it; it cannot answer:
    - the host's memory and CPU while it built: the host was not sampled
    Its switches were not recorded, so more can be missing.
```

A real BuildStream 2.8.2 capture where no element ran a command, because a cache had them or `--no-inject` was given, holds an
empty raw log and a report beside it, so its file names look whole. The first bytes are read for that, and it says "no process
was recorded: no element ran a command (a cache had them), or `--no-inject` was given", with `--fresh-cache` as the way.

The first verification held this row on ten points: that capture, printed snapshot commands with no build in them,
later unfinished captures, a project given by a directory inside it, commands printed for another project that act on the
shell's, a report command that left an empty file on failure, a store that cannot be listed, the old `run_context.json`,
unrecorded switches read as on, and the wording of the place line. The second held it on one: a repeated build on a warm
cache was told to drop a `--no-inject` it never had. The pull request's
review (Codex) found the printed snapshot commands did not name another project. Each has a case.

### Mutations verified red and reverted (22)

| # | mutation | failed of 24 |
|---|---|---|
| D1, D5 | reading always yes; a run with a file missing offered as readable | 1 each |
| D2, D3 | a switch that was off unread; the missing raw log unsaid | 2 each |
| D4, D14 | `@last`, or no project named, for another project's capture | 1 each |
| D6, D7 | a path with a space unquoted in the report command, in `bga analyze` | 1 each |
| D8, D17 | `plane2.log`, `run_context.json` unknown | 1 each |
| D9, D15 | a snapshot command with no build; a failed report left behind | 1 each |
| D10, D11, D12 | an empty log read as whole; an unfinished capture unsaid; unrecorded switches unsaid | 1 each |
| D13, D16 | a directory inside the project not resolved; an unreadable store raised | 1 each |
| D18, D19 | the report's own zero unread; a damaged log taken for an empty one | 1 each |
| D22 | a snapshot command that does not name another project | 2 |
| D20, D21 | the report remade without its project; an unfinished capture unsaid where it is the only one | 1 each |

### Deviation from the Required Fix

A report remade from the raw log lacks what only the capture knew, such as the census of static programs; the guide says so.
