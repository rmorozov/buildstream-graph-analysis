# UX-3294: the hook still asks the loader for `open`, `fork` and the `exec` family

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** round 291, the breaker's pass over the join of UX-3101 and UX-3290 | **Serves:** R3, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

**Low:** `tools/native_trace/hook.c` · ordering

## Motivation

`resolve()` in `tools/native_trace/hook.c` calls `dlsym` at the program's first `open`, `fork` or `exec*`, and `dlsym` takes the loader's lock.
A library whose constructor waits for a thread that calls `open` hangs in `dlopen` under the hook, on main too. `UX-3101` made two
sharers wait for each other, but a fork child waits for nobody (`g_patience = 0`), so one that clones a sharer still hangs:

```text
hangs of a fork child with a sharer        no hook   main    here
first exec* calls                          0/1500    6/74    6/44
first opens                                0/1500    6/240   6/72
```

An `fopen` that a library defines as an ifunc is asked of `dlsym` too, and so is any where a linked library was loaded within 64 GiB of
its own base: both have the same faults.

## Decision

Route:     every wrapped name goes through `UX-3290`'s walk of the tables; the walk starts from the program's own `DT_DEBUG`, found by the auxiliary vector behind the environment the constructor is handed, and stops behind libc
Rejected:  `_r_debug` by name, as now: a program that has its own ended with 139 at its first `fopen`, and would at its first `open`
Rejected:  `getauxval`, the first prototype's: a program's own answers for it (Attack 1); `/proc/self/auxv`, the second's: it names what the kernel started, a packer's stub that is gone (Attack 3)
Rejected:  the wait taken out: an ifunc, an object the walk cannot place and `pthread_create` of a glibc before 2.34 loaded late still ask `dlsym`
Files:     tools/native_trace/hook.c, tests/unit/test_the_hook_finds_every_wrapped_name_itself.py
Size:      about 60 lines
Guard:     a program whose `dlsym` aborts uses every name; a plugin whose constructor awaits a thread that does; 500 fork children with a sharer
Mutation:  each name asked of `dlsym`; `_r_debug` for `DT_DEBUG`; `/proc/self/auxv`; the walk past libc; the headers taken unchecked
Class:     product
Invariant: a wrapper calls what `dlsym(RTLD_NEXT)` would answer, and takes no lock to find it
Proof:     "is this list the loader's": the loader itself reads `AT_PHDR` there to find the program, so its headers are mapped, and it alone writes `DT_DEBUG`; "is this the vector": the environment starts where the arguments end, which no moved one does; "may this object go": what is up to libc was there at the start and is never unloaded
Residual:  a program whose dynamic section is read-only, that has no `PT_PHDR` first, or that runs on musl, and an open ahead of the hook's constructor, are as on main: stdio goes by `_r_debug`, the rest asks `dlsym`

## Attacks

Breaker design pass (opus, 2026-12-24) on a prototype, with both other rows of the round, **new Highs: 1**. "A:" is the answer.

1. High · identity · new · A program or a library of its own `getauxval` that opens `/proc/self/auxv` came back into the hook's first `open` without end: 139, or a hang under `pthread_once`; one that answers ~0: 139. A: no name is asked.
2. An `LD_AUDIT` library that redirects `dlsym` alone is no longer followed. A: with no hook it is not either.

Second pass, on the built code (opus): **new Highs: 1**, two Mediums here. All three came of the file the first answer read, and it is gone.

3. High · identity · new · Every UPX-packed program ended with 139 in the constructor: `/proc/self/auxv` names the stub's headers, and the stub is unmapped. A: the stack's vector, which the packer corrects for the loader; 0 of 4 shapes now.
4. Medium · ordering · new · Where the list was not found (no log, no /proc, a program run through the loader) `fopen` asked `dlsym`, which on main it does not, and hung in a plugin's constructor. A: `_r_debug` stays for stdio there, and the list is found in all three.
5. Medium · signal · new · An open ahead of the hook's constructor read the file, and a trap on `read` or `close` came back into it without end. A: nothing is read at an open.

## Decomposition

surfaces: `resolve`, `resolve_unlocked`, `look_again` and `g_patience` in `tools/native_trace/hook.c`
inputs: a plugin whose constructor awaits a thread that calls `open`; a fork child with a raw `clone` on its storage; a program with its own `dlsym`
journey: capture

## Required Fix

Find every wrapped name as `UX-3290`'s wrappers find theirs, in the symbol tables of the objects after the hook (`resolve_unlocked`), and
take the wait out if nothing needs it. `pthread_create` of a glibc before 2.34 is in `libpthread.so.0`, which may not be loaded yet.

## Out of Scope

musl's own loader; a static binary.

## Acceptance Test

`test_the_hook_takes_no_loader_lock_at_a_programs_open`'s plugin calls `open` beside `fopen` and loads; the fork child's case ends in 500 of
500 runs. A mutation that asks `dlsym` for `open` reddens the first.

## Outcome

**The gap, measured.** Main's hook at `c46febe79`, a fork child whose raw `clone` shares its storage, 500 runs of each. **The close** beside it, and a
program whose own `dlsym` ends it, that uses every wrapped name:

```text
                                   main                                                    this
hangs at the first open            11 of 500                                               0 of 500
hangs at the first execv           1 of 500                                                0 of 500
names asked of the loader          fork, open, open64, openat, openat64, pthread_create    none
its own `_r_debug`, first fopen    139                                                     ends as with no hook
```

The second row block holds on glibc 2.23, 2.31, 2.35, 2.39 and 2.43, opens on and off; on musl 1.2.4 the hook asks as main's does. The
constructor makes no call for it: `/bin/true` takes 946 µs under both hooks (medians of 500), main's second copy 942.

### Mutations verified red and reverted (23)

| mutation | failed |
|---|---|
| `dlsym` for `open`, `open64`, `openat`, `openat64` | 5, 2, 4, 2 |
| `dlsym` for `pthread_create`, `fork`, `daemon`, the seven `exec*`, stdio | 2, 4, 2, 5, 12 |
| `_r_debug` by name for all; `/proc/self/auxv` for the stack's vector | 3; 1 |
| stdio with no `_r_debug` to fall back on | 1 |
| one NULL taken as the environment's end; the program's first header unchecked | 3; 1 |
| the walk goes on past libc | 1 |

The last one passed at first: its program ran with no log, where the list was not read then.

### Deviation from the Required Fix

The wait stays: a name the tables do not give (an ifunc, a libc the walk cannot place, `pthread_create` of a glibc before 2.34 loaded late) still asks
`dlsym`.
