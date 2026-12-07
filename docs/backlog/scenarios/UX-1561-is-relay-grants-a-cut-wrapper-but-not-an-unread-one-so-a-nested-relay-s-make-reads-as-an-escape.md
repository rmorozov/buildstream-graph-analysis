# UX-1561: is_relay grants a cut wrapper but not an unread one, so a nested relay's make reads as an escape

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1554`, `UX-1560` | **Found by:** breaker on #365 Codex answers, 2026-12-03 (S1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_relayed_make_is_no_escape_whatever_its_argv_holds.py`

## Motivation

`is_relay` (`tools/native_trace/pool_escapes.py:189`) treats a `make` wrapper whose START says `argv=cut` as a
relay when a new pipe is below it, but not one whose START says `argv=unread` (`/proc` unmounted): its relay pipe
has no `_relayed` entry and the make on it reads as an escape. The reader is real, the precondition synthetic:
end to end, `/proc` unmounted reaches the serial fallback first (`UX-1560`). Base equal (`cmd=""`).

```text
brk185c/unread_fifo_proc.py (real run, then every START rewritten to `argv=unread cmd=`)
plane2.log escapes 0   unread.log escapes 1 [('', 'unread', None, ['6,7'])]
```

## Decomposition

surfaces: `is_relay` in `pool_escapes.py`
guards: `tests/unit/test_a_relayed_make_is_no_escape_whatever_its_argv_holds.py`
gap: an unread wrapper START
track: judgement (an unread argv names no program: what else says the process is the wrapper)

## Required Fix

A wrapper START whose argv is unread and that has a new pipe below it reads as the cut one does, or the escape row
says the reading is unread rather than naming a make.

## Out of Scope

Making `/proc` readable; `UX-1560`'s fallback.

## Acceptance Test

`unread_fifo_proc.py`'s rewritten log: escapes 0 (or one row whose `argv` says `unread`). Mutation: the unread
grant dropped (red).

## Outcome (round 189, 2026-12-04) — 🟢 Done

**Premise:** held — an escape whose argv is `unread` was printed as a make, and the step said to drop its `-jN`.

### The gap, measured

Breaker 185c's one row, `('', 'unread', None, ['6,7'])`, folded from the rows the guard uses (all-unread), then
beside a `make -j8` element (mixed); the `== <rev>` runs check out that revision's `bga/findings.py` first.

```text
$ PYTHONPATH=tests python3 -c "from bga import findings
from tests.unit.test_a_relayed_make_is_no_escape_whatever_its_argv_holds import _fold
root = (1, 0, 'sh -c make', '3,4@1:1', 'whole')
u = _fold([root, (2, 1, '', '3,4@1:1', 'unread'), (3, 2, '', '6,7', 'unread')])['e.bst']
m = _fold([root, (2, 1, 'make -j8', '3,4@1:1', 'whole')])['e.bst']
for esc in ({'a.bst': u}, {'a.bst': u, 'b.bst': m, 'c.bst': u}):
    [f] = findings._pool_escape_finding({'jobserver_escapes': esc}); print('title:', f['title']); print('step: ', f['step']['text'])"
== 096c0fd03
title: 1 element left the jobserver pool for a make of their own — a.bst at an unknown width
step:  Drop the -jN a.bst's build command or Makefile sets, so its make joins the pool it was handed.
title: 3 elements left the jobserver pool for a make of their own — a.bst at an unknown width
step:  Drop the -jN a.bst's build command or Makefile sets, so its make joins the pool it was handed.
```

Nothing in the log separates bga's nested relay from a real `make -jN` there: both START with `argv=unread cmd=`,
and a nested relay writes no ledger row. The finding named a make the data never read, and counted the unread
elements as makes.

### After

```text
$ (the same command, at this commit)
title: 1 element left the jobserver pool through a process whose argv the hook could not read — a.bst
step:  Rerun a.bst with /proc mounted and file descriptors to spare: the hook could not open /proc/self/cmdline,
       so it cannot say what minted the pool.
title: 3 elements left the jobserver pool: 1 for a make of its own — b.bst at width 8, 2 with argv unread
step:  Drop the -jN b.bst's build command or Makefile sets, so its make joins the pool it was handed.
```

The escape row keeps `argv: unread`; `_escape_line` names no program for it ("a process whose argv the hook
could not read (it may be bga's own relay)"). The title counts the elements with a read argv apart from the unread
ones and takes its name and step from the first read row. The step names both causes `hook.c`'s `frame_argv`
reads as unread: `/proc` unmounted, or no file descriptor left to open `/proc/self/cmdline`.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | `_escape_line`'s unread branch dropped (`if False:`) | 1 of 2: the mixed test's unread detail line |
| A2 | `_pool_escape_finding`'s unread filter dropped (`named = lines`) | 2 of 2 |
| A3 | the mixed split dropped (`unread = 0`) | 2 of 2 |
| A4 | the step names one cause (`/proc mounted` only) | 1 of 2: the all-unread step |
| A5 | `_escape_kind` reads every read, client-reading row as a make (`return 'make'`) | 1 of 1: `python3 setup.py` |

Breaker on the merged head (`953e2d438`, base-equal): a pool started by `python3 setup.py` read "1 element left the
jobserver pool for a make of their own", step "Drop the -jN ... so its make joins the pool". A row is a make only
when its program is `make` or `gmake`; any other reads "to a process that started a pool of its own", its step
naming the program and no `-jN`.

### Deviation from the Required Fix

The Fix's second option (the session's call): `is_relay` is unchanged, and an unread wrapper still reads as an escape.
An element holding both kinds of row is counted in both ("1 element ...: 1 for a make of its own ..., 1 with argv
unread"). A make is named by its program's basename, `make` or `gmake`, as `pool_escapes._MAKES` does: `bga`
does not import `tools`.
