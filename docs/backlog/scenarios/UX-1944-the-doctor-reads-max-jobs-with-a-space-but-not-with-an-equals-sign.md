# UX-1944: the doctor reads `--max-jobs 64` but not `--max-jobs=64`

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's brk402 finding 5 on PR #402 head c388a190 (`/mnt/project-files/steward-breaker-2026-12-04/brk402/REPORT.md`, `h.py`); new in round 209 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_doctor_reads_max_jobs_in_both_spellings.py`

## Motivation

`_max_jobs` in the preflight looks for the word `--max-jobs` and takes the next one. `-- bst --max-jobs=64 build
a.bst` on 4 CPUs reads "at max-jobs 4 (the default, host CPUs ...)" and gives no `jobserver-cpus` warn; `--max-jobs 64`
gives it (1/1 each, `preflight()` with a stubbed show). Click accepts both spellings.

## Decomposition

surfaces: `_max_jobs` in `tools/jobserver_preflight.py`
guards: the preflight's summary under both spellings
gap: one spelling of one option
track: bounded

## Required Fix

In `tools/jobserver_preflight.py`, `_max_jobs` reads `--max-jobs=N` as it reads `--max-jobs N`.

## Out of Scope

other bst options' `=` spellings.

## Acceptance Test

`--max-jobs=64` on 4 CPUs: the summary reads max-jobs 64 (the capture's) and `jobserver-cpus` warns. Mutation: the `=` split removed (red).

## Outcome (round 215, 2026-12-11) — 🟢 Done

**Premise:** held — `--max-jobs=64` on 4 CPUs read as the default 4 with no `jobserver-cpus` warn.

### The gap, measured

```text
$ python3 measure.py  # scratch, the guard's scenario; run in a main ca6573be worktree, then on the branch
UX-1944 --max-jobs=64: cpus [] scope 'max-jobs 4 (the default, host CPUs'
UX-1944 --max-jobs 64: cpus ['warn'] scope 'max-jobs 64 (the capture's)'
```

`_max_jobs` looked only for the bare word and took the next token.

### After

```text
UX-1944 --max-jobs=64: cpus ['warn'] scope 'max-jobs 64 (the capture's)'
UX-1944 --max-jobs 64: cpus ['warn'] scope 'max-jobs 64 (the capture's)'
```

Both spellings read 64 and warn. Repeated, the last one wins, as in click.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the `--max-jobs=` branch removed | the `=` and the repeated case, 2 of 3 |

### Deviation from the Required Fix

None.

```text
touching selector (282 files) at ca6573be: 7530 passed, 79 skipped; 13 red only before `dev_records.py fetch`, 100/100 after
```
