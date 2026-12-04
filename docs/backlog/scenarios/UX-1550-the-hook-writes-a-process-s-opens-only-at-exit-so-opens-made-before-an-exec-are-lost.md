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

## Outcome (round 186, 2026-12-04)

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
OPENS headers: ['OPENS pid=22421 element=w.bst inv=none', 'OPENS pid=22421 element=w.bst inv=none']
fifo recorded: True | paths: ['dash', 'jobserver.fifo', 'true']
$ python3 -m pytest -q tests/unit/test_an_open_made_before_an_exec_is_recorded.py
11 passed in 0.56s
$ python3 -m pytest -n 2 -q <dev_touching.py --base de310628e --list: 52 files> <the guard>
2961 passed, 30 skipped in 96.59s
```

The guard also runs a C wrapper through each of the nine calls and a
vfork child that `execl`s, so each call is held without a shell between.

### Verifier hold (opus, haiku), answered

Four mutations passed all 11 tests (B4-B7 below). Each family case now first execs a missing path (errno kept,
printed), then the canary with `one`, `two words` and, for the five envp calls, `BGA_CANARY=envp`; the canary
prints both; the fifo appears in exactly one block. One pid now writes a `part=0` block per image, and the
reader's per-pid max of `relative`/`dirfd`/`dropped` read the wrapper's and the canary's relative opens as 1:
`OpensReader._header` adds a pid's totals across images (a `part` not above the pid's last starts one), and
`test_the_opens_pass_holds_paths_as_ids.py`'s reference reader models the same (its fuzz case went red, 1).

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

Each reverted: 11 passed.

### Breaker (round 188), answered

The reader summed any `part` that did not advance: a fork child exiting without exec rewrites its parent's
window under the parent's pid. Each image now writes `img=` (AT_RANDOM's first 8 bytes: new per execve, a fork
child's its parent's); the reader takes a (pid, img)'s max and adds a pid's imgs, a log without `img` read as max.
A failed exec emptied the window, so count-only opens after it (a dirfd's, a dropped path) were never written:
a record now goes out when a counter moved too. `read_opens.py` (brk188), head `7630e1642` → this commit:

```text
fork_scale.sh (bash, 2 relative, 50 $(echo))   relative 104 -> 2      fork_dup.sh bash   6 -> 2
failexec.sh, then exit / then exec             dirfd 0, dropped 0 -> dirfd 3, dropped 1 (base's)
nspid.sh (one pid, two namespaces)             4 (breaker) -> 2       exec_chain.sh dash 3: 6, 2 per image
```

| # | mutation | reddened |
|---|---|---|
| D1 | the reader keys every image `None` (img dropped) | nine family cases (relative 1, not 2), the fuzz case: 10 |
| D2 | each block its own image (sum, no dedup) | `fork_childs_copy`, `two_namespaces`, `family[fexecve]`, fuzz: 4 |
| D3 | `write_open_record` back to `g_open_unique == 0` | `only_counts[exit, exec]`: 2 |
| D4 | the exec flush back to `g_open_unique != 0` | `only_counts[exec]`: 1 |
| D5 | `g_img` never read from AT_RANDOM | nine family cases: 9 |

### Deviation from the Required Fix

None. A fork child's own opens between fork and exec (a shell's `cmd < file`) stay unwritten, as before: the
child is not the arena's owner, and attributing them needs a per-child arena reset this row did not take.
