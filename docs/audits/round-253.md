# Round 253 - a current capture can be shared (UX-2592, UX-2230, UX-2003)

Run on 2026-12-22 on `claude/project-thread-uunvuk`, base main `b3d24cb11`. Ruslan chose lanes E and J from the second
robustness batch; this is lane E, "the result can be shared". Ten product rows close, two are filed open.

```text
closed        UX-2592, UX-2230 (every current value path has a class), UX-2003 (a pseudonym that spells a name is redrawn)
filed+closed  UX-2710 (the scan refused on the export's own words), UX-2711 (the shift left the analyzer's grid),
              UX-2712 (a private plugin kind refused), UX-2716 (a grep pattern's capitals travelled),
              UX-2714 (raw logs kept the date), UX-2717 (a private `CMAKE_*` name travelled), UX-2718 (a version's digits refused)
filed         UX-2713 (the builders sweep breaks ties by name), UX-2715 (class C keeps any string)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

Six real captures on BuildStream 2.8.2 in this container. Before, `bga bundle --anonymize` refused all six on 18 to 30
paths each. Naming every path still exported none: the scan then refused on `null` and `Makefile`, words the export writes
itself. After, all six export, load and analyze to the same findings, and the decoded bundles hold no project, element or
path name.

## The hold

Ruslan held the pull request on 2026-12-22 until the date and the macro names were hidden, so UX-2714 and UX-2717 close here.
UX-2718 came from the real-build test: `"wall_us": 1430` beside `gcc-14.3.0`. The date took three cuts: a list of spellings
let eight through, then an exempt counter name carried an epoch, and only the capture's own records are exempt now.

## The gates

- **Design**: taken by the session in UX-2230's Decision; not a systems lane, so no breaker (`dev_breaker_due.py`: not due).
- **Verifiers**: neither found a name passing a class C or B path. The sonnet one held on a guard that could not fail and
  found UX-2716 and UX-2717; the blind Haiku one on a false sentence in the changelog. Each is fixed or filed.
- **Guard audit**: five proxies of 22. The tracer's own keys, the source kind and the later clean export now have a guard.
- **Mutations**: 26, each red. Two of them first stayed green: the off-grid capture (its fixture's grid was 1 ms) and the
  redraw found in the map.
- **Commits**: the rows share `bga/bundle.py`, so they land in one commit and the answers to the readers in a second.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | all six | HOLD: a guard that could not fail, two false claims, two gaps (fixed) | 433k | 66 | 21.4 m | $2.53 |
| verifier | haiku-5-5 | high | all six | blind HOLD: a false claim, a surviving mutation (fixed) | 171k | 55 | 18.4 m | $0.43 |
| guard-auditor | haiku-5-5 | unknown | all six | five proxies, three gaps (fixed) | 134k | 40 | 7.3 m | $0.21 |
| session | opus-5-6 | unknown | all seven | designed, built, measured, closed | 855k | 168 | 61.4 m | $13.95 |
| verifier | sonnet-5-6 | high | the hold's three | HOLD twice, then no High: eight date spellings, an epoch behind a counter's name (fixed) | 919k | 41 | 43.4 m | $3.05 |
| verifier | haiku-5-5 | high | the hold's three | blind: far epochs against the Decision, two unguarded lines (fixed) | 96k | 26 | 5.3 m | $0.05 |
| guard-auditor | haiku-5-5 | unknown | the hold's three | 1 of 13 guards read a proxy (fixed) | 100k | 15 | 4.4 m | $0.05 |
