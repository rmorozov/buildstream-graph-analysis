# UX-1564: a trace record can claim argv=whole over a missing command

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1554` | **Found by:** breaker on #365's breaker-fix commit b30593ad1, 2026-12-03 (F3, F4) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_record_never_claims_a_whole_argv_it_lacks.py`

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

## Decision

The session, lane 4, 2026-12-04.

```text
Head:      a head past the 8192-byte line cuts the element's name, then the invocation's, to the room left
           and closes with ` argv=cut cmd=\n` (no argv byte kept is a cut argv); rusage and jsauth stay whole
Write:     a short write is not retried (O_APPEND: a retried tail can land after another process's record);
           the hook does nothing on `written < len`, so `(void)written` stays
Reader:    a START/END line without its newline is refused - parse_trace_log (last line of a text not ending
           in "\n"), stream_trace_events over a file handle, read_jobserver_escapes, shard_records' `routed`
Splice:    a cut record followed on its line by another process's record still reads as one: UX-1610,
           its filing and splice measurement handed to the session (a row without a README line reds the
           commit hook, and the README is the session's)
Mutation:  the else branch's `argv=whole` label restored; each reader's newline check removed
```

## Outcome (round 186, 2026-12-04)

**Premise:** held — the cut head and the short write both read as `argv=whole` at `096c0fd03`.

### The gap, measured

`sweep.py LO HI HOOK` (brk185d's, copied to the scratchpad; `/bin/true xyz -j8`, element `e`×n) and
`unshare -rm sh enospc2.sh $S HOOK` (tmpfs size=8k), both against the hook and reader at `096c0fd03`:

```text
8115 8189 - True b' inv=none argv=cut cmd=/' ('cut', '/')
8116 8190 - True b' inv=none argv=whole cmd' ('whole', '')
8119 8190 - True b'eee inv=none argv=whole ' ('whole', '')
8120 8190 - True b'eeee inv=none argv=whole' (None, '')
/proc hidden: 8116 ... inv=none argv=whole cmd   8119 ... inv=none argv=whole
enospc2: bytes 8192 ends-NL False 'gv=whole cmd=/bin/sh -c : make -j1'  jobs_word '1'
parse_trace_log events [('START', '/bin/sh -c : make -j1')]
```

Here the band is n=8116..8119 (the breaker's 8112..8115: the head's pid/ppid/ts widths differ by machine).

### After

```text
8115 8189 - True b' inv=none argv=cut cmd=/' ('cut', '/')
8116 8189 - True b'e inv=none argv=cut cmd=' ('cut', '')
8129 8190 - True b'e inv=none argv=cut cmd=' ('cut', '')
n=9000: [('START', 8117, '', None), ('END', 7971, '', 1019)]      element cut, END's cpu_us kept
/proc hidden: 8110 argv=unread cmd=   8116 argv=cut cmd=   8125 argv=cut cmd=
enospc2 (new reader): parse_trace_log events []
```

The fits band (n=8100..8115) was already right: `cut` with the argv bytes that fit, `unread` with `/proc` hidden.

```text
$ python3 -m pytest -n 2 -q <dev_touching.py --base 096c0fd03 --list: 189 files> <the guard>
13 failed, 5058 passed, 64 skipped in 506.70s
$ python3 -m pytest -n 2 -q <those 13>    (after `git show origin/records:<path>` for the four record files)
13 passed in 17.11s
```

The 13 read the gitignored record files, absent from this worktree. Two fixtures fed `parse_trace_log` a log without its
last newline (`test_spine_record_hygiene.py` `_events`, `test_stream_merge.py` two `LOG`s): 12 red, now ended with
one, as the hook and the spine write them.

### Verifier hold (opus, haiku), answered

`shard_records`' `routed` generator has no `readline`, so `stream_trace_events` took its unterminated last
record: `load_and_summarize` counted it (process_count 1 on the lone 8192-byte record). `routed` now drops it, as
the escape reader does. A head past the line with a 9000-byte `BST_TRACE_INVOCATION` overflowed the 1536-byte
tail and wrote no record; the tail is now composed in the line, the invocation cut after the element:

```text
BST_TRACE_INVOCATION=i*9000 /bin/true    096c0fd03: 2 records, tail `iiii…` (rusage, argv lost)
                                         de310628e: 0 records      now: 2, tail `…nivcsw=0 argv=cut cmd=`
```

### Mutations verified red and reverted (6; scratchpad `matrix.py`, the guard alone)

| # | mutation | reddened (1 failed each) |
|---|---|---|
| A1 | else branch's ` argv=cut cmd=\n` → ` argv=whole cmd=\n` | `head_past_the_line_is_labelled_cut` |
| A2 | `need < sizeof(line)` → `need + strlen(inv) < sizeof(line)` (no record) | `cuts_the_invocation_too` |
| A3 | `parse_trace_log`'s `if lines and not text.endswith("\n")` → `if False` | `short_written_record_is_refused` |
| A4 | `stream_trace_events`' `ended = hasattr(lines, "readline")` → `ended = False` | the same test's file handle |
| A5 | `read_jobserver_escapes`' `or line[-1:] != "\n"` removed | `carries_no_auth` (`{} is None`) |
| A6 | `routed`'s `or line[-1:] != "\n"` removed | `drops_a_cut_final_record_in_every_shard` |

Each reverted: 5 passed. The short write is emulated (the hook's record cut inside `-j16`, alone in the file, so
no earlier line masks A4): the reader sees the bytes enospc2.sh leaves, without a mount namespace in the suite.

### Deviation from the Required Fix

The Acceptance Test's "(void)written restored" mutation does not apply: the hook does not act on a short write.
