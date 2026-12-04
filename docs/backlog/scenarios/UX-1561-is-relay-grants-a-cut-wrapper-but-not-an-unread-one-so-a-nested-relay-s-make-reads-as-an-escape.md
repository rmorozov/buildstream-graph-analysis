# UX-1561: is_relay grants a cut wrapper but not an unread one, so a nested relay's make reads as an escape

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1554`, `UX-1560` | **Found by:** breaker on #365 Codex answers, 2026-12-03 (S1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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

## Outcome
