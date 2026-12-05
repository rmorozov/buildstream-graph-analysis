# UX-1658: a real capture of a DTLTO link gives the backend post-pass no chain to walk

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1654` | **Found by:** the DTLTO round's breaker pass, 2026-12-04 (`rec2.py`, `t3-dtlto.trc` in the session scratchpad) | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_real_dtlto_capture_credits_its_backends_to_the_link.py`

## Motivation

`UX-1654`'s post-pass credits a backend to its link by walking ppids to an `ld.lld` whose span holds the backend's
start. On a real `LD_PRELOAD` capture of a wrapped DTLTO link (lld and clang 22.1.8) it never fires: the
post-pass on and off read the same (`work_process_count` 9, peak 4, `serial_owners` []). Two records are missing:
`bga-token` is built `-static`, so the hook writes nothing for the distributor and the chain stops at its pid;
and lld `_exit`s, so the link's own record never closes (the pin arm's link reads `work_process_count` 0 too,
before this round). With both records added by hand, the pass changes peak 5 -> 4.

## Decomposition

surfaces: the hook's exit path (`tools/native_trace/`), `bga-token`'s own record, the post-pass in
`tools/bst_native_build_tracer.py`
guards: a real hooked capture of a DTLTO link through the wrapper; the pin arm's link closes; a direct `ld.lld`
with no wrapper; a link killed mid-run
track: judgement — whether `bga-token` writes its own exec record or the post-pass reads its pid from the ledger,
and how the hook sees an `_exit`

## Decision

The session's, 2026-12-05. Neither record is needed from `hook.c` (`PR 380` rewrites it):

- **The distributor**: not a record of its own. DTLTO names each backend's output
  `<module>.<task>.<link pid>.native.o` (LLVM 22 `llvm/lib/LTO/LTO.cpp:2299,2365`, `UID = getProcessId()`), so a walk
  that breaks at an unrecorded pid restarts from the pid the output names, which must be an `ld.lld` of the same
  sandbox and element alive at the backend's start. It also reads any static distributor, and a build with no
  jobserver. The ledger was rejected: a distributor writes a row only when it takes a pool token, and none carries
  a ppid.
- **The link's end**: `bga-token` reaps every child it runs (`run`, `dtlto`, `relay`) and knows the instant and the
  status, so it appends `END ... src=reap exit=<status>` in the hook's line shape. Pairing takes a reap END only for
  a hook record still open and drops it otherwise, never counted unmatched. That also closes a child killed by a
  signal, which no destructor can. A direct `ld.lld` with no `bga-token` parent stays open: that END is the hook's
  (`_exit`), filed as `UX-1860`.

## Required Fix

Give the post-pass both ends of the chain on a real capture: a record for the distributor (or its pid and parent
from the jobserver ledger) and a closed record for an lld that `_exit`s.

## Out of Scope

The synthetic-record behaviour `UX-1654` guards.

## Acceptance Test

A hooked capture of the 12-module fixture through the wrapper's dtlto arm: the link is the serial owner and the
peak is the backend width, not width + 1. Mutation: drop the distributor's record (the pass does nothing, red).

## Outcome

## Outcome (round 204, 2026-12-05) — 🟢 Done

**Premise:** held. On a real hooked capture (pinned lld/clang 22.1.8 and make 4.4.1 at `/nix/store`, this tree's
hook, `make -j4`; `tests/fixtures/dtlto_link/capture.py`) the link record never closes and the 12 backends' ppid is
the static distributor, which wrote nothing.

### The gap, measured

`python3 gap.py <tree>` reads the three recorded arms (`tests/fixtures/dtlto_link/*.trace`) with one-core CPU windows
over the span; on main the `src=reap` lines are dropped, as main's `bga-token` writes none.

```text
== main 973fd4d6, reap lines dropped
dtlto  link open  work_process_count 13  peak 4  serial_owners ['clang', 'clang', 'clang']
pin    link open  work_process_count  0  peak 0  serial_owners ['readlink', 'readlink', 'readlink']
direct link open  work_process_count 12  peak 4  serial_owners ['clang', 'clang', 'clang']
```

The link is not a work process at all, so its serial stretch is owned by backend signatures (dtlto) or by the
wrapper's `readlink` (pin). Peak 4 is the backends alone; with the link closed and the walk still broken it reads 5
(mutation M1 below).

### After

```text
== branch
dtlto  link closed  work_process_count 14  peak 4  serial_owners ['ld.lld', 'clang', 'readlink']
pin    link closed  work_process_count  1  peak 1  serial_owners ['ld.lld', 'readlink', 'readlink']
direct link open  work_process_count 12  peak 4  serial_owners ['clang', 'clang', 'clang']
```

The link is the serial owner and peak is the backend width 4, not 5 (the second `clang` owner is the wrapper's
`clang --version` probe). `direct` is unchanged by design (Decision). The guard: 18 passed after the breaker's answers; the UX-1654 guard 18 passed.

### Mutations verified red and reverted (9)

| # | mutation | reddened |
|---|---|---|
| M1 | the output-name pattern never matches | dtlto peak 5; synthetic static distributor: 2 failed |
| M2 | a reap END never pairs | dtlto, pin, both pairing tests, run/dtlto/relay live: 9 failed |
| M3 | a reap END with nothing open counted unmatched | the shard's counts: 1 failed |
| M4 | `count_unmatched_ends` reads a reap END as unmatched | 2 failed |
| M5 | the named pid need not be an `ld.lld` | a clang under a live link: 1 failed |
| M6 | a named pid with no live record walks its parent | an exited link under a live one: 1 failed |
| M7 | `run` writes no reap | live `_exit` and killed: 2 failed |
| M8 | `dtlto` writes no reap | live killed backend: 1 failed |
| M9 | `relay` writes no reap | live killed make: 1 failed |

M3, M5 and M6 survived the first draft of the guard: load_records hides the counts, and a non-link or an exited
named pid walks to no link anyway; the shard-count assertion and the two `outer` cases were added for them.

### Breaker (one pass, 7 reproduced) and the answers

| # | finding | answer |
|---|---|---|
| F1, F2 | a reap END closed a reused pid's record (killed `sleep`, then `bga-token`'s child got its pid; a race between `waitpid` and the write) | fixed: a reap END closes only a START whose ppid is the reaper; `test_a_reap_end_from_another_parent_closes_nothing` (M10 pairing, M11 counts: red) |
| F4 | empty `BST_TRACE_ELEMENT`/`INVOCATION`: the hook writes `element=`, the token `element=unknown` | fixed: the hook's defaults; live case added (M12 red; `inv` "" vs "none" is an equivalent mutant, both parse as no invocation) |
| F3 | a space in the element or invocation | left: the hook's own lines misparse the same way |
| F5, F6 | a write cut by ENOSPC; an element name near `ROW_MAX` | left: the hook has both; the token adds a writer, not a shape |
| F7 | a non-lld backend naming a live link's pid is credited to it | left: needs an output name no natural capture writes |

### Deviation from the Required Fix

None in substance; the distributor gets no record, its chain is read from the backend's output name (Decision).

