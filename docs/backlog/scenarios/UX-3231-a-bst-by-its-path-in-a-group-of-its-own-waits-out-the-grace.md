# UX-3231: a `bst` by its path in a group of its own waits out the grace

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-3232 | **Found by:** round 285, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Medium:** `tools/bst_run_wrapped.py` · signal

**Guard:** `tests/unit/test_a_bst_a_script_runs_by_its_path_stops_cleanly.py`

## Motivation

`bga capture run -- s.sh`, where `s.sh` runs `timeout 600 /path/bst build` or `set -m; /path/bst build &`: `bst` leads or joins a group
that the script's SIGINT does not reach, and no shim records it. One Ctrl-C waits 12.2 s of a 12 s grace, 300 s by default, and the SIGTERM
after it costs the summary (real BuildStream, main `3958633f6`).

Round 285 told such a `bst` itself: 0.3 s, with the summary. It was taken out again, for two reasons:

- On a terminal the SIGINT is a question, and unanswered it leaves the jobs stopped for ever (`UX-3232`), where main ends them.
- A script that forwards its Ctrl-C (`trap 'kill -INT $p' INT`) gave its `bst` two.

## Decomposition

surfaces: `_Stop.look`, `_Stop.tell` in `tools/bst_run_wrapped.py`
input classes: `timeout`, `set -m`; a terminal and none; a script that forwards the signal, at once and late; a reader in the same group
gap: a stop knows whom the group's signal reaches, not whom the script tells itself

## Decision

```text
Route:     at SIGINT a stop also notes each `bst build` by its path in another process group of the script's session (`_Stop.apart`), but none at a
           Ctrl-C where bga's stdout or stderr is a terminal: `bst` asks there, and one more SIGINT is an answer. After HEARD_S
           it is told alone, unless SIGINT is blocked in it, as BuildStream does from its first on: then its script told it. The stop waits for it,
           and for one in the script's own group whose shell died, as for a recorded build (`_Stop.stays`). One with a `bst` below it is a wrapper of
           that name (`_Stop.wraps`, kept for the stop, and a fork that shares its arguments is none): not told.
Files:     tools/bst_run_wrapped.py, tests/unit/test_a_bst_a_script_runs_by_its_path_stops_cleanly.py
Mutation:  tell at once; drop the SigBlk look; drop the wait; tell a wrapper; tell on a terminal
Class:     product
Invariant: one Ctrl-C is one SIGINT to each `bst` of a script, whoever sends it
Proof:     the kernel's own words on that `bst`: SigBlk, its process group, the script it interprets
```

BuildStream 2.8.2 `Scheduler.terminate` blocks SIGINT for good, and `_interrupt_event` returns once terminated, so a forward after ours is harmless too.

## Attacks

First pass, on `e72b7c8b2`; 1-3 also with BuildStream 2.8.2.

1. Medium, main too, kept after attack 10: `timeout 600 bst build` on a terminal is not told at a Ctrl-C, because it asks.
2. Medium, main too: `bst build & wait` got SIGTERM 10 ms after its SIGINT, its shell dead. The stop waits for it now (`stays`).
3. Medium, kept: `trap '' INT; timeout 60 bst build` completed a 4 s build on main and is stopped now. Without `timeout` main stops it too, and a longer
   build was killed at the end of the grace: a stop of a capture is a stop of its builds.
4. Low, kept: any script file named `bst` in a group of its own counts as one. The path is all there is to go by.
5. Suspect: BuildStream blocks SIGINT for a moment as it starts too, and was taken for told. It is looked at again now.

Second pass, on `95293eb00`, with BuildStream 2.8.2.

6. High: a shell wrapper named `bst` without `exec`, under `timeout` or `set -m`, passed for the shim that tells its `bst`: that one heard nothing, for the
   whole grace. Only bga's own shim passes a SIGINT on now.
7. Low: one that was already stopped (SIGSTOP) held the stop for the grace. It is not waited for now; the sweep continues it.

Third pass, on `f952a991d`, the architect's version, with BuildStream 2.8.2.

8. High: a script on a terminal that forwards its Ctrl-C had its `bst` ask, and bga's own SIGINT 1 s later was the answer: the build ended while the user
   typed `q`. One with stopped jobs was not told again, until attack 10.
9. Main's behaviour, kept: a `bst` in a session of its own, and one the script comes to after the Ctrl-C, are not told.

The verifier, on `9b1bfbb44`, with BuildStream 2.8.2; main right each time.

10. High: attack 8 again while `bst` fetches a source, which it does in a thread: no job is stopped, so nothing says that it asked. None is told at a
    Ctrl-C on a terminal now, as on main. That costs a build under `timeout` there the grace, as on main.
11. Medium: a wrapper named `bst` was told once the `bst` below it had ended, and its cleanup was cut. It stays a wrapper for the whole stop now.
12. Low: `timeout 60 bst artifact checkout` was cut, and a background `bst` that ignores SIGINT for good was waited for through the grace. Only a
    `bst build` is told or waited for now, and not one that ignores the signal still.

Fourth pass, on `24979aa19`, with BuildStream 2.8.2: no High.

13. Medium: `bst artifact checkout x --directory build` under `timeout` counted as a build, for that word was looked for anywhere: it was cut. The
    subcommand is read now, as the shim reads it (`bst_subcommand`).
14. Low, kept: a wrapper named `bst` under `timeout` whose own `bst` has not begun or has ended before the Ctrl-C, or that runs itself again with the
    same arguments, is told as the build. The path is all there is to go by.

## Required Fix

A `bst` by its path in another group of the script's session hears one SIGINT, from the script or from bga, off a terminal at least.

## Out of Scope

A `bst` in the script's own group (`UX-2963`); a step that is no `bst`.

## Acceptance Test

Both scripts off a terminal, one SIGINT: exit within 5 s, one SIGINT at `bst`, its summary in the log. The forwarding script: one SIGINT.
On a terminal: nothing in state T, and one SIGINT for a script that forwards its own. A mutation that tells it without the terminal's check reddens the last (container).

## Outcome (round 304, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

Real BuildStream 2.8.2, 4 CPUs, three elements building; one SIGINT to the capture, off a terminal (`ACT=2 GRACE=6 r.py TREE timeout`, `path_m`, `fwd`; `TTY=1`):

```text
                                              main dd13dd959              here
`timeout 600 /path/bst build`, a grace of 12  12.1 s, no summary          1.4 s, the summary (a grace of 5)
`set -m; /path/bst build &`, a grace of 6     6.1 s, no summary           1.4 s, the summary
a script that forwards its Ctrl-C             0.3 s, the summary          0.3 s, the summary; one SIGINT
on a terminal, `timeout`, one Ctrl-C          the grace, no question      the same (`UX-3521`)
on a terminal, forwarded, `q` typed           the jobs end, then quits    the same, while it fetches too
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| told at once; `SigBlk` not looked at | `test_one_its_script_tells_is_not_told_twice` |
| not waited for; not noted in another group | `test_one_in_a_group_of_its_own_hears_one_sigint` |
| one that blocks SIGINT as it starts taken for told | `test_one_that_blocks_the_signal_as_it_starts_is_told_after` |
| a wrapper of its name told; forgotten once its `bst` has ended | `test_a_wrapper_of_its_name_is_not_told_beside_the_group`; `test_a_wrapper_of_its_name_cleans_up_after_its_bst` |
| told at a Ctrl-C on a terminal | `test_one_its_script_told_that_asks_is_not_told_for_an_answer` |
| any step of `bst` told, or any with the word `build`; a deaf one waited for | `test_what_is_no_build_that_heard_is_left_as_it_is`, `test_who_a_stop_looks_after_by_its_path` |
| a stopped one waited for | `test_a_stopped_one_is_not_waited_for` |
| a wrapper taken for bga's shim | `test_one_in_a_group_of_its_own_hears_one_sigint` |
| noted at SIGTERM too | `test_who_a_stop_looks_after_by_its_path` |

### Deviation from the Required Fix

The guard's bound is 15 s
for a loaded runner, the container's figures are above. A script that ignores SIGINT and runs `bst` under `timeout` has that build stopped at a Ctrl-C, which on main ran on for the grace.
