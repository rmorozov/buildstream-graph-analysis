# UX-1790: `jobserver-protocol.md` says every `make -jN` beside a trusted auth is relayed, and three of round 203's `make` rules are in no guide

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 203's review pass, 2026-12-05 | **Serves:** R4, a reader of the `make` wrapper's behaviour in a sandbox | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open; no guard reads the relay row against `bga_run_make`

## Motivation

`docs/design/jobserver-protocol.md:31` (the relay row, `UX-1543`): "a `make` with `-jN` (N > 1) beside a trusted auth
runs as `bga-token relay N -- make <argv without -jN>` ... every old auth and `-j` word dropped". Round 203 changed
three things the row and the guides do not carry:

- `UX-1847`: an option's `-jN` beside an unread `MAKEFLAGS`/`GNUMAKEFLAGS` value (`$`, `\`, `!=`) is kept in make's
  argv and make runs its own pool, not the relay; the stderr notice ends `make keeps its own -jN` (`_common.sh:1450-1451`).
- `UX-1710`: a command-line `GNUMAKEFLAGS` is read as a fold of its own, before `MAKEFLAGS`.
- `UX-1711`: an assignment make expands or runs is left to make and named on stderr (`_common.sh:1453`,
  `bga: make: '<word>' is an assignment make expands or runs: <how>`); `UX-1712`: every scan runs under `LC_ALL=C`.

```text
$ grep -c "GNUMAKEFLAGS\|keeps its own\|expands or runs\|LC_ALL" docs/design/jobserver-protocol.md docs/guides/wrapper-contract.md docs/guides/jobserver.md docs/design/areas/tools-native_trace.md
0 in each (the one hit in jobserver-protocol.md:279 is "keeps its own books")
$ python3 -m pytest -q tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py -k stays_in_the_argv
3 passed in 17.82s          # the behaviour is guarded; the sentence is not
```

`wrapper-contract.md` describes only the environment's `MAKEFLAGS` (`:35`, `:55`, `:65`). The stderr notice is the one
line a person running a captured build sees.

## Decomposition

surfaces: `docs/design/jobserver-protocol.md:31`, `docs/guides/wrapper-contract.md` (the entry-point section)
guards: none
gap: nothing derives the relay row from `bga_run_make`'s branches
track: judgement — which of the four rules a reader of the protocol needs is a choice

## Required Fix

The relay row says when the relay is *not* used (an option's `-jN` beside an unread value) and names the stderr notice
verbatim; `wrapper-contract.md` says a `make` wrapper reads a command-line `GNUMAKEFLAGS` and `MAKEFLAGS` assignments
and leaves an expanding one to make.

## Out of Scope

`UX-1848` (an unread value with no option's `-j` still escapes the pool); the wrapper's code.

## Acceptance Test

`grep -c "keeps its own\|expands or runs" docs/design/jobserver-protocol.md` is at least 2; a guard reads both strings
from `_common.sh` and requires each in the protocol document. Mutation: the notice's wording changed in `_common.sh`
(red).
