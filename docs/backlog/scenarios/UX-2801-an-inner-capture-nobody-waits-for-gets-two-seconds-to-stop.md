# UX-2801: an inner capture nobody waits for gets two seconds to stop

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 260's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Low:** `tools/bst_run_wrapped.py` · signal

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

A script runs `timeout 600 bga capture run ... -- a.sh &` and `wait`; `a.sh` runs `bst` by its path, which needs 5 s to stop. One Ctrl-C ends
the script at once, so the outer capture's sweep sends SIGTERM and 2 s later SIGKILL, though it had said "waiting up to 300s". A `bst` found
through PATH is waited for. On main the same `bst` is left running. Round 241's line under the same path and class is a different defect.

## Decomposition

surfaces: `_Stop.ended` in `tools/bst_run_wrapped.py`
inputs: an inner capture in the background and in the foreground, its `bst` by path and through PATH
gap: `_Stop.running` holds the shims' records and not the captures that `ask` signalled

## Decision

```text
Route:     A stop waits for each capture it has asked as for each recorded build, in each of its stages, and asks at SIGTERM
           too. A capture that ignores SIGINT, as one in a script's background does, is asked by SIGTERM: its own stop then
           begins with a SIGINT to its build. A shim inside two captures takes SIGINT back, so the ask reaches a `bst`
           behind any number of them. A capture that is stopped (SIGSTOP, SIGTTOU; not by a tracer) hears nothing: it is not waited for, and
           its `bst` is told directly. A SIGTERM within 1 s of the end of a stop's own grace is no second Ctrl-C: the grace of
           the capture around it ran out beside it.
           An inner capture whose script hears no SIGINT and has nothing to stop is left to the sweep after 1 s.
Rejected:  Adding inner captures to the recorded builds: a build's whole tree is ended with it, an inner capture's is its own.
           A longer sweep for all: a stray process that ignores SIGTERM would hold up every Ctrl-C.
Files:     tools/bst_run_wrapped.py
Size:      15
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  the asked captures not waited for; SIGINT to one that ignores it; no ask at SIGTERM; a shim that keeps SIGINT ignored
Class:     product (R4)
Invariant: One counted Ctrl-C is at most one signal to each `bst`, and a capture that was asked has the grace or the next one.
Proof:     "does it ignore SIGINT": the kernel's `SigIgn` of that process, read when the signal is sent.
```

## Attacks

Breaker, on the design and its prototype (opus, 2026-12-23), **new Highs: 0** here (`UX-2683` holds the pass).

1. **Medium · signal** - a stopped inner capture in the background held a Ctrl-C for the whole grace, its `bst` told nothing. A: the
   Route's last sentence.
2. **Low · ordering** - a background `bst` hit while it loads prints no summary, as one in the foreground. Accepted.
3. No `bst` got two signals for one press in 19 layouts: `nohup`, `setsid`, `timeout`, traps, three deep.

Pass 2, on the code (head 8419c4806), **new Highs: 0** here:

4. **Medium · ordering** - at the end of the grace the outer capture's SIGTERM ended the 30 s of the inner one's own SIGTERM step
   at once, and `bst` was killed 0.2 s after it. A: the Route's last sentence. One capture and its shim did the same on main.
5. **Medium · signal** - a shim that is itself stopped passes nothing on, and holds a Ctrl-C for the grace: main's too, `UX-2961`.
6. **Low · signal** - an inner capture stopped at the press and continued after it tells its `bst` a second time. Accepted.

Pass 3 (head 947319a0a), **new Highs: 0**, all three answered:

7. **Low · ordering** - the user's own Ctrl-C within 1 s of the grace's end was swallowed with the outer capture's SIGTERM. A: only a
   SIGTERM is.
8. **Low · signal** - a SIGHUP after the grace of a stop no signal began never counted. A: the same.
9. **Low · unrun-mode** - an inner capture under `strace -f` read as stopped, and was not waited for. A: a tracer's stop is a moment.

CI, Ubuntu 26.04, 3 of 3 runners on head b10ef508b:

10. **High · unrun-mode** - under `bga capture run ... &` a script that runs no `bst` inherits SIGINT ignored, so the inner stop's SIGINT
    ended nothing and the outer one now waited out the whole grace. GNU `timeout` gives the signal its default back, and the guard's
    cells had one in between; 26.04's does not. A: once the outer script has ended and nothing recorded runs, an inner capture whose
    script has had nothing in its group that hears SIGINT for 1 s is left to the sweep, as each was on main after 2 s.

Pass 4, on the first answer to 10 (head 3b628f688, SIGINT put back to its default for the script), **new Highs: 0**:

11. **Medium · signal** - the script's `tee` died of the SIGINT too: real `/path/bst build | tee` held 12.1 s of a 12 s grace, 0.3 s on
    main. A: that answer dropped for the one above; 0.3 s with the summary, 2 layouts.
12. **Medium · signal** - `/path/bst build & wait` lost its `bst` mid-stop. A: the same.
13. **Low · signal** - a direct `bga capture run ... -- bst build &` hit while `bst` loads waits out the grace, on main too. A: 21's.

Pass 5, on the second answer (head 19d49a424, that SIGTERM from every capture in the background), **new Highs: 0**:

14. **Medium · signal** - `setsid -w bst build | tee`: the script and `tee` ended under a `bst` that still stopped. A: a recorded build is
    waited for.
15. **Medium · signal** - `setsid -w /path/bst build` left running after 1.2 s, and **Medium · ordering** - `bst build; sleep 3; next` cut
    after 1.4 s, both finished on main. A: 10's.

Pass 6, on the third answer (head 89e3d9238, the SIGTERM only from a capture inside another), **new Highs: 0**:

16. **Medium · signal**, twice - the same two cuts when the inner capture alone was stopped, or the outer one was in the background too:
    main sweeps nothing there. A: the outer capture decides, not the inner one, and only where main swept.
17. **Medium · identity** - an inner capture whose parent shell was gone waited 12.3 s of a 12 s grace. A: the outer one's records say
    which are inside it, no ancestor does.

Pass 7, on the fourth answer (head b31b5670a, the outer capture reads the script's whole session), **new Highs: 0**:

18. **Medium · signal** - `timeout 60 sleep 25` in the script: `timeout` has a handler and a group no signal of the stop reaches, 10.3 s of
    a 10 s grace. A: only the script's own group is read.
19. **Medium · ordering** - a step left in the script's session cost a capture that wrote its report the report. A: past its script's end a
    capture is waited for.
20. **Medium · ordering** - real `/path/bst build` hit while it loads: 12.3 s of a 12 s grace, 2.2 s on main with `buildbox-run` left at 2 of
    3 delays. Not answered: the inner stop's own defect, `UX-2963`.

Pass 8 (head 2665db3e4): nothing new; 18 and 19 gone. CI's `suite (3)` on 89e3d9238, about 1 run in 100 here, 0 in 51 on main:

21. **Medium · ordering** - each shim in the background took SIGINT back, so a stop went on to a `bst` that had only just begun to hear,
    and that hangs on one then; main tells it 1 s after it can. A: only a shim inside two captures takes it back, and
    a direct `bst` is told late too, as a recorded one. 2's lost summary is back: real `bst &` hit at 0 to 0.35 s, 4 of 4.
    `bga capture run ... -- bst build &`, hit at 0 to 0.2 s: 1.4 to 1.9 s with the summary; main 12.1 s of a 12 s grace.

CI, Ubuntu 26.04, on f64971886, where only a shim that was an inner capture's `bst` took SIGINT back:

22. **Medium · ordering** - the inner capture's own shim heard the stop only at SIGTERM, and its SIGINT to the outer capture's shim, whose
    grace had run out, was a second Ctrl-C: `bst` killed in its 3 s stop. A: each shim inside two captures takes SIGINT back. The guard
    file passes under a `timeout` that keeps SIGINT ignored, as 26.04's does, too (119 passed).

Found by its guard: a SIGINT that comes as `sh` forks its next step waits for that step (1 run in 100, one capture or two). The
2 s sweep hid that for a background capture; now the grace or the next Ctrl-C ends it, as in the foreground.

## Required Fix

The stop waits for each inner capture it has asked, under the same grace as a recorded build.

## Out of Scope

An inner capture killed by `kill -9` (`UX-2683`).

## Acceptance Test

The script above with a fake `bst` that takes 5 s to stop: it ends as stopped, with its summary; a mutation that does not wait for the
asked capture reddens it (container).

## Outcome (round 269, 2026-12-23) — 🟢 Done

**Premise:** held. Round 260 thought a `bst` found through PATH was waited for; its inner capture was swept all the same.

### The gap and the close, measured

BuildStream 2.8.2, an inner capture in the script's background, one Ctrl-C to the outer; a fake `bst` that needs 4 s to stop:

```text
                                       main                                     here
real bst, `timeout 600`, plain `&`     inner capture swept by the outer one     exit 130 after 0.4 to 0.5 s, nothing swept
fake bst, 4 s to stop                  killed after 2 s, no summary             "stopped", its summary in the log
both graces run out at once            bst killed 0.2 s after its SIGTERM       bst has the 30 s of its SIGTERM step
```

The plain `&` of the first row, in the project of `UX-2683`'s script:

```sh
# in the same project: a script that leaves a capture in its background, one Ctrl-C to the outer capture
printf '#!/bin/sh\nbst --builders 3 --option secs 20 build all.bst\n' > a.sh
printf '#!/bin/sh\npython -m bga.cli capture run --wrapped-log ../i.log . ../i.json -- ./a.sh > ../iout 2>&1 &\nwait\n' > w.sh
chmod +x a.sh w.sh; export PYTHONPATH=$TREE
setsid python -c 'import os, signal, sys; signal.signal(2, signal.default_int_handler); os.execvp(sys.argv[1], sys.argv[1:])' \
  python -m bga.cli capture run --wrapped-log ../log . ../o.json -- ./w.sh > ../out 2> ../err &
until [ "$(grep -c 'START   Running commands' ../i.log 2>/dev/null)" = 3 ]; do sleep 0.2; done
kill -INT $!; wait $!; echo "exit $?"; grep -h "left running" ../err || echo "nothing swept"
```

```text
main c1e836e6a   exit 130; bga: ended what the capture had left running: python (10838)
here             exit 130; nothing swept
```

The Acceptance Test, `python -m pytest -n 4 tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py -k nobody_waits_for`:

```text
main's tools     6 failed
here             6 passed
```

### Mutations verified red and reverted

Each is one edit of `tools/`, then `python -m pytest -n 2` over the whole guard file; each red (not waited for: 7 failed):

```text
who is waited for   the asked captures not at all; a stopped one too; a traced one not
who is told         a stopped capture and not its `bst`; SIGINT to one that ignores it; one in the script's group left out; at SIGINT
                    alone; its `bst` at SIGTERM as well; one that catches SIGTERM alone taken for none; a shim that keeps SIGINT ignored
who is given up     no one; one with a `bst` by its path; one past its script; one of two; one with a capture in it; a `bst` whose
                    shim is gone; none for a handler out of the script's group
who is told late    a direct `bst` not at all; none, each shim taking SIGINT back;
                    a shim whose capture is in another's script
what is a press     the end of a stop's own grace; every SIGTERM; no signal in the second after a grace
```

### Deviation from the Required Fix

Wider: a capture that ignores SIGINT is asked by SIGTERM, a shim in a script's background takes SIGINT back, and the end of a stop's own
grace is no second Ctrl-C. A stopped inner capture is not waited for.
