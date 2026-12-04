# UX-1660: `tools-native_trace.md` says the hook flushes opened paths once at exit, and `UX-1550` writes them before each exec

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** architecture review 44, 2026-12-04 | **Serves:** a reader deciding what `--trace-opens` can lose on a process that execs | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard reads the sentence

## Motivation

A later row's change that the sentence under an earlier row (`UX-46`, `UX-57`) does not restate. `UX-1550` found
that a process which opens files and then execs lost every open it had made, because the hook wrote them only in its
destructor, and moved the write ahead of each `exec*`.

```text
$ grep -n "once at exit" docs/design/areas/tools-native_trace.md | cut -c1-150
14:4. **Opened file paths** (`UX-46`, opt-in via `--trace-opens`) — `open`/`openat` interposition, deduplicated in-process and flushed once at exit, and re-flushed rather than ...
$ grep -n "write_opens_before_exec" tools/native_trace/hook.c
988:static void write_opens_before_exec(void) {
1019:    write_opens_before_exec();
1025:    write_opens_before_exec();
$ git grep -n "execve\|execv\b\|fexecve\|execveat" -- docs/design/areas/tools-native_trace.md | wc -l
0
```

The hook now wraps `execve`, `execv`, `execvp`, `execvpe`, `fexecve` and `execveat`; a process that execs writes the opens
so far first and empties its window, so its image's opens and the next image's are two sets (the failed-exec case writes none
twice). The chapter's "once at exit" reads as one flush per process, which is what a reader sizing the opens table or
reading a process's `opens` row against its `START` and `END` would assume.

## Decomposition

surfaces: `docs/design/areas/tools-native_trace.md:14`
guards: `tests/unit/test_an_open_made_before_an_exec_is_recorded.py` holds the behaviour, not the sentence
gap: none
track: bounded

## Required Fix

The sentence says when the window is written (at exit, when it fills, and before an exec), derived from
`hook.c`'s call sites of `flush_open_window`, and names `UX-1550`.

## Out of Scope

The hook's exec wrappers' own design; `--trace-opens`'s other limits.

## Acceptance Test

A guard reads the call sites of `flush_open_window` in `hook.c` and requires the chapter's sentence to name each
occasion; a fourth write site added without the sentence reddens it.

## Outcome
