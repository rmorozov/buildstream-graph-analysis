# UX-1660: `tools-native_trace.md` says the hook flushes opened paths once at exit, and `UX-1550` writes them before each exec

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 44, 2026-12-04 | **Serves:** a reader deciding what `--trace-opens` can lose on a process that execs | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_chapter_names_every_occasion_the_hook_writes_opens.py`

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

## Outcome (round 200, 2026-12-05) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
$ grep -c "once at exit" docs/design/areas/tools-native_trace.md        # main 3ca511e7
1
$ grep -n "flush_open_window();\|write_open_record();\|write_opens_before_exec();" tools/native_trace/hook.c | wc -l
10
```

Three write occasions in `hook.c` (the destructor `bst_trace_end`, a full window in `record_open`, and
`write_opens_before_exec` under six exec wrappers); the chapter named one.

### After

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_chapter_names_every_occasion_the_hook_writes_opens.py
2 passed in 0.19s
```

Item 4 names the three occasions and the six wrapped `exec*` calls. The guard reads each call to
`flush_open_window`, `write_open_record` and `write_opens_before_exec` back to its enclosing function.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | the chapter's old "flushed once at exit" sentence | 2 of 2 |
| M2 | a fourth write site: `flush_open_window();` after `g_img = fresh_img();` | 1 of 2 |
| M3 | `execv` dropped from the sentence | 1 of 2 |
| M4 | "before an exec" reworded | 1 of 2 |

### Breaker (round 200)

Reproduced with the hook built here: on main a fork child that opens then execs (`bash -c "/bin/true > F; :"`)
records neither F nor its opens (`write_opens_before_exec` writes only when `getpid() == g_pid`). That is
`UX-1613`'s defect, closed on #384 by a fork child re-owning its window on its first open (`own_window`); this row
states no fork-child behaviour, and when #384 lands, `own_window`'s `flush_open_window()` is a fourth write site
this guard reds on until the sentence names it. A mutant writing `write_open_record()` before an exec (no
emptying, so a failed exec writes twice) passed; a third test now reads that the exec and full-window writes go
through `flush_open_window`. M5 (that mutant) reddens 1 of 3.

### Deviation from the Required Fix

The guard reads `write_open_record` call sites as well: the destructor writes through it, never through
`flush_open_window`.
