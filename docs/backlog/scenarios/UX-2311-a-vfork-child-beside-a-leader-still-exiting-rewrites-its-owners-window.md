# UX-2311: a vfork child beside a leader still exiting rewrites its owner's window

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** main's `timing` job on `65d6a473`, `test_a_vfork_child_beside_a_leader_gone_by_pthread_exit_writes_no_copy[page]`: `assert 3 <= 2`, 2026-12-16; the with-/proc half of UX-1920's shape | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_a_sharer_writes_its_owners_window_only_on_proof_it_left.py

## Motivation

A leader gone by `pthread_exit` drops its memory in `exit_mm` and reads `Z` only at `exit_notify`; between the two,
kcmp calls it another memory and `/proc` says `R`. `owner_memory` retried through a live thread only on `Z`, so a vfork
child of the surviving thread that opens in that window reads the owner as gone and writes its whole window again.

## Decomposition

surfaces: hook.c's `owner_memory` and its thread scan
guards: input classes - a zombie leader (held), a leader still exiting (new), a lower-tid thread exiting beside it
(new), a raw fork child in a pid namespace reading the host's /proc (new); extends the sharer journey of UX-1788
gap: the retry through a live thread is gated on `Z`
track: bounded: one function, one test file

## Required Fix

When kcmp reads another memory and the owner's `/proc` stat shows no memory of its own (vsize 0, zombie or still
exiting), `owner_memory` asks every other thread of its group, and only a kcmp 0 is proof; a `/proc` that is not this
namespace's is never scanned, and anything else keeps kcmp's first answer.

## Out of Scope

The no-/proc half (UX-1920).

## Acceptance Test

A leader whose exit frees 64 MB after dropping its memory, its surviving thread vforking 50 children on its exit:
the page build writes at most two blocks (container).

## Outcome (round 229, 2026-12-18) — 🟢 Done

**Premise:** held. The flake does not reproduce at native timing (`zleader` 0 of 400 under six CPU burners on four
cores); the window does, once the leader's exit is slowed after `exit_mm` by a 256 MB memfd only its table holds.

### The gap, measured

```text
# probe: the surviving thread vforks 50 /bin/true at the leader's pthread_exit, after DELAY_US; main's hook.c
delay 0: bad 20 of 20       delay 2000: bad 20 of 20       delay 5000: bad 20 of 20       delay 20000: bad 0 of 20
```

Inside the exit a child reads the owner as another memory with no `Z`, so it writes the window again; 20 ms later
the leader is a zombie and the old retry through the live thread answers correctly.

### After

```text
delay 0: bad 0 of 20        delay 2000: bad 0 of 20        delay 5000: bad 0 of 20        delay 20000: bad 0 of 20
$ pytest -n0 -q tests/unit/test_a_sharer_writes_its_owners_window_only_on_proof_it_left.py
20 passed in 10.67s
```

### The breaker, on the first fix (one tid, its answer taken whole)

```text
probe2 (a lower-tid thread exits slowly beside the leader)   main bad 20/20   first fix bad 20/20   final bad 0/20
rf under unshare -Urp --fork, HOOK_PID_ONLY: child's opens   main 10/10       first fix 0/10        final 10/10
```

The first was main's too: the one tid scanned can be past its own exit_mm. The second was the first fix's own: a
host tid read from the host's `/proc` answers kcmp -1, which replaced main's 1. Per-process, not per-open, cost:
`strace -c` over 30k opens, 100 forks, read 208 -> 108, getdents64 0 -> 100, kcmp 200 -> 300; same 202 OPENS lines.
Pass 2, on every thread with only a 0 as proof: in a pid namespace reading the host's `/proc`, a host tid numbered as
my own pid answers 0 (raw fork child at pid 305 or 330: its opens 0/5, page and pid-only); a fork child of a
200-thread parent ran 40,200 kcmp for 200 forks. The vsize gate and the `/proc/self` check close both: 5/5 at both
pids, and kcmp 200, getdents64 0, read 209 at 200 threads, as main.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | main's hook.c: retry only on `Z` | `[page-leader]` `assert 4 <= 2`, `[page-leader and a lower tid]`, 2 of 2 runs |
| A2 | the first fix: one tid, its -1 or 1 taken | `[page-leader and a lower tid]`, `..._pid_namespace_..._keeps_its_opens[pid-only]`, 2 of 2 |

Only `[page]` discriminates the exiting cases, only `[pid-only]` the namespace one; why each other build is immune
was not measured. Unguarded: the vsize gate and the `/proc/self` check (the guards stay green with the gate removed);
the collision needs the host's pid 1 to be multithreaded at known tids, measured with the breaker's `rf2.c` only. Pass 3
found nothing new; under `unshare -Urp --fork` with the host's `/proc` the window stays open, as on main (10/10 both).

### Deviation from the Required Fix

None. The guard frees 64 MB, not the probe's 256 MB, to stay light under xdist; it reddened 3 of 3.
