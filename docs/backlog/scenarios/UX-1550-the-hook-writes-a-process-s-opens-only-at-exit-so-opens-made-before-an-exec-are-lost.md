# UX-1550: the hook writes a process's opens only at exit, so opens made before an exec are lost

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1522` | **Found by:** the round-184 `UX-1522` track | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_open_made_before_an_exec_is_recorded.py`

## Motivation

The `LD_PRELOAD` hook writes a process's opens when the process exits. A wrapper that opens the fifo and then `exec`s
clang replaces the image before the exit write, so its opens stay invisible. The round-184 `UX-1522` track recorded the
hook dropping opens made before `exec` (commit `90d828670`, "written only at exit"). The hook-based clang canary
therefore cannot see a wrapper's own open.

## Decomposition

surfaces: the hook's write path in `tools/` (the `LD_PRELOAD` hook)
guards: an open made before an `exec` is recorded
gap: the write happens at exit only
track: judgement

## Required Fix

Write the process's opens before an `exec` as well as at exit.

## Out of Scope

Other hook writes; the ptrace spine.

## Acceptance Test

A wrapper that opens the fifo then execs a clang canary records the open. Mutation: drop the write before `exec`, and the
open is absent (red).

## Decision

The session, lane 4, 2026-12-04.

```text
Route:     interpose execve, execv, execvp, execvpe, execl, execlp, execle, fexecve, execveat (glibc's own
           family calls __execve, never the PLT); each resolves its real one with dlsym(RTLD_NEXT) and, before
           calling it, writes the pending opens with flush_open_window - the destructor's record, one writev,
           the window emptied and `part` advanced, so a failed exec writes none twice; no END before exec
Owner:     a process whose getpid() is not the hook's cached g_pid (a vfork child sharing the arena, a fork
           child holding a copy) writes nothing: the hook already leaves a fork child's inherited arena to the
           parent's destructor (g_pid is set once, in the constructor)
Files:     tools/native_trace/hook.c; tests/unit/test_an_open_made_before_an_exec_is_recorded.py;
           the OPENS reader (tools/bst_native_build_tracer.py, verifier hold)
Mutation:  the pre-exec write dropped; the owner check dropped (vfork case)
```

## Outcome (round 188, 2026-12-04)

**Premise:** held — a wrapper's open before `exec` is absent at `096c0fd03`.

### The gap, measured

`WT=<worktree> python3 execrepro.py HOOK` (scratchpad: `sh -c 'exec 3<>"$FIFO"; exec "$D/clang" -c x.c'`,
`BST_TRACE_OPENS=1`, the log read by `parse_open_records`), the hook built from `096c0fd03`:

```text
OPENS headers: ['OPENS pid=22416 element=w.bst inv=none']
fifo recorded: False | paths: ['true']
```

The shell's own image (`dash`) is lost the same way: only the canary's destructor ever wrote.

### After

```text
fifo recorded: True | paths: ['dash', 'jobserver.fifo', 'true']     (two OPENS blocks, pid 22421)
$ python3 -m pytest -n 2 -q <dev_touching.py --base de310628e --list: 52 files> <the guard>
2961 passed, 30 skipped in 96.59s
```

The guard runs a C wrapper through each of the nine calls and a vfork child that `execl`s. Verifier hold (opus,
haiku): B4-B7 passed all 11 tests; each family case now first execs a missing path (errno kept), then the canary
with `one`, `two words` and, for envp calls, `BGA_CANARY=envp`. One pid writes a block per image, so the reader
adds a pid's totals across images; the fuzz reference in `test_the_opens_pass_holds_paths_as_ids.py` models it.

### Mutations verified red and reverted (8; scratchpad `matrix.py`, the guard alone)

| # | mutation | reddened |
|---|---|---|
| B1 | `write_opens_before_exec`'s `flush_open_window();` removed | the shell wrapper and nine family cases, 10 |
| B2 | the owner check `&& getpid() == g_pid` removed | `vfork_child_writes_nothing`, 1 |
| B3 | `execl` renamed out of the interposed set | `family[execl]`, 1 (glibc's execl reaches `__execve`) |
| B4 | `LIST_ARGV`'s `argv[i] = va_arg(ap, char *)` → `argv[i] = NULL` | `family[execl, execlp, execle]`, 3 |
| B5 | `execle` passes `environ` for its envp | `family[execle]`, 1 |
| B6 | `flush_open_window()` → `write_open_record()` (window not emptied) | the nine family cases (fifo twice), 9 |
| B7 | `errno = 0` after the real `execve` fails | `family[execve, execle]`, 2 |
| B8 | the reader's `if part <= parts.get(pid, -1):` → `if False:` | the nine family cases (relative 1, not 2), 9 |

### Breaker (round 188), answered

Pass 1: each image writes `img=`; the reader maxes a (pid, img) and adds a pid's imgs, a log without `img` read
as max; a record goes out when only a counter moved. `read_opens.py` (brk188): fork_scale relative 104 -> 2,
fork_dup 6 -> 2, failexec dirfd 0, dropped 0 -> 3, 1, nspid 4 -> 2. D1 img dropped (10 red), D2 no dedup (4),
D3/D4 count-only record (2, 1), D5 `g_img` unset (9).

Pass 2: `img` came from AT_RANDOM, the stack canary's source; it is now `getrandom(GRND_NONBLOCK)`, else clock,
pid and a stack address. A `pthread_atfork` child handler empties the window and counters and takes a fresh
`img` (the hash set kept: 256 KiB a fork; `g_pid` kept, `UX-1620`). The record snapshots its counters before
`snprintf`. The reader moves a pid's total by an image's growth. Scratchpad `p2/`, `d31d117e6` → this commit:

```text
canary.sh   canary=2558b40dbb422c00 img=2558b40dbb422c49 -> canary 45ad26fa1f8e1300, img 883acfba24474c1d
forkmax.sh  C dirfd 4 -> 6 (3 + 3)    bash subshell relative 4 -> 5    fork_scale 2 (52 -> 2 blocks), nspid 2
scale.py    50,000 images of one pid read in 82.9 s -> 0.13 s
saidrace.sh (gdb holds A between snprintf and said; B's dirfd open lands): before, one block dirfd=0, read 0;
            after, `part=1 relative=1 dirfd=1` follows, read dirfd 1
```

| # | mutation (guard file and fuzz file) | reddened |
|---|---|---|
| E1 | `fresh_img` returns AT_RANDOM's first 8 bytes | `fork_child`, `subshell`, `not_the_stack_canary`: 3 |
| E2 | no `pthread_atfork` | `fork_child`, `subshell`, `two_namespaces`: 3 |
| E3 | the handler keeps the counters | the same three: 3 |
| E4 | the handler does not take `g_owner` | `fork_child`: 1 |
| E5 | the reader re-sums a pid's images per header | `twenty_thousand_images` (30.35 s): 1 |

Each reverted: 24 passed. The said race has no deterministic guard: `saidrace.sh` above is its reading.

### Deviation from the Required Fix

The fix also writes a fork child's own opens between fork and exec (a shell's `cmd < file`), under its parent's
pid (`g_pid` kept: `UX-1620`); a vfork child still writes nothing.
