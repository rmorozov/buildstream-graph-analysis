# UX-1861: a wrapper's record never closes once it execs the static `bga-token`

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 204 (`UX-1658`), 2026-12-05 (`tests/fixtures/dtlto_link/pin.trace`) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_wrapper_that_execs_bga_token_is_closed_by_it.py`, `tests/unit/test_an_end_closes_only_the_process_it_names.py`

## Motivation

A held-tool wrapper is a hooked `sh` that `exec`s `bga-token run` in its own pid (`UX-1512`). The token is static,
so the pid's START (the wrapper) never gets an END: every wrapped link, make and ninja leaves one open record in
its element, which `_active` counts as possibly alive to the trace's last finish. On `pin.trace` the wrapper
`sh .../ld.lld` (the first START of the run's pid) is open while its child lld is closed by the reap.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (`run`, `relay` before they return), the pairing in
`tools/bst_native_build_tracer.py`
guards: a wrapped link; a token that is killed; a token run with no hook in the sandbox
track: judgement — the token writes its own `src=reap`-shaped END as it exits, or the tracer closes a pid whose chain
ends in an exec of `bga-token` at its last reap

## Required Fix

The record of a pid that became `bga-token` closes when the token exits.

## Out of Scope

The children's records (`UX-1658`).

## Acceptance Test

`pin.trace` re-recorded: no open record. Mutation: the token's own END removed (the wrapper open, red).

## Decision

Architect, round 208 (2026-12-06), one identity for UX-1860/1861/1864/1865; revised the same day to absorb the breaker's `## Attacks` (rejections in Rejected).

```text
Route:     bga-token writes its own pid's END on main's return (main becomes a `dispatch` it calls) and in `reraise` before the kill: `src=self`, `start=` from /proc/self (the wrapper START's value: exec keeps it), `exit=` its code or `signal:N`, through UX-1864's `trace_end`. as_main (913) and relay_uncapped (653) exec in place, so on success the pid's END is the next image's; they return only with 127, and main's return writes the self END then alone.
           The tracer adds `self` beside `reap` as a closer: looked up on the hook key, it closes on pid and start alone (a reparented token keeps its START's start, not its ppid); with no start on either side, on ppid as a reap does; otherwise it is dropped uncounted. Its exit= never reaches the outcomes block (UX-1860's spine-only rule).
Rejected:  the tracer closing a chain that ends in bga-token at its last reap: the trace never sees the exec into a static image (the START reads `sh .../ld.lld`), so it would read the wrapper's name, a proxy (fixing guide §5), and the last reap is not the exit (release and give_back follow it); the hook writing an END in execve before a static target: the record would end before the token's hold, and a failed exec would need it taken back; reusing `src=reap`: the token is not its own pid's reaper, and end_source would say it was.
Files:     tools/jobserver/client/token.c tools/bst_native_build_tracer.py tests/unit/test_a_wrapper_that_execs_bga_token_is_closed_by_it.py tests/unit/test_an_end_closes_only_the_process_it_names.py tests/unit/test_a_real_dtlto_capture_credits_its_backends_to_the_link.py tests/fixtures/dtlto_link/pin.trace
Size:      ~30 (token ~20, tracer ~10; plus ~100 of test)
Guard:     A hooked `sh` that execs `bga-token run -- child` reads closed, end_source self, with its exit. The parent of `sh -c 'exec bga-token run -- sleep 0.3'` exits at once: the record still reads closed by self. A token SIGKILLed with no outer token leaves the record open; no other END closes it. `bga-token relay` with no jobserver (relay_uncapped's exec) leaves no self END. A token run with no hook writes an END that is dropped, unmatched 0. An outer reaper's reap END beside the self END is dropped. The self END's exit= is not counted by the outcomes block. Re-recorded pin.trace: no open record.
Mutation:  the self END removed (the wrapper open: red); `self` left out of the closer set (counted unmatched: red); `self` closing on ppid too (the reparented record open: red).
Class:     product
Invariant: As in UX-1864, a closer END closes at most one record. The walk adds the self END, a SIGKILL of the token at each step (no END, so open), a reparent before the self END (one close), and a self END plus an outer reap END for one pid (one close).
Proof:     "Has the token left": its own exit path, in its single thread, after it has reaped its child; an exec in place returns only on failure. "Is this START mine": start= from /proc/self, fixed by the kernel at the wrapper's fork, kept across the exec into the token, changed by no one. If /proc/self is not getpid(), no start= is written and the ppid fallback applies.
Split:     The last of the four: after UX-1864 (trace_end, `_closes`), UX-1860 (the outcomes rule, on the tracer) and UX-1865 (the cut in trace_end, on token.c). Then the shared re-record of tests/fixtures/dtlto_link.
Question:  none
```

## Attacks

Breaker design pass, 2026-12-06 (probes in /tmp/claude-0/ux1904-design/; R = reproduced, r = reasoned).

- **High, R** (shared with UX-1860) — a `src=self` END's `exit=` reaches the outcomes block as a spine read; the exclusion covers `self` too.
- **Medium, R** — "ppid equal too" drops a reparented token's self END (ppid 5545 -> 1 within one pid): `src=self` closes on pid and start only. Guard: the parent of `sh -c 'exec bga-token run -- sleep 0.3'` exits at once; the record reads closed by self.
- **Low, r** — `as_main` (913) and `relay_uncapped` (653) exec in place: the self END only on their 127 return. Guard: `bga-token relay` with no jobserver leaves no self END.
- **Low** — guard text: a SIGKILLed token's record stays open only "with no outer token".

## Outcome (round 208, 2026-12-06)

### The gap, measured

`gap.sh <token.c>`: a hooked `sh -c 'exec "$0" "$@"' bga-token run ... -- sh -c 'exit 3'`, this tree's tracer.
Base `57a09de6a`'s token.c (lines cut to 110):

```text
START pid=27055 ppid=27047 ts=6837.089745819 element=e.bst inv=s start=683708 argv=whole cmd=sh -c exec\x20"$0
START pid=27056 ppid=27055 ts=6837.091872388 element=e.bst inv=s start=683709 argv=whole cmd=sh -c exit\x203
END pid=27056 ppid=27055 ts=6837.091977008 element=e.bst inv=s utime=0.001244 stime=0.000000 cutime=0.000000 c
END pid=27056 ppid=27055 ts=6837.092145887 element=e.bst inv=s src=reap exit=3 start=683709 argv=unread cmd=
{'cmd': 'sh -c exit 3', 'open': False, 'end_source': None, 'exit_status': '3'}
{'cmd': 'sh -c exec "$0" "$@" .../tok run --tool t --cap 0 --budget-ms 0 -- sh -c exit 3', 'open': True, ...}
```

### The close, measured

```text
END pid=27070 ppid=27059 ts=6838.403918084 element=e.bst inv=s src=self exit=3 start=683839 argv=unread cmd=
{'cmd': 'sh -c exec "$0" "$@" .../tok run ... -- sh -c exit 3', 'open': False, 'end_source': 'self', 'exit_status': '3'}
{'fork_only': 0, 'unmatched': 0}
```

The guard files: 340 passed, 2 skipped (the existing namespace probes). `pin.trace` not re-recorded here (the
session's); its pinned projection digest is unchanged, as the fixture carries no `src=self` END yet.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| M1 | `trace_self` writes nothing (the self END removed) | 6 failed of 342: every live self-END test |
| M2 | `_CLOSER_SRCS` without `self` | 285 failed: the seeded walk (counted unmatched), both synthetic self tests, 6 live |
| M3 | a self END with both starts falls through to the ppid check | 177 failed: the walk, the reparented synthetic and live tests |
| M4 | a self END written on `dispatch`'s entry (before the hold) | 8 failed: incl. the SIGKILLed token and the relay exec |
| M5 | `reraise` writes no self END | 1 failed: the caught-SIGTERM test |

Re-recorded (round 208, `capture.py`): `pin.trace` 13 records, 0 open, the wrapper's own END `src=self exit=0` and the lld link closed by its own END (exit "0", was `src=reap`), serial owner the link, peak 1 over 2 work processes (the link and its 0 s `--help` probe, no longer open); `dtlto.trace` 29 records, 0 open, owner the link, peak 4. Both read through `load_records` and `compute_per_element_parallelism`.
