# UX-1613: a fork child's opens are folded into its parent by max, so one side's are lost

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1550` | **Found by:** the round 188 breaker (pass 2 F2, pass 3 F1-F5) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome (round 197, 2026-12-04) — 🟢 Done

**Premise:** held — `forkmax.sh` at `02686548f` reads dirfd 4 (of 6) and bash's subshell relative 4 (of 5).

### The gap and the close, measured

`sh forkmax.sh <scratch> <tree>` (round 188 pass 2's script), the hook built from `02686548f`, then this row's:

```text
02686548f  C:    e.bst relative=1 dirfd=4 processes=1 windows=2      bash: relative=4 processes=1 windows=2
this row   C:    e.bst relative=1 dirfd=6 processes=2 windows=3      bash: relative=5 processes=2 windows=3
```

A window is always written under the identity it was recorded under. At a fork child's first record,
`own_window()` writes the copied window under the copied (pid, img), where the reader's max makes it count once,
then empties window, hash set and counters together and takes its own pid and a fresh img. A fork child is told
by one private page with `MADV_WIPEONFORK`, which reads 0 there and not in a vfork child (shared memory); without
it (kernel < 4.14) a raw `getpid` comparison stands in. Detection is lazy, at the child's own hook call, so no
fork handler runs: the five constraints in the Motivation, re-run with pass 3's scripts on this row's hook:

```text
daemonre.sh  daemon: A and B recorded (A twice: the copy, the daemon's)    double fork: A and B
atforkord.sh libreseed's atfork child handler opens C, the child D: C and D, each once
rawfork.sh   _Fork and raw clone, child then exit or exec: relative=6, c1 c2 c3 recorded, all four
sigfork.sh   fork in the handler at record_open's copy of X: E, P1, P2, P3, X, sigfork (gdb, hook.c:356)
sigrec.sh    fork in the handler at write_open_record's header: relative=2 (gdb, hook.c:981)
objdump -T   no atfork symbol (test_the_hook_registers_no_fork_handler, unchanged)
```

`write_open_record` holds `g_in_hook` for its whole body. A fork child that execs before any record writes none of
the copy, across pid namespaces too (`test_one_pid_in_two_namespaces_writes_its_window_once`: 2 blocks, not 3).
1,500 fork+execs: main 2.74 s and 2.60 s, this row 2.53 s and 2.37 s. 100,000 opens: main 0.095 s and 0.083 s,
this row 0.080 s and 0.116 s. An intact page costs no syscall.

### Breakers and Codex, answered

- Cheap pass (`brk197/`): a fork child that vforks first lost its window to the vfork child (`fv.c`), and a
  failed write of the copy showed through the child's `errno` (`en.c`). Both are fixed.
- Steward's deep pass on `c68602f59`: a vfork child ran `own_window` in its threaded parent's memory. Python
  3.13's `subprocess` vforks, and its child opens `/proc/self/fd`. `prog mtvfork 300` (one thread opens nonstop,
  300 vfork children open 3 each) read 11,295 of 19,293 opens over 172 processes. It now reads 19,191 of 19,312
  over 1 process; main loses 0.7% to the children's race into the shared window. `py_mt.py 200` read 198 STARTs
  of 201, now 201. A vfork child never takes the window: an intact page means the owner or a vfork child. A wiped
  page, or the pid alone without the page, also asks whether this process shares its parent's memory. Its
  pre-existing items 3-5 are filed as `UX-1740`..`UX-1742`.
- Codex on `2b37f8695`: where `kcmp` is missing (ENOSYS on its host), that answer was unknown. The page build
  then took the window in a vfork grandchild, and the pid-only build never took it (7 red there). The parent's
  `/proc/<ppid>/stat` now answers instead, since a vfork parent waits in state D. `-DHOOK_NO_KCMP` builds that host.
- Codex on `dc7231135`: the vfork caller can be a worker thread, while the leader that `/proc/<ppid>/stat` reads is
  in S. Without `kcmp` a worker's vfork child then took the window, and its open was lost at main's exec. Every
  task in `/proc/<ppid>/task` is read now (raw `getdents64`, no malloc in a vfork child). Codex on `1ac5a56e`: any
  thread in D then made a real fork child read as shared. Now only a D thread whose `children` names this pid is
  the vfork caller (`busyvfork`: dirfd 6, red on `1ac5a56e` in both no-kcmp builds).

### Mutations verified red and reverted (15)

| # | mutation | reddened |
|---|---|---|
| A1 | `own_window` returns at once: the max fold restored | dirfd, subshell, raw clone, both builds, 6 |
| A2 | the copied window emptied, not written | the daemon's `r1` (its parent `_exit`s), both builds, 2 |
| A3 | the child keeps the copied img | one pid in two namespaces (`page`), 1 |
| A4 | the page's test replaced by the pid comparison | one pid in two namespaces (`page`), 1 |
| A5 | the exec path tests the pid alone | `test_one_pid_in_two_namespaces_writes_its_window_once`, 1 |
| A6 | ownership by the page alone (breaker find 1) | the vfork-first child, both tails, and pid-only's 3 above, 7 |
| A7 | `errno = saved` removed (breaker find 2) | the failed write of the copy, both builds, 2 |
| B1 | the pid-only test without `kcmp` | the threaded parent's vfork children (`pid-only`), 1 |
| B2 | the page's test without `kcmp` | the vfork-first child (`page`), both tails, 2 |
| B3 | `c68602f59`'s test: a wiped page or another pid | the threaded parent's vfork children (`page`), 1 |
| C1 | no `/proc` fallback: Codex's host | the no-kcmp builds' vfork-first, dirfd, subshell and clone cases, 7 |
| C2 | no parent thread read as a vfork wait | the no-kcmp builds' vfork cases and the worker's, 4 |
| C3 | the leader's state alone (`dc7231135`) | the worker thread's vfork child (`pid-only-no-kcmp`), 1 |
| C4 | the `children` list never names this child | the no-kcmp builds' vfork cases, 4 |
| C5 | any task state reads as a vfork wait | the no-kcmp builds' fork-child cases, 10 |

A4 first survived: with C2's one open and P's two, the max (3) equals the sum. P now opens two more after its
child, so the sum is 5 and the max 4. The `g_in_hook` hold has no guard: reaching it takes gdb at a source line.

### Deviation from the Required Fix

None.
