# UX-3960: a line a wrapper or the gate says holds the build while stderr has no room

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-3668 | **Found by:** round 335's breaker, 2026-12-26, pre-existing (`13addcc87`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py`

## Motivation

`UX-3668` bounded every line of `bga-token`. The shell wrappers' `bga_say` is still a plain `printf >&2`, and `jsgate.c`'s `say` a plain `write`. With a
stderr pipe that is full and that nobody reads, killed at 5 s, 4 of 4:

```text
make, no token helper                          held
ld.lld, no token helper                        held
make, BST_TRACE_JOBSERVER_SUBPOOL=nonsense     held
make -j1000000                                 held
```

## Decomposition

surfaces: `bga_say` (`_common.sh`), `say` (`jsgate.c`, no libc name outside musl 1.1)
inputs: a helper there and none; a full pipe, socket and terminal
gap: a diagnostic decides whether the build runs on
track: judgement — a shell has no write that does not wait, so the line needs the helper or a child with a deadline

## Decision

```text
Route:     the wrappers: a child of a subshell writes the line and the subshell kills it when a second of /proc/uptime has passed; a line
           dropped so mutes the wrapper's later ones. Shell builtins alone, since a sandbox may have no `sleep` and no helper. A stderr
           that is a plain file takes the line with no child. HUP, INT or TERM meanwhile is the wrapper's own again once both have ended
           the gate: `say` writes by RWF_NOWAIT or MSG_DONTWAIT and asks again each 10 ms, for 1 s in all over the life of the process; where
           fd 2 has no such write (a terminal, a pipe before Linux 6.5) from a child, every signal blocked, as `token.c`'s `write_child`
Bound:     1 s a program: a wrapper's second may be followed by that of the helper or the make it execs. With no /proc, less
Rejected:  the helper writes the wrapper's lines: the lines most often said are those of a wrapper with no helper
           `timeout` or `sleep`: neither is in a sandbox with no coreutils
           a writer left behind in the background: a line out of order, and a process that holds the pool's fds for as long as nobody reads
           O_NONBLOCK on fd 2: the flag is every other writer's too
Files:     tools/jobserver/client/wrappers/_common.sh
           tools/jobserver/client/jsgate.c
           docs/guides/wrapper-contract.md
           tests/jobserver_peak.py
           tests/unit/test_a_line_of_the_client_waits_a_second_at_most.py
           tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py (new)
Size:      about 90 lines, 180 of tests
Guard:     the new file: the four cells of the Motivation and the gate's line, on a full pipe, socket and terminal; each shell with an empty PATH
Mutation:  the plain write in each; the mute left out; the child never killed; the subshell killed by the terminal's INT
Class:     product
Invariant: no write of bga's own to stderr waits without a bound; the tool's exit, output, fds and children are as with an empty stderr
Proof:     may the tool inherit a child: the writer is the subshell's, which ends after it
           may make see the gate's child: it is cloned with no exit signal, so no `wait` of make's returns it
           may a kill hit another process: the one that kills is the writer's parent, so the pid is not free before it is collected
           may a process limit leave a writer behind: only its own parent can be refused, and then there is no writer
Question:  the merge is the owner's: a line may be dropped that held the build before
```

## Attacks

A breaker's two passes over the design and the code, 2026-12-27: no High. "Changed" is the design's answer above.

- `RLIMIT_NPROC` 3, stderr full: the second child is refused and the writer stays for good with the pool open - failed, changed: one child, killed by its own parent
- `RLIMIT_NPROC` 4, `ld.lld -j8`, no helper, stderr empty: exit 2 in 20 of 20 for 0 - failed, changed
- INT or TERM to the group while the gate's child writes: it runs make's own handler, `Deleting file` twice - failed, changed: every signal blocked in it
- INT to the wrapper's pid alone in the second, bash: lost, and the tool runs - failed, changed: raised again at the end
- Ctrl-C in the second, then the writer's pid reused: the kill hits a stranger - failed, changed
- a `/proc/uptime` that stands still: held for good - failed, changed: 12 to 28 s in the three shells
- no `/proc/uptime`: 0.3 to 0.7 s, not a second - accepted
- dash, bash, busybox by `make` and `ld.lld` by 15 starts (signals ignored or blocked, fds 0 to 2 closed, a deleted, read-only or full file as stderr, `RLIMIT_FSIZE`): exit, output and signal masks as on main - held
- make 4.3 and 4.4.1 on a full pipe, socket and terminal, one built as for a kernel before 6.5 too: 1.04 s at most, exit 0, stdout whole, 3 of 3 tokens - held

## Required Fix

No line of a wrapper or of the gate holds a build for longer than the bound of `UX-3668`.

## Out of Scope

What the tool itself writes to stderr.

## Acceptance Test

The four cells and one of the gate with a full stderr: each ends within the bound. Mutation: the plain write (red).

## Outcome (round 341, 2026-12-27) — 🟢 Done

```text
$ python3 -m pytest -q -n 3 tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py
40 passed in 16.51s
$ # mutation: the wrapper's plain write
17 failed, 17 passed in 180.90s (0:03:00)
```

**The gap, measured.** With the plain write each cell of a full stderr is held until the test's 20 s are over; so is a make whose gate says its line.

**The close, measured.** Five wrapper cells and the gate's on a full pipe, socket and terminal end at 1.0 to 1.04 s with the tool's own exit and output, 3 of 3 tokens; eight lines of one wrapper, or of one gate, take one second together.
With an empty stderr they come in order. dash, bash and busybox, with nothing on PATH.

| mutation | reds |
|---|---|
| the wrapper's plain write | 17 of 34 |
| no mute after a dropped line | 4 of 34 |
| the writer never killed | 24 of 34 |
| the subshell ends by the terminal's INT; the signal not raised again | 4; 8 of 34 |
| a child for a plain file too | 5 of 34 |
| the gate's plain write; its second asked once | 4; 2 of 34 |
| the gate's child never killed; its signals make's | 2; 1 of 34 |

`bga_say` and `say` are the only places that write to stderr, which a guard reads. While a line waits, the wrapper turns on the clock and costs a core for that second: a sandbox need not have a `sleep`.

**Deviation from the Required Fix.** The bound is a second for each program, so a wrapper's line and then its helper's or its make's take two. Where a process limit is reached between two of the wrapper's own steps, the shell ends at
the fork the line needs, as it does at any other. A line may now be dropped where it held the build, so the merge is the owner's.
