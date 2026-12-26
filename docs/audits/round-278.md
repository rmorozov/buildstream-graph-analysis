# Round 278 - the CPU of the sandbox daemons, read right (lane D2)

Run on 2026-12-23 on `claude/project-thread-02on7t`, base main `18af04dee`. Ruslan chose lanes K, D2 and C from the robustness
batch; this is D2, the follow-on to round 271, in `tools/sandbox_daemons.py` alone.

```text
closed        UX-3005 (a wrapped buildbox-fuse), UX-3006 (a zombie parent), UX-3007 (a name changed in the last gap),
              UX-3120 (a child that could not be listed)
filed         UX-3120 (Medium, closed here), UX-3121 (Low)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

BuildStream 2.8.1, 4 CPUs, one element that writes 30,000 lines; the last three rows are built cases:

```text
                                                       main                         here
buildbox-fuse run by a shell wrapper                   fuse -, unread 0             fuse 0.79 s, all of it the element's
casd dies, then the fuse it left                       unread 0.30 s -> 0.01 s      0.30 s -> 0.30 s
a child of casd that no read could list                unread 0                     unread not known
a sandbox renamed before the last read, a 0.3 s child  unread 0                     unread 0.30 s
```

For a user this changes: where `buildbox-fuse` is started by a wrapper, its CPU is on the element that caused it, and `unread_us` is
an upper bound at teardown and after a failed read too.

## The gates

- **Guards**: `test_a_daemons_bound_follows_who_reaped_whom.py` plays 3,000 random histories of processes that start, burn, rename, die
  and are reaped between the sampler's own reads. Every cell but one is red on main's code: a renamed `sh`, which main follows too.
- **Code**: two breaker passes, no new High. The first found that a casd whose main thread had left read as dead (Low), and two older
  gaps, both closed here. The second found that the answer to that Low let init's reaping through while a casd dies (Medium, 2 of 34
  kills); the answer was taken out and the Low is a case of `UX-3121`.
- **Mutations**: 17 in the four Outcomes, all red. One line that no mutation could redden was removed.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3006 | two code passes: no new High; one new Low and two older gaps, then a new Medium in the answer to the Low, taken out; UX-3120 and UX-3121 filed | 95k | 18 | 34.9 m | $1.54 |
| session | opus-5-6 | unknown | UX-3005 | four rows built, falsified and closed; two filed | 241k | 50 | 39.3 m | $4.28 |

## Breaker Lows

- low · `tools/sandbox_daemons.py` · identity · wrong-element · a child's CPU is taken from its first parent, whoever reaped it · `SIGCHLD ignored in casd: 0.40 s missed, unread 0`
- low · `tools/sandbox_daemons.py` · failed-write · slow · rows pile up in memory once the samples file refuses one · `/dev/full, 100,000 fuses: 57 MB`
- low · `tools/sandbox_daemons.py` · failed-write · wrong-figure · a second casd the search could not read leaves a number for the bound · `its stat failing on every tick: unread 0, 7 faults`
- low · `tools/sandbox_daemons.py` · ordering · wrong-figure · a sandbox that execs between its child's stat and its listing is followed · `real bwrap, a forced pause: unread 0.59 s, truth 0`
