# UX-1864: a reused reaper pid merges two processes into one record

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on #393 (`fb13c96b`, F2), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk-c13/REPORT.md`) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_end_closes_only_the_process_it_names.py`

## Motivation

In a pid namespace: reaper R1 (pid 200) runs C1 (201), R1 is SIGKILLed, C1 `_exit`s under init (no END). R2 takes pid
200 and runs C2 on 201, which `_exit`s: R2's reap END matches C1's START by (pid, ppid) and closes both STARTs as one
0.93 s record spanning two processes (20/20; main left two open records). `UX-133`'s same-parent reuse limit, now
reachable without the child writing its own END.

## Decomposition

surfaces: the reap pairing in `stream_records` and `count_unmatched_ends`, `trace_reap` in `token.c`
guards: a reused reaper pid in a pid namespace; a reaper that is not reused
track: judgement — what identity a reap END can carry beyond (pid, ppid): the reaper's start time, or the child's

## Required Fix

A reap END closes only the START of the process its reaper forked.

## Out of Scope

Hook ENDs across a reused pid (`UX-133`).

## Acceptance Test

The breaker's `r7_reaper_pid_reuse.sh` shape as a trace: two open records. Mutation: the new identity check removed.

## Decision

Architect, round 208 (2026-12-06), one identity for UX-1860/1861/1864/1865; revised the same day to absorb the breaker's `## Attacks` (rejections in Rejected).

```text
Route:     One identity, `start=`: field 22 of /proc/<pid>/stat, parsed after the last `)` with strtoull into uint64_t, less /proc/self/timens_offsets' boottime x 100 (UX-1534's unit, as `_common.sh`); a sub-tick offset or any failed parse writes no start=, never 0. The hook reads it once in its constructor (raw syscalls, errno kept, only when BST_TRACE_LOG is set) and writes it last among the words of both write_trace_line heads, the UX-1564 cut path included.
           bga-token's reap sites (run ~1571/1577, relay_main ~753, dtlto_main ~1459) become waitid(WEXITED|WNOWAIT), dtlto with si zeroed first, testing si.si_pid and reaping exactly that pid; each reads the zombie's start, writes the END through a new `trace_end(pid, ppid, start, src, how)` (words `src= exit= start=`; CLD_KILLED and CLD_DUMPED both `signal:N`), and only then waitpids it, so the reap END precedes any START of the freed pid (breaker S1).
           The tracer adds `start` to _HEAD_WORDS and the general parser. A START whose start differs from the open chain's splits it, and an equal start never splits on ppid; a start missing on either side is unknown and keeps today's ppid split. One `_closes(start_ev, end_ev)` decides every END in stream_records and count_unmatched_ends: equal starts when both carry one, and for `reap` the ppid equal too.
Rejected:  the reaper's start time: no START carries its parent's, and the hook reading /proc/<ppid>/stat races that parent's death, the very window; a nonce in the child's env: the child can rewrite it (env -i), not kernel state; ordering against the reaper's own START: a static reaper has none, and the stream keeps only per-key order; a timing threshold: UX-133 refused one on 1859 measured gaps.
           the pidns inode in the identity: the shim's inv already separates sandboxes, and a nested `unshare -p` under one inv is breaker S2's, named as the limit; a leading `\n` on trace_end's line: UX-1610 owns framing for every writer of the trace log, and a leading `\n` alone makes a short-written record read as terminated; trace_end keeps the hook's shape so UX-1610's choice covers both.
Files:     tools/native_trace/hook.c tools/jobserver/client/token.c tools/bst_native_build_tracer.py tests/unit/test_an_end_closes_only_the_process_it_names.py tests/unit/test_a_real_dtlto_capture_credits_its_backends_to_the_link.py
Size:      ~170 (hook ~40, token ~85, tracer ~45; plus ~200 of test)
Guard:     The new seeded walk: every START is in exactly one record; a record's STARTs and its END carry one start; a closer END closes at most one record and is otherwise dropped uncounted; stream_records agrees with the ts-sorted pairing. An equal-start chain whose ppid changes (the parent died between execs) is one record, exec_chain 2.
           Live: `bga-token run -- sh -c 'kill -9 $$'` writes a reap END whose start= equals the child's START; the same under `unshare -T --boottime 100000`; a program renamed `x) Z 1 2` then killed keeps one start; `2147483700` parses unchanged; three dtlto backends exiting in one tick give three reap ENDs, none twice; `kill -ABRT` with cores on reads `signal:6`; a token exec'd with SIGCHLD ignored still writes its reap END; a foreign /proc (`unshare -Upf`, no --mount-proc) writes no start=; a 9000-byte element keeps start= on the cut head; the general parser keeps start, src and cmd.
           examples/01, examples/06 and the dtlto fixtures pair record for record as on the base. The r7 shape with C1 killed (after UX-1860 an `_exit`ed C1 writes its own END), under `unshare -Urpf --mount-proc` where available: C1 open, C2 closed by reap, no record spans both; this replaces the filed AT's "two open records".
Mutation:  `_closes` compares ppid alone (the walk red: the reused reaper merges); trace_reap reads start after the waitpid, or from /proc/self (live red); the timens subtraction removed (boottime probe red); dtlto reaps waitpid(-1) (the one-tick probe red).
Class:     product
Invariant: Every START lands in one record, and a closer END is used at most once. The walk injects a SIGKILL of the reaper at each step between the child's exit and the reap write; ENOSPC (a dropped line) on each append; a colliding pid under a reused reaper pid. Limit, excluded and named: a pid reused within one tick (10 ms), by ns_last_pid or set_tid in one namespace, or across sibling pid namespaces under one key with no inv (three `unshare -Upf` all pid 1 in one tick).
Proof:     "Has the child left": waitid WNOWAIT reports its zombie, which only this token can reap (single-threaded, its parent, SIGCHLD reset to SIG_DFL at main 1493), so its pid and /proc/<pid>/stat stay its own until the END is written. "Is this START mine": the start time, fixed by the kernel at fork and changed by no process, read by the child of itself and by its parent of the zombie, both rebased to the initial time namespace. "Is this /proc mine": /proc/self/stat's pid equals getpid(), and the child's line shows state Z and field 4 equal to getpid(); otherwise no start=, and the tracer falls back to ppid.
Split:     One track, the first of the four. It writes the field, `_closes`, `trace_end` and the walk, which the other three extend.
Question:  none. The START split also lifts UX-133's same-parent reuse limit for hook records that carry start=; the Outcome measures the hook's added per-exec read.
```

## Attacks

Breaker design pass, 2026-12-06 (probes in /tmp/claude-0/ux1904-design/; R = reproduced, r = reasoned).

- **Medium, R** — field 22 shifts with the reader's time namespace: a child under `unshare -T --boottime 100000` read 10105531, its reaper 105531. Both writers subtract `/proc/self/timens_offsets`' `boottime` x CLK_TCK. Guard: the probe reads one start on both sides.
- **Medium, R** — pre-existing: a parent dying between two execs splits one process at today's ppid split (pid 5546, ppid 5545 then 1, one start). `start=` on both STARTs decides alone; a missing `start=` is unknown, never different. Guard: equal-start chain with two ppids is one record, exec_chain 2.
- **Medium, R** — comm can hold `) R 1 2`: parse field 22 after the last `)`; a failed parse writes no `start=`, never 0. Guard: a program renamed `x) Z 1 2` then killed keeps one start.
- **Medium, r** — 32-bit `long` saturates after 248.5 days of ticks: `strtoull` into `uint64_t` in both writers. Guard: `2147483700` parses unchanged.
- **Medium, R** — dtlto's `waitid(P_ALL, WNOWAIT|WNOHANG)` then `waitpid(-1)` can reap another zombie: reap exactly `si.si_pid`, zero it before the call, test it rather than the return. Guard: three backends exit in one tick, three reap ENDs, none twice.
- **Medium, R** — a core dump is `CLD_DUMPED` (si_code 3): treat it as `signal:N`. Guard: `kill -ABRT` with cores on reads `signal:6`.
- **Low, R** — the token reads `/proc/<child>` from a foreign /proc (`unshare -Upf`, no `--mount-proc`): self-check first, require state `Z` and field 4 = getpid(). Guard: no `start=` there.
- **Low, R** — one tick across pid namespaces is reachable (three `unshare -Upf --mount-proc` all pid 1, start 106058). Name it in the Invariant's limit, or add the pidns inode. Guard: two pid namespaces, same element, no inv, two records.
- **Low, R** — `start=` before `src=` stops today's `_parse_event_head`: write `src= exit=` before `start=`. Guard: the general parser keeps start, src and cmd.
- **Low** — the hook's UX-1564 cut path carries `start=`: guard a 9000-byte element.
- **Low** — back-compat: examples/01, examples/06 and the dtlto fixtures pair record for record as on the base.
- **Low, R** — SIGCHLD under `SIG_IGN` makes waitid ECHILD; token main's `SIG_DFL` (1493) holds. Guard: a token exec'd with SIGCHLD ignored still writes its reap END.

## Outcome (round 208, 2026-12-06) — 🟢 Done

**Premise:** held - a reap END closed two processes' STARTs as one record, 1.125 s across both.

### The gap, measured

`r7.py <tree>`: the r7 shape with C1 killed, under `unshare -Urpf --mount-proc` (`ns_last_pid` 199 twice), the
hook, `bga-token` and tracer all from one tree; pid 201's lines and records. Base `8a0d214bd`:

```text
START pid=201 ppid=200 ts=2657.422645169 element=e.bst inv=s argv=whole cmd=sh -c sleep\x200.6;\x20kill\x20-9\x20$$
START pid=201 ppid=200 ts=2658.524748617 element=e.bst inv=s argv=whole cmd=/usr/local/bin/python3 -c import\x20os;\x20o
END pid=201 ppid=200 ts=2658.547849550 element=e.bst inv=s src=reap exit=0 argv=unread cmd=
{'cmd': '/usr/local/bin/python3 -c import os; os._exit(0)', 'open': False, 'exec_chain': 2, 'end_source': 'reap', 'duration_s': 1.125}
```

### After

```text
START pid=201 ppid=200 ts=2658.813620177 element=e.bst inv=s start=265881 argv=whole cmd=sh -c sleep\x200.6;\x20kill\x20
START pid=201 ppid=200 ts=2659.916806516 element=e.bst inv=s start=265991 argv=whole cmd=/usr/local/bin/python3 -c impor
END pid=201 ppid=200 ts=2659.940139077 element=e.bst inv=s src=reap exit=0 start=265991 argv=unread cmd=
{'cmd': 'sh -c sleep 0.6; kill -9 $$', 'open': True, 'exec_chain': 1, 'end_source': None, 'duration_s': None}
{'cmd': '/usr/local/bin/python3 -c import os; os._exit(0)', 'open': False, 'exec_chain': 1, 'end_source': 'reap', 'duration_s': 0.023}
```

C1 open, C2 closed by reap, no record spans both. The guard: 329 passed, 2 skipped (examples/01 and 06 are not in
this tree: "no real capture in this tree"); the dtlto fixtures pair as on the base (a pinned projection digest).

The hook's added read, per exec (`readcost.c`, hook.c's `read_start` in-process, 20000 calls, three runs): 4.69,
4.32, 4.41 us; `strace -f -c /bin/true` under the hook: 63 syscalls on the base, 70 here (2 openat, 2 read, 2
close, getpid). End to end, `execcost.c` (fork+exec of `/bin/true`, 21 alternating rounds of 200): base median
1247.3 us/exec (1121.0-1450.0), here 1271.9 (1144.3-1716.5) - inside the spread; the 4.4 us is 0.35% of it.

### Mutations verified red and reverted (12)

| # | mutation | reddened |
|---|---|---|
| M1 | `_closes` compares ppid alone (the start check removed) | the seeded walk: 71 failed of 302 |
| M2 | `reap` reads the start after the `waitpid` | the live start probe: 1 failed |
| M3 | `child_start` reads `/proc/self` | the live start probe (the token began 5 ticks before its fork): 1 failed |
| M4 | the hook's timens subtraction removed | the boottime probe: 4 failed |
| M5 | the token's timens subtraction removed | the boottime probe, token inside: 2 failed |
| M6 | dtlto reaps `waitpid(-1)` after the waitid | the one-tick probe: 6 failed of 8 rounds |
| M7 | the cut head drops `start=` | the 9000-byte element: 1 failed |
| M8 | `_splits` reads ppid alone | the whole guard file: 297 failed of 329 (the walk, the r7 unit and live, the equal-start chain) |
| M9 | `CLD_DUMPED` not read as a signal | `kill -ABRT` with cores: 1 failed |
| M10 | the hook parses after the first `)` | the `x) Z 1 2` comm: 1 failed |
| M11 | `_closes`: a start missing on one side reads as different (`if began != ended:`) | the whole file: 2 failed of 329 |
| M12 | `_splits`: a start on either side decides (`or`) | the whole file: 1 failed of 329 |

M3 survived the first draft: the token forked its child in its own start tick, so its own start equalled the
child's (the Invariant's one-tick limit); the probe now execs the token 50 ms after its pid began. M6 reddened 1 of
10 runs at the Decision's three backends and 4 of 10 at eight, so the probe runs eight backends, eight rounds.

Review (verifier): M11 and M12 survived the first guard (327 green); two one-side-unread cases were added.
