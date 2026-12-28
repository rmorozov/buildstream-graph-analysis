# Round 269 - builds that outlive the program that watched them (lane S)

Run on 2026-12-23 on `claude/project-thread-e52awl`, base main `cdebc236c`, main `c1e836e6a` merged in. Ruslan chose lane S from the
fourth robustness batch.

```text
closed        UX-2683 (a killed shim leaves its build running), UX-2801 (an inner capture gets 2 s to stop)
filed         UX-2960, UX-2961 (Low, on main too), UX-2962 (Low), UX-2963 (Medium, on main too)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

BuildStream 2.8.2, 4 CPUs, three sandboxes running when the signal comes:

```text
                                         main                             here
shim killed, the script exits 0          exit 0 beside a running build    exit 1, nothing left
shim killed as a Ctrl-C stops the build  6 sandbox processes left         nothing left
Ctrl-C, a capture in the background      swept, no orderly stop           exit 130 after 0.4 to 0.5 s, nothing swept
```

For a user this changes: a capture whose own `bst` was killed under a script exits 1 where the script exits 0, and says why; a Ctrl-C
waits for a capture the script left in the background as it waits for the build.

## The gates

- **Design**: one breaker pass, two new Highs. A pid and start time as the sign of life gave way to a lock that the kernel gives back.
- **Code**: three breaker passes. The first found a new High (a refused lock read as a death, a healthy build ended), the second two
  Mediums and four Lows in the answers, all fixed; the third found nothing new.
- **Verifier**: one, on opus. Four holds: a grace cut from 300 s to 2 s when `timeout -k` killed the shim, red lint and record gates, and
  a guard that passed for another reason.
- **CI**: one new High, on Ubuntu 26.04 alone: a background capture's script that ignores SIGINT held a Ctrl-C for the whole grace. Every
  cell here had GNU `timeout` in between, which resets the signal. The first answer cost `bst ... | tee` its orderly stop (breaker, two
  Mediums), the second cut steps that main lets finish (three Mediums), and so did the
  third (three more). The last leaves the choice to the outer capture, where main itself cut in; one Medium is `UX-2963`.
  A second red, a race of 1 in 100: a background shim passed the stop to a `bst` that had only just begun to hear; now it is told as on main.
  A third, on 26.04: a nested shim that stayed deaf counted a grace's end as a second Ctrl-C.
  A fourth, on one storm seed under load, is the storm's own: a SIGINT that comes inside an import's weakref callback is printed and dropped
  by Python, so of the next SIGINT and SIGHUP, 0.5 ms apart, either names the status. Forced, 129 came in 7 of 350 runs on main, 3 of 350 here.
- **Not run**: a copy-on-write filesystem that refuses a write in place when it is full; the container has none.
- **Guards**: 38 of 102 cells in the guard file are red on main's code.
- **Mutations**: 55, each red but one, which is equivalent (`UX-2683`'s Outcome).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2683 | design pass: two new Highs, four Mediums; the pid gave way to a lock | 156k | 31 | 21.2 m | $2.21 |
| breaker | opus-5-6 | high | UX-2683 | first code pass: one new High, two Mediums; answered or filed | 148k | 35 | 18.7 m | $2.01 |
| verifier | opus-5-6 | high | UX-2683 | four holds, all answered | 110k | 35 | 32.5 m | $1.50 |
| breaker | opus-5-6 | high | UX-2683 | second and third code passes: two Mediums and four Lows fixed, then nothing new | 281k | 34 | 18.4 m | $2.78 |
| breaker | opus-5-6 | high | UX-2801 | the first answer to CI's High: two Mediums, answer replaced; one Low filed | 96k | 18 | 9.6 m | $1.06 |
| breaker | opus-5-6 | high | UX-2801 | the second and third answers to CI's High: three Mediums each; the fourth: three, one filed | 651k | 44 | 80.6 m | $4.95 |
| session | opus-5-6 | unknown | UX-2683 | two rows shaped, built three times over, falsified and closed; three filed | 538k | 144 | 158.6 m | $11.03 |

## Breaker Lows

- low · `tools/bst_run_wrapped.py` · ordering · stops · a shim killed after its `bst` ended and before it says so gives exit 1 · `kill -9 of the shim within 1 ms of the build's end`
- low · `tools/bst_run_wrapped.py` · ordering · interrupt · a direct `bst` whose handler comes up between the read of its mask and the signal is told twice · `a 1 s pause forced between the two`
- low · `tools/bst_run_wrapped.py` · signal · interrupt · an inner capture stopped at the press and continued after it tells its `bst` twice · `kill -STOP, Ctrl-C, kill -CONT`
- low · `tools/capture_owner.py` · ordering · interrupt · a signal between `leave` and the exit hook replaces the status the first one decided (`UX-2965`) · `SIGTERM in main, SIGINT as main returns: -2`
