# UX-1564: a trace record can claim argv=whole over a missing command

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1554` | **Found by:** breaker on #365's breaker-fix commit b30593ad1, 2026-12-03 (F3, F4) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The hook's record head can be cut short, and two paths then label the record `argv=whole` with no command behind
it. The reader takes that label at its word.

- **Truncated head (F3).** For element names of 8191-8194 bytes the head still ends `argv=whole cmd` (or
  `argv=whole `), so the framing reads `whole` and `cmd` is empty, which violates the head's own "never claims
  whole" rule. Measured with `brk185d/sweep.py 8080 8125` (`/mnt/project-files/round-184-breaker/brk185d/`),
  parsed by `tracer._parse_event_head`: n=8112..8115 gives framing `whole`, cmd `''`; n=8116 and up gives
  `argv=whol`, framing None. With `/proc` hidden (`unshare -rm`, tmpfs on `/proc`), n=8112..8115 still reads
  `argv=whole` though argv was unreadable. Cause: the else branch at `tools/native_trace/hook.c:796-800`
  (`line[8190]='\n'` over whatever the head held); pre-existing, adjacent to the boundary `UX-1554` moved.
- **Short write (F4).** On a full disk the hook's single `write` is short. `hook.c:803` discards the result
  (`(void)written`), so the file is an 8192-byte record with no newline and a cut tail
  `...argv=whole cmd=/bin/sh -c : make -j1`. Reproduced with `unshare -rm sh brk185d/enospc2.sh $PWD`
  (tmpfs size=8k, prefill so the room ends inside `-j16`): ends-newline False; `parse_trace_log` returns
  `[('START', '/bin/sh -c : make -j1')]`; `jobs_word` gives `1` where the true argv says `-j16`.

Held, from the same run: hook framing at 8176-8190 bytes is cut into the room left, never NUL, always one newline;
the unread path (+2 bytes) fits (max index 8191).

## Decomposition

surfaces: the head writer's else branch (`tools/native_trace/hook.c:796-800`); the record write (`hook.c:803`);
`parse_trace_log` and `tracer._parse_event_head` in the reader
guards: none named in `breaker-fix.md`; the Acceptance Test names one to write
gap: no test for a head of 8112 bytes or more, and none for a short write
track: judgement (what a short write should leave on disk: a retry, a truncation marker, or a record the reader
refuses; and what the reader does with a `whole` label that has no command)

## Required Fix

A record never claims `argv=whole` without the command after it: a head cut short is labelled as cut or unread, and
a short write is either completed or leaves a record the reader rejects as incomplete, not one it reads as a whole
argv with a wrong command.

## Out of Scope

The argument-width spellings (`UX-1563`); POSIXLY_CORRECT and FIFO trace logs (not tried by the breaker).

## Acceptance Test

A head at n=8112..8115 (sweep) and an ENOSPC short write (`enospc2.sh`) each read as cut or unread, never
`argv=whole` with an empty or wrong `cmd`; `parse_trace_log` on the 8192-byte file returns no START with the
truncated command. Mutation: the `(void)written` discard restored, or the else branch's `argv=whole` label restored
(red).

## Outcome
