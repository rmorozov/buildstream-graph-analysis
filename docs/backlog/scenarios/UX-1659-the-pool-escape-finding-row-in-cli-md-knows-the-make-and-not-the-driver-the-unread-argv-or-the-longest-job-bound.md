# UX-1659: `cli.md`'s `pool-escape` finding row names a make with `-jN` and a CPU-over-wall bound, and `UX-1549`, `UX-1561` and `UX-1566` changed what the finding says

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** architecture review 44, 2026-12-04 | **Serves:** an operator reading the `pool-escape` finding against the guide | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard reads the finding's row in `cli.md`

## Motivation

Review 31's shape: a later row's change that the sentence under an earlier row (`UX-1542`, `UX-1554`) does not
restate. Three closes since review 43 changed the finding's text and its bound, and `cli.md:821` is the one row
that describes it.

```text
$ sed -n 821p docs/guides/cli.md | grep -c "samu\|driver\|longest\|no jobserver client"
0
$ grep -n "_escape_kind\|longest_job_us\|'driver'" bga/findings.py | head -4
2611:    pool = 'width' if _escape_kind(row) == 'driver' else 'pool'
2612:    who = f"`{row['cmd'][:80]}` ({width})"
2613:    if _escape_kind(row) == 'driver':
2630:        f"; no schedule beats its longest single process, {row['longest_job_us'] / 1e6:.2f} s (a multi-threaded "
$ python3 -c "<a jobserver_escapes row with reason 'no jobserver client'> -> bga.findings._pool_escape_finding"
1 element left the jobserver pool to a build driver with no jobserver client running its own width
    e1: `samu -C build` (width unknown), a build driver with no jobserver client running its own width, ... useful width at least 2.00 (CPU over wall) against 4 (children); no schedule beats its longest single process, 3.00 s ..., so more pool tokens save at most 1.00 s (idle tokens unknown)
```

`cli.md:821` says the finding fires for "a process left the jobserver pool for one of its own — under an auth other
than its sandbox root's, or a make with `-jN` beside it" and that its saving bound is "useful width (CPU over wall)
against the width used". After `UX-1549` a client-less driver (`samu`, `samurai`) is a third case with its own title
and step (ninja 1.13 or later, or pin `-j`); after `UX-1561` an escape whose argv the hook could not read names no
make and says so; after `UX-1566` the bound is the wall less the longest job span, and the line prints that span.
`jobserver-protocol.md:216-222` already says all three for the report; the finding's row does not.

## Decomposition

surfaces: `docs/guides/cli.md:821`
guards: none
gap: none
track: bounded

## Required Fix

The row names the three kinds (make, a driver with no jobserver client, an unread argv), the title's per-kind
counts when more than one is present, and the bound as the longest job span rather than CPU over wall, each derived
from `_ESCAPE_WHOLE` and `gain_bound`'s docstring.

## Out of Scope

The protocol page, which is current; the `plane2.json` keys no guide names (`UX-1593`).

## Acceptance Test

A guard reads `_ESCAPE_WHOLE`'s kinds out of `bga/findings.py` and requires each to appear in the row; a fourth
kind added without the row reddens it.

## Outcome
