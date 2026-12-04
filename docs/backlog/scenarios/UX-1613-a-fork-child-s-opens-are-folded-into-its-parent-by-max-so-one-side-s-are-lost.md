# UX-1613: a fork child's opens are folded into its parent by max, so one side's are lost

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1550` | **Found by:** the round 188 breaker (pass 2 F2, pass 3 F1-F5) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A fork child inherits its parent's `g_pid`, `img` and open window, so the child's record and its parent's carry
the same (pid, img). `OpensReader` takes the max of each counter for one (pid, img). That stops a copied window
from counting twice (`UX-1550`), but the opens the child makes itself, before it exits or execs, are lost against
its parent's. Measured at `UX-1550`'s head with `sh forkmax.sh <scratch> <worktree>` (round 188 breaker, pass 2):

```text
C:    dirfd opens made: parent 3, child 3       -> OPENS dirfd=4, dirfd=3 (same img); read dirfd 4, not 6
bash: relative opens made: parent 2, subshell 3 -> OPENS relative=4, relative=2 (same img); read 4, not 5
```

Round 188 pass 2 tried a `pthread_atfork` child handler: it emptied the window and counters and took a fresh
`img`. Pass 3 found it unsafe and it was withdrawn. The breaker's scripts are in
`/mnt/project-files/round-188-breaker/pass3/`. A fix must satisfy the constraints each script measured:

- **keep the hash set consistent with the window** (`daemonre.sh`): the handler emptied the arena but kept the
  hashes, so `daemon()`'s re-open of a path in its parent's unwritten window was dropped. It recorded B only,
  where A and B were opened.
- **survive other libraries' atfork handlers** (`atforkord.sh`): a library's child handler runs before the
  hook's, so its open was recorded and then wiped, with its hash kept.
- **be async-signal-safe when a signal handler forks** (`sigfork.sh`, `sigrec.sh`):
  - inside `record_open`, a stale offset after the reset gave `unique=2` over 6 paths, and the child's open was
    lost;
  - inside `write_open_record`, the child wrote its parent's counters under its new `img`, read relative=4, not 2.
- **not require libpthread on glibc < 2.28**: `pthread_atfork` is not in `libc_nonshared.a` there, and the hook
  links without `-pthread`, so the constructor may fail with a symbol lookup error. Unmeasured, the breaker's
  suspect. `UX-1550`'s `test_the_hook_registers_no_fork_handler` now refuses any `atfork` symbol.
- **cover `_Fork` and raw `clone`** (`rawfork.sh`): neither runs atfork handlers, so the child's window is its
  parent's.

## Decomposition

surfaces: the hook's fork identity and window (`tools/native_trace/hook.c`: `g_img`, the open arena, `g_pid`);
`OpensReader._header` in `tools/bst_native_build_tracer.py`
guards: none
gap: a fork child's own opens (`forkmax.sh`) read as its parent's by max
track: judgement (detect the fork at the next record by `getpid()` against the image's pid, a per-process
window, or a reader that tells a child's record from its parent's)

## Required Fix

A fork child's own opens and its parent's both count, and a copied window still counts once. The fix must meet
the five constraints in the Motivation.

## Out of Scope

`g_pid` staying the parent's in a fork child (`UX-1620`); vfork (it writes nothing of its parent's arena).

## Acceptance Test

`forkmax.sh`'s C case reads dirfd 6 and its bash case relative 5. `daemonre.sh` records A and B.
`test_a_fork_childs_copy_of_the_window_counts_once` and `test_one_pid_in_two_namespaces_writes_its_window_once`
stay green. Each must go red under a mutation that restores the max fold.

## Outcome
