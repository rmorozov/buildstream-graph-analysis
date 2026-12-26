# UX-2804: a Ctrl-C as a script starts a long step waits out the grace

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** main's Python 3.14 job on `f09e5fe24`, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3773; the guard is that row's

## Motivation

dash drops a SIGINT that comes while it starts a command: the step never hears it, and the script stops only once the step ends. No bga is
involved. `lost_int.py`, on dash 0.5.12, sends the group one SIGINT at a random moment after the script's mark and looks 30 ms later:

```python
import os, random, subprocess, sys, tempfile, time
body, low, high, n, lost = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), 0, 0
end = time.time() + 18
while time.time() < end:
    mark = tempfile.mktemp()
    p = subprocess.Popen(["dash", "-c", body], env={**os.environ, "M": mark}, start_new_session=True)
    while not os.path.exists(mark): pass
    at = time.perf_counter() + random.uniform(low, high)
    while time.perf_counter() < at: pass
    os.killpg(p.pid, 2); time.sleep(0.03); n += 1; lost += p.poll() is None
    if p.poll() is None: os.killpg(p.pid, 9)
    p.wait(); os.unlink(mark)
print(f"{lost} of {n} lost: {body!r}")
```

```text
$ python3 lost_int.py ': > $M; sleep 5; :' 0 0.0008
97 of 541 lost: ': > $M; sleep 5; :'
$ python3 lost_int.py ': > $M; while :; do /bin/true; done' 0.002 0.03
0 of 373 lost: ': > $M; while :; do /bin/true; done'
$ python3 lost_int.py "sh -c ': > \$M; exec sleep 5'; :" 0 0.0008
0 of 519 lost: "sh -c ': > $M; exec sleep 5'; :"
```

A loop loses none, since each short command ends by itself; nor does a step that makes the mark itself, as the test's now does.

Under a capture the same script holds the stop for the whole grace, 300 s, though no `bst` runs. It says so, and a second Ctrl-C ends it
with nothing left. A `Cell` whose script's step catches its first SIGINT and becomes `sleep 40` by exec:

```text
1 Ctrl-C: still waiting 8.0s
   waiting up to 300s for the build to stop and print its summary; interrupt again to end the wait
2 Ctrl-C: 130 2.3s left [] bst ran False
```

A terminal's own Ctrl-C is that same signal to the group.

## Decomposition

surfaces: `_Stop.signal` and `_Stop.tell` in `tools/bst_run_wrapped.py`
inputs: a step that lost the signal, a cleanup that the script's own `trap` started, a `bst` in the group
gap: the group is signalled once, and nothing looks for a member that did not hear it

## Required Fix

A step that lost the first SIGINT is told again, and a cleanup command that a `trap` started just after it is not: at the grain of a start
time, 10 ms, the two look alike, and both have SIGINT at its default.

## Out of Scope

A script or a step that ignores SIGINT.

## Acceptance Test

A step made to lose its first SIGINT ends within seconds of one Ctrl-C, and a trap's cleanup of 3 s runs to its end; a mutation that tells
every member again reddens the second (container).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3773`](UX-3773-a-ctrl-c-or-a-closed-terminal-is-lost-doubled-or-held-for-the-whole-grace.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
