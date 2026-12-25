# UX-3392: the recc finding tells a farm user to turn the farm off

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** `UX-3180`'s design, 2026-12-25 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_compile_in_casds_pool_is_flagged.py`

## Motivation

A compile that runs on a farm has no compiler under Plane 2. `bga/recc_findings.py` reads that as a wrong setup and says "Set RECC_CACHE_ONLY and
RECC_CACHE_UPLOAD_LOCAL_BUILD so recc compiles in the sandbox". Under `--jobserver-farm` (`UX-3182`) the compiles are sent away on purpose, and the
advice undoes it.

## Decomposition

surfaces: `bga/recc_findings.py`; what the report knows of the farm (`jobserver_pool.farm`)
inputs: a farm that lent for this element; a farm configured and an element that lent nothing; no farm; whole elements on a farm without the flag
gap: the finding reads the recc counters alone
track: bounded

## Required Fix

For an element whose compiles were lent, the finding says that they ran on the farm and that the element's CPU here lacks them, with no advice. In every
other case it is as today.

## Out of Scope

The CPU a farm spent: Plane 2 cannot see it.

## Acceptance Test

A report with `farm.lent` for the element has no "RECC_CACHE_ONLY" advice and says where the compiles ran; one without a farm is byte-identical to today's.

## Outcome

The gap, on `d5c7d1b1e`: the report of an element with 3 lent compiles, `recc.execute_remote` 3, `jobserver_pool.farm.lent` 3.

```text
before  medium  3 compiles in 1 element ran in buildbox-casd's execution pool, outside the sandbox Plane 2 hooks
                step: Set RECC_CACHE_ONLY and RECC_CACHE_UPLOAD_LOCAL_BUILD so recc compiles in the sandbox, where Plane 2 reads it.
after   info    3 compiles in 1 element ran on the build farm, and the CPU these elements used here lacks them
                why_none: --jobserver-farm sends compiles away on purpose; Plane 2 cannot see a farm's CPU.
```

The report has no count of loans per element. It has the elements built here that lent nothing and the ones built whole on the farm, so an element of
the `recc` block that is neither, in a build with `farm.lent` above 0, is a lent one. Both name elements in full. An element whose
link sent a backend (`UX-3180`) while its own compiles lent nothing left `lent_nothing` and read "ran on the build farm": `farm.seats_alone` names it, only
where a link sent one, and it reads as today.
Beside an element that did not lend, the title, the count and the advice are that one's, and the lent one has its line.

```text
$ python3 -m pytest -q tests/unit/test_a_compile_in_casds_pool_is_flagged.py
29 passed
```

| mutation | failed |
|---|---|
| the lent elements are ignored | 3 |
| `lent_nothing` is not left out; `whole` is not | 3; 2 |
| a farm that lent nothing counts | 2 |
| an element whose compiles were all hits is told so too | 1 |
| the farm's compiles join the advice's count | 1 |
| `evidence.farm` in every finding; a word of the title or the step without a farm | 1; 1 each |
| `seats_alone` is not read; it names an element that lent too | 2; 1 |

**Deviation:** an element that is on the farm without a loan (`make -j1`, recc by its full path) still gets the old advice, as the row asks.
