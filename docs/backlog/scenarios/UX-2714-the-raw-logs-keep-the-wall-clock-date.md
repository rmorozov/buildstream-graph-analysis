# UX-2714: an anonymized bundle's raw logs keep the real date every other member shifts away

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** lane E's real exports, round 253, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_raw_log_carries_no_real_date.py`, `tests/unit/test_a_real_snapshot_exports_anonymized.py`

## Motivation

`UX-1066` keeps `ts=`, `wall=` and the wrapper's stamp in the raw logs verbatim, a stated deviation. On a real export
`build.log` opens with `bga-clocks start wall=1797967083...`, while `graph.json` and `plane2.json` of the same bundle start
at 2000-01-01. One line therefore dates the capture and gives the shift of every other member.

## Decomposition

surfaces: `bga/log_dates.py` (new), `bga/bundle.py`'s `line` and residue dictionary
input classes: `build.log`, `plane2.log.gz`, `capture-context.txt`
journey: `capture` -> `bundle --anonymize`
guards: no real instant in a decoded export; every delta kept; a day that is left refuses

## Decision

Ruslan, 2026-12-22: the export waits until the date is hidden. Two passes around the tokenizer:

- before it, the instants the capture's own writers put in a line, the wrapper's stamp and clock readings and the hook's
  `ts=` where it is an epoch, shift by the whole seconds the other members took. Two weeks from the start on, they read 2000-01-01.
- after it only numbers, public words and pseudonyms are left, so every number that can be a date reads `2000-01-01`:
  a year of the capture or beside it, an epoch within a year of it, three joined groups in any order, its days as digits.
  A build's own print is replaced, not shifted: a public date, shifted, would give the shift away.

Rejected:  a sentence on the review screen (the date still travels) · a list of date spellings (the first cut; the verifier
found eight more, such as `12-22-2026`) · a pseudonym per date (the timeline needs the deltas)

## Required Fix

Shift the logs' own stamps, hide every other date, and look for the capture's days in the residue scan.

## Out of Scope

The deltas inside a log, which stay exact. The time since boot (`monotonic=`, a small `ts=`), a time of day a build prints
a number with thousands commas,
and the wrapper's local time zone, which the difference between its stamp and `wall=` shows: none gives the date.

## Acceptance Test

No instant of the capture's real date is in a decoded export, and the logs' stamps still line up with `trace.json`.

## Outcome (round 253, 2026-12-22)

Six real captures, BuildStream 2.8.2, exported and searched for `2026`, `1797…` and the month's name:

```text
before   build.log: [wrapper][2026-12-22 19:18:17,298] INFO: bga-clocks start wall=1797967097.298125 monotonic=332.512868
after    build.log: [wrapper][2000-01-01 00:00:00,298] INFO: bga-clocks start wall=946684800.298125 monotonic=332.512868
in all six   no date left; the same findings on both sides; plane2.log.gz's ts= unchanged (a time since boot)
```

| mutation | reddens |
|---|---|
| either pass left out; the shift not set; no wrapper stamp; no clock reading | the three logs against the trace, the line table |
| the window a day, or a year; a stamp past it left | the line table |
| the counter exemption on every line, or on none; the command line too | the line table, the kept lines |
| no worded, joined, paired, compact, epoch or lone-year rule, each alone | the line table |
| a name's four-digit extension kept | the extension test |
| the capture's days not in the scan | a day left in a log refuses |

The first cut listed date spellings and the verifier found eight more; the second exempted `start=` whoever wrote it.
Deviation: a number a build prints loses its value when it reads as the capture's year, `2026 files` becoming `2000 files`.
