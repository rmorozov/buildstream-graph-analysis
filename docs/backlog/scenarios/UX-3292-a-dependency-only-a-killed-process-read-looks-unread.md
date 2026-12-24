# UX-3292: a dependency only a killed process read is a "never read" candidate

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** round 291, the breaker's build pass on UX-1802 | **Serves:** R3, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_killed_processs_reads_are_no_candidate.py`

## Motivation

A killed process writes no OPENS block, and `compute_declared_vs_used` does not ask whether one was killed. `UX-1611` refuses an element whose log was
cut; this loss is as large. Measured on `b52d00810` and after `UX-1802`, with and without the spine:

```text
$ timeout -s KILL 1 bash -c 'read -N1 x </usr/lib/libfoo.so; sleep 5; :'
unused_candidates: 0 of 2 files staged by foo.bst were opened during app.bst's build
```

`UX-1802` counts such processes (`unended`) and withholds `interface_only` alone: a process that made a thread and left by `_exit`, as `lld` does, has no
END either though its opens were written, so refusing on the count alone would drop every element lld links.

## Decomposition

Surfaces: `OpensReader`'s `unended`, `compute_declared_vs_used`'s unused branch, the hook's END of a threaded `_exit` (`UX-1740`). Input classes: SIGKILL, SIGTERM, a kill the spine saw, `lld`, an exec of a static program.

## Decision

Shaped 2026-12-24 by the session, round 302.

```text
Route:     the hook ends an `OPENS` header with ` left=<start>`, the START line's own `start=`, where its owner writes it as it
           leaves by `_exit` (or `daemon`). `OpensReader` holds a process, by pid and start, as lost while it has a START
           of the hook's, or a spine END `exit=signal:`, and neither the hook's END nor that word. An unread pair of an element
           with a lost process is `skipped` with the count and the reason, not a candidate.
           `interface_only` reads the same count, so lld's threaded `_exit` no longer withholds it.
No new call: the word goes out in a write that is made today. A threaded `_exit` with nothing pending writes nothing, as
           now, and reads as lost: the pair is skipped, never a candidate.
Exec:      says nothing. The next image's START and END settle the process; an exec of a program the hook does not enter
           leaves it lost, which it is: nobody recorded what that program read.
Rejected:  the count as it is (drops every element lld links); any block of the pid as the sign (a full window is written in
           mid-life); an empty block or an END at a threaded `_exit` (a call where none was made: a filter may end it).
Proof:     the word is written by the leaving thread alone, after the last open its window holds, and settles one START.
           Accepted: a kill in the half millisecond between a process's END and its block (as UX-1802 did); two processes
           of one pid in two nested namespaces started in one 10 ms tick.
Contract:  no key added to `plane2`; the raw log's header gains a last word, as `stdio=1` was. An older log without the word
           reads a threaded `_exit` as lost: fewer candidates, never a false one.
Files:     tools/native_trace/hook.c, tools/bst_native_build_tracer.py,
           tests/unit/test_a_killed_processs_reads_are_no_candidate.py
Size:      60
Guard:     the real hook under a killed bash, a threaded `_exit`, a full window then a kill, a failed exec, an exec of a static
           program, a reused pid, a fork child under a dead process's pid; the Acceptance Test's pair with and without the spine
Mutation:  drop the word; say it at an exec; settle by the pid alone; ignore the spine's signal; leave the pair a candidate
Class:     product
Invariant: none, no shared state
Split:     one track, a pull request after 529
Question:  none
```

## Attacks

The breaker ran the first design as a prototype (`f34a0095d`): `left=1`, said at an exec too, settled by the pid alone. No High.

| Attack | Read as | Answer |
|---|---|---|
| two nested pid namespaces, both with a pid 2, one of them killed | candidate, interface-only | the word carries the start |
| a fork child under a killed process's pid says it left | candidate, interface-only | the same: its parent's start |
| a kill between END and the block after it | candidate, on main too | accepted: 294 of 300 when aimed, half a millisecond wide |
| a second thread's block while the first leaves | candidate | said by the leaving thread alone |
| a `CLONE_VM` child still in the old image after its parent's exec | candidate | said at no exec |
| a failed exec, a read, a kill; `exec env -i cat` | interface-only, main withheld it | said at no exec |
| a fork child that leaves past the wrapper with status 0 | candidate, on main too | out of scope: the log holds no sign |

The second pass, over the build (no High):

| Attack | Read as | Answer |
|---|---|---|
| a block without the word after a START without `start=`, or after the spine's signal | interface-only, main withheld it | only the word settles |
| a `daemon` that failed, then a kill | candidate | accepted, a Low |

Real builds with exit 0, processes that read as lost, main and then the prototype: clang and gcc with lld 2 and 0, `daemon` 1 and 0, rustc 1 and 0; make, ninja, cmake,
autoconf, gold and shells 0 and 0. A writer that SIGPIPE ends (`seq | head -1`) is 1 in both, and now takes the element's candidates with it.

## Required Fix

A pair is skipped with a reason, not a candidate, where a process of the element is known killed before it wrote its opens; a threaded `_exit` that wrote them does not count.

## Out of Scope

`interface_only`, which refuses already; a fork child killed with no spine, or gone past `_exit`'s wrapper with status 0, of which the log holds no sign.

## Acceptance Test

The command above gives a skipped pair with its reason, with and without the spine; an element that lld links keeps its candidates and its `interface_only`.

## Outcome

`examples/07`, with a `killed.bst` whose shell reads `base.bst`'s header and is then killed, and two elements that `ld.lld` links. Each arm builds all
of it with bst 2.8.1 under `--trace-opens`; each element's verdict on `base.bst`, the same with `--trace-spine off` and `on`.

```text
$ docs/audits/data/round-302-killed-process/run.sh /tmp/main CHECKOUT_OF_331b4a1c8      # the gap
lld-user.bst      used
user.bst          used              interface_only
killed.bst        unused_candidates
lld-unrelated.bst unused_candidates
unrelated.bst     unused_candidates
$ docs/audits/data/round-302-killed-process/run.sh /tmp/this                            # the close
lld-user.bst      used              interface_only
user.bst          used              interface_only
lld-unrelated.bst unused_candidates
unrelated.bst     unused_candidates
killed.bst        skipped           1 process of killed.bst ended without saying what it opened, and may have read base.bst
```

`killed.bst` is no candidate; `lld-unrelated.bst` keeps its own, and `lld-user.bst` gains the `interface_only` that main withheld.

```text
processes that read as lost, exit 0      main   this
clang -fuse-ld=lld, twice                   2      0
daemon(3)                                   1      0
make, ninja, cmake, autoconf, shells        0      0
seq 1 1000000 | head -1                     1      1
```

The last one costs the element its candidates now: SIGPIPE ended a process that never said what it read. So do a Python `Pool` of spawned workers (2), a
dynamic Go program, `quick_exit` and a bash whose last command is a static program (1 each): on main they withheld `interface_only` alone.

### Mutations verified red and reverted (8)

| mutation | failed |
|---|---|
| the hook never says the word; says it at an exec; lets a fork child say it | 1; 2; 1 |
| the reader settles by the pid alone; on any block of the pid | 2; 8 |
| the spine's `exit=signal:` is not asked | 2 |
| a block without the word settles a process without a start | 2 |
| the pair stays a candidate | 12 |

### Deviation from the Required Fix

None in what is refused. An exec of a program the hook does not enter counts as lost too, since nobody recorded what it read.
