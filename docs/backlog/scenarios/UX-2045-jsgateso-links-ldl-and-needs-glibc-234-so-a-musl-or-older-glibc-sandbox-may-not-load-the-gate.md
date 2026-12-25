# UX-2045: jsgate.so links -ldl and needs GLIBC_2.34, so a musl or older-glibc sandbox may not load the gate

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 213, lane B close brief | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_gate_loads_and_answers_under_musl.py`, `tests/unit/test_a_prebuilt_preload_links_no_libc.py`

## Motivation

A test build of `jsgate.so` needed GLIBC_2.38 (`__isoc23_strtol*`) and links `-ldl`. Lane F's hook is libc-neutral.
In a musl or glibc-below-2.34 sandbox the gate may not load, and the probe now turns that into a relay: a throughput
loss. The doctor's `jobserver-abs-make` hazard (a make by absolute path the gate does not load in) moves here
from UX-1856, closed in round 213 (review 50, finding 3).

## Decomposition

surfaces: the jsgate build (tools/jobserver/client)
guards: test_a_prebuilt_preload_links_no_libc.py (lane F's hook)
gap: the gate is built non-neutral where the hook is not
track: judgement - build it the way lane F's hook is built

## Decision

```text
Route:     The wheel's jsgate.so is already built as the hook is (UX-2411: no DT_NEEDED). What stops it on musl is its own reading:
           musl 1.2.4 answers no dlsym for `open64`/`openat64`, and hands a constructor no argc or argv. `next64` falls back to
           the plain names, 64-bit there; with no envp right behind argv the gate reads /proc/self/cmdline instead.
Rejected:  Compiling the source-mode gate neutral: UX-2018 refused that for the hook, and there the hook has the same floor, so
           the gate is never the first to fail. A probe of the libc by name: the two facts are read where they are used.
Files:     tools/jobserver/client/jsgate.c, .github/workflows/ci.yml (the prebuilt matrix loads the gate too)
Guard:     tests/unit/test_the_gate_loads_and_answers_under_musl.py, beside test_a_prebuilt_preload_links_no_libc.py
Mutation:  `next64` back to dlsym; the envp check removed; `probed` back to argc == 2
Class:     product
Invariant: A process under the gate opens files and exits as it does without it on glibc 2.17+ and musl 1.2+, and a gated make
           there answers the probe.
Proof:     libc/probe.py and gate.sh in chroots of glibc 2.31, 2.35 and musl 1.2.5, before and after.
```

## Attacks

The breaker on glibc 2.31, 2.34, 2.35, 2.39 and musl 1.2.5, the first form (`b63cd1bf3`):

| # | input | base | first form | now |
|---|---|---|---|---|
| 1 Medium | musl, `dlopen(NULL)`, `dlsym`, `dlerror()` | the gate's own failed lookup is read | the same | the program's own |
| 2 Low | musl, a make's probe with a command line past 4 KiB, or no `/proc` | crash | no answer: relayed | as the first form |
| 3 Low | `ld-musl --argv0 make make -B`, make 4.2.1 | crash | rc 2 on `fifo:`, as with no gate | as the first form |

Held: loader-run programs, `--preload`, `--argv0`, an empty environment, argc 0, an old musl binary calling `open64`.

## Required Fix

Build `jsgate.so` the way lane F's hook is built: libc-neutral, no `-ldl`, no symbol newer than the hook's.

## Out of Scope

Out of scope: the probe's relay fallback, which is correct when the gate does not load.

## Acceptance Test

`python3 -m pytest tests/unit/test_a_prebuilt_preload_links_no_libc.py -q` passes with `jsgate.so` in its scope, and
the built library names no GLIBC_2.34-or-later symbol. Mutation: `-ldl` linked back (red).

## Outcome

**The gap was another one.** The wheel's `jsgate.so` has linked no libc since `UX-2411`, and `test_a_prebuilt_preload_links_no_libc.py` holds it. It loads
under musl and then crashes every program that opens a file: musl answers no `dlsym("open64")`, and the gate called the NULL.

```text
musl 1.2.5, LD_PRELOAD="hook.so jsgate.so libdl.so.2"    before          after
a program that opens a file                              rc 139          rc 0
make -j8 by absolute path, 16 jobs, a pool of 4          rc 139          rc 0, peak 4, 3 bytes back
```

```text
$ python3 -m pytest -q tests/unit/test_the_gate_loads_and_answers_under_musl.py
5 passed
```

**Mutations**

| mutation | red |
|---|---|
| `open64` alone looked up | 3 failed |
| the constructor's argc trusted | 1 failed |
| the probe read from argv alone | 1 failed |
| any last word taken for the probe | 1 failed |
| the failed lookups' message left | 3 failed |

CI's `prebuilt-portable` now loads the gate beside the hook on Alpine 3.12 and 3.20, CentOS 7, Alma 8, Ubuntu 20.04 and 24.04, on both architectures.

**Deviation:** a gate compiled at capture (a source install) keeps its build host's glibc floor, as the hook beside it does; in an older or a musl
sandbox the hook fails first, and the prebuilt wheel is the answer (`UX-2018`). The doctor's `jobserver-abs-make` moves to `UX-3660`.
