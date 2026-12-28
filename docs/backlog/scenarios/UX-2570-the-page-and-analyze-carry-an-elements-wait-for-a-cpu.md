# UX-2570: the page and analyze carry an element's wait for a CPU

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2283 | **Found by:** UX-2283's close, 2026-12-22: the wait is printed by `bga capture report` alone | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_starved_element_is_not_called_idle.py`

## Motivation

UX-2283 measures how long each process was ready to run with no core free, and sums it per element in `plane2.json`
(`cpu_time.per_element.*.runq_us`). `bga/report/json.py` picks `cpu_time`'s fields, so `bga analyze` and the page drop
it. A spinner beside four others on two cores reads `0.33 cores busy` there, which looks like an idle element; the
1.34 s of wait beside its 0.66 s of CPU, which says "starved, run fewer builders", is on neither.

On a 300-element build at 4 builders x 4 jobs on 4 cores (outsider walk round 5, 2026-12-23) the dropped field turns the
verdict over: "88 elements asked for 4 jobs and ran at a median 0.55 cores busy: waiting, not computing", with advice to
start with what cc1plus waits on. The same `plane2.json` holds 2,603 s of waiting for a core beside 979 s of CPU (m117:
195.9 s and 63.4 s in 67 s of wall). Raised to High for it: the advice sends the reader into recipes that are fine.

## Decomposition

surfaces: `bga/report/json.py` and `bga/schemas.py` (the element's fields), `bga/correlate.py` (its cores-busy reading), the page's element card
inputs: a capture without the words, an element with some processes unmeasured, a starved element, a blocked one
journey: the capture journey's per-element CPU; extends `UX-2283`
gap: the page cannot tell a starved element from a blocked one, and the capture measured which it is

## Required Fix

The element's row carries its wait, the CPU of the same processes and how many of its processes were measured, and
its low cores-busy reading says starved or blocked from them. Unmeasured is said, never 0.

## Out of Scope

`off_cpu_ns` summed over processes: a pipeline counts one wait per stage (UX-2283, P3-2).

## Acceptance Test

Two captures of one low cores-busy figure, one starved beside spinners and one asleep, read differently on the page
and in `bga analyze`; a capture from an older hook says the wait was not measured.

## Outcome (round 263, 2026-12-23)

`$R` is `.bga/runs/20261223T062136Z` of the walk's 300-element project (`plane2.json` sha256 `e9af795e990ec8d7`); before is main `d2772dcd3`.

```text
$ bga analyze $R/run --plane2 $R/plane2.json
before   88 elements ... median 0.55 cores busy: waiting, not computing
after    82 elements ... median 0.55 cores busy: waiting for a free core, not idle (36.4 min of wait, 13.1 min of CPU)
          6 elements ... median 0.68 cores busy: waiting, not computing
```

Starved is a wait for a core at least as long as the CPU of the same processes, over at least half of them measured.
`bga correlate`'s advice, the element's fields and the page's card carry the wait.

`python3 -m pytest -q -n0 tests/unit/test_a_starved_element_is_not_called_idle.py` prints `21 passed`; under each mutation:

| mutation | output |
|---|---|
| `core_starved` always false | 2 failed: analyze and correlate |
| the unmeasured count ignored in it | 2 failed: the partly measured element in both |
| the unmeasured line left out | 2 failed: the older hook and the partly measured capture |
| a wide element that waited reads "already compute-bound" (Codex on #474) | 2 failed: 2.0 of 2 and of 8 cores |
| a sampling record without a starved finding hides the measured wait (Codex on #470) | 4 failed: unknown and under the line, alone and beside another element |

One rule, `short_of_cores` (the hook's wait, or CPU samples over their line), decides every line about an element's own
width or `-j1` pin in `analyze`, `correlate` and the pinned list. `test_a_full_host_outranks_every_width_line.py` runs it
over 96 mixes of wait, samples, cores busy, width and pin, and 4 of width and binding slot: `100 passed`.

| mutation of that rule | output |
|---|---|
| the pin speaks before the measured wait | 6 failed |
| samples ignored: low cores, `correlate`'s width, `analyze`'s width, the pinned list | 8, 4, 12, 8 failed |
| "more cores would not shorten it much" beside a measured wait | 24 failed |
| a chain saving called a build saving where slots set the wall: the step, the note, `analyze`'s width | 2, 2, 1 failed |
| the elements samples call contended not counted under "waiting" | 8 failed |

A capture from an older hook keeps the old sentence and says under it how many elements had no such wait measured; the
element's fields are absent rather than 0.
