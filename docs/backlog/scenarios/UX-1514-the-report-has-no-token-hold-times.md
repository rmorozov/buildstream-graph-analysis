# UX-1514: the report has no token hold times per tool and element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Row 17 of the jobserver scenario doc (2026-12-01), shaped for round three and taken by no
round. The ledger has every acquire and release with `element`, `inv` and `pidns`, but the
report publishes no hold time, so a tool that sits on tokens is invisible.

## Decomposition

surfaces: `tools/jobserver/ledger.py`; the report's `jobserver` block
guards: a fixture ledger with known holds
gap: none
track: mechanical

## Required Fix

Per tool and per element: hold p50, p95 and max, and the peak number of concurrent holders,
from acquire/release pairs joined on `(pid, inv, pidns)`.

## Out of Scope

A viewer chapter.

## Acceptance Test

A fixture ledger with three known holds reads back their p50, p95, max and peak. Mutation:
join on bare pid (red on the two-namespace case).

## Decision

Architect, 2026-12-02. Premise correction: a sandbox without coreutils writes `t` as 0 (`_common.sh:77`, `date +%s.%N || echo 0`); those holds are untimed, not zero-length.

```text
Route:     ledger.py summarize_jobserver_holds: pair each acquire with the next release on (pid, inv, pidns) in t
           order, FIFO per key; p50/p95/max seconds and peak concurrent holders per tool and per element;
           leaked/closed ends counted apart (an audit tick, an upper bound); t 0 or absent counted `untimed`;
           report_block adds `jobserver_holds`
Rejected:  dict-overwrite pairing (loses a reused pid's hold); closing at element end; computing in bga/correlate
Files:     tools/jobserver/ledger.py; tests/unit/test_the_report_has_hold_times_per_tool_and_element.py (new);
           tests/unit/test_a_capture_without_the_jobserver_loses_only_its_ledger.py (key set)
Guard:     tests/unit/test_the_report_has_hold_times_per_tool_and_element.py - three known holds, two sharing pid 7 in
           two namespaces, one t 0: p50/p95/max/peak, untimed 1
Mutation:  join on bare pid; overwrite per key; count t 0 as a 0 s hold
Class:     product (R1, R4)
Invariant: none - a reader of a closed file
```

Estimate ~70 production + 90 test lines, sonnet. Runs with UX-1515 as one track after UX-1510 merges.

## Outcome
