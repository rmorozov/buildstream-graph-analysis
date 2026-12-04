# UX-1550: the hook writes a process's opens only at exit, so opens made before an exec are lost

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1522` | **Found by:** the round-184 `UX-1522` track | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

### The gap and the close, measured

`WT=<worktree> python3 execrepro.py HOOK` (scratchpad: `sh -c 'exec 3<>"$FIFO"; exec "$D/clang" -c x.c'`,
`BST_TRACE_OPENS=1`, the log read by `parse_open_records`), the hook built from `096c0fd03`, then this row's:

```text
096c0fd03: fifo recorded: False | paths: ['true']                     (one OPENS block, pid 22416)
this row:  fifo recorded: True | paths: ['dash', 'jobserver.fifo', 'true']     (two OPENS blocks, pid 22421)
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

Pass 2: `img` came from AT_RANDOM, the stack canary's source; it is now `getrandom(GRND_NONBLOCK)`, else the clock
and the pid (both already in the log; two images of one pid collide only on one nanosecond reading, then read as
one). The record snapshots its counters before `snprintf`; the reader moves a pid's total by an image's growth.

Pass 3 found pass 2's `pthread_atfork` child handler unsafe; it is withdrawn, the d31d117e6 fork design kept:

- `daemon()`: the handler emptied the arena but kept the hash set, so the daemon's re-open of A was dropped.
- a library's own atfork child handler runs first: its open recorded, then wiped, its hash kept.
- a fork from a signal handler inside `record_open`: a stale offset, `unique=2` over 6 paths, the child's open lost.
- the same inside `write_open_record`: the parent's counters under the child's new img, read relative=4, not 2.

The fork child's under-count (pass 2 #2: its own opens folded into its parent's by max) and `_Fork`/raw clone are
`UX-1613`. Scratchpad `p2/`, `p3/` (the breaker's scripts; `hook_old` is pass 2's), `d31d117e6` → this commit:

```text
canary.sh    canary=2558b40dbb422c00 img=2558b40dbb422c49 -> canary bba195cb14e74b00, img fa1a7d4a1ce39078
scale.py     50,000 images of one pid read in 82.9 s -> 0.13 s
saidrace.sh  (gdb holds A between snprintf and said; B's dirfd open lands): one block dirfd=0, read 0 ->
             `part=1 relative=1 dirfd=1` follows, read dirfd 1
daemonre.sh  daemon, paths recorded: hook_old B -> A, B (unique=3)
imgleak.sh   getrandom refused: img^pid<<40^ts_ns = 0000000000003da5, no stack address
```

| # | mutation (guard file and fuzz file) | reddened |
|---|---|---|
| F1 | `fresh_img` returns AT_RANDOM's first 8 bytes | `not_the_stack_canary`: 1 |
| F2 | the reader re-sums a pid's images per header | `twenty_thousand_images` (31.45 s): 1 |
| F3 | `pthread_atfork(NULL, NULL, NULL)` in the constructor | `registers_no_fork_handler`: 1 |
| F4 | each block its own image (no dedup) | `fork_childs_copy`, `two_namespaces`, `family[fexecve]`, fuzz: 4 |

Each reverted: 24 passed. The said race has no deterministic guard: `saidrace.sh` above is its reading.

Pass 4 (`77f3c17ff`): a refused getrandom left errno 38/1/11 at main, idle hook (`pass4/errno_repro.sh`); `fresh_img`
restores it, `test_an_idle_hook_leaves_errno_alone.py` 3 passed, `errno = saved` dropped: 3 failed. The census's
interposed list gains the nine exec calls (CI `test (3.12)` on `a44629325`).

### Deviation from the Required Fix

None. A fork child's own opens between fork and exec stay folded into its parent's by max (`UX-1613`).
