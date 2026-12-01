# UX-1486: SIGTERM left the capture's scratch, vault and proxies behind, and nothing named the signal

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-679, UX-849 | **Blocks:** — | **Found by:** the jobserver corner-case scenario doc, 2026-12-01 (Ruslan's thread) | **Serves:** every jobserver capture stopped from outside | **Topic:** jobserver | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_an_interrupted_capture_leaves_no_fifo.py`

## Motivation

The vault FIFO (`jobserver`) and the per-element proxies live under the
capture's `.bga/tmp/trace-*/bind/`, removed by `capture_scratch`'s
`finally`. SIGINT unwinds that; SIGTERM, Python's default, does not.

## Required Fix

`run_traced_build` turns SIGTERM into the Ctrl-C unwind for its own
duration (`_sigterm_is_an_interrupt`), and the interrupt messages and
exit status name the signal (`130` SIGINT, `143` SIGTERM). A SIGKILL
cannot clean up; the next capture takes a fresh `mkdtemp` scratch, so
it never meets the stale FIFO.

## Out of Scope

`tools/jobserver/pool.py` and `_common.sh`: no change needed there.
Sweeping dead captures' scratch directories (disk, not correctness).

## Acceptance Test

`python -m pytest -q -p no:randomly tests/unit/test_an_interrupted_capture_leaves_no_fifo.py`

## Outcome

The gap measured (fake `bst` sleeping in `build`, `--jobserver 4 --plan`,
signal sent at 15 s; before the fix, the guard's output):

```text
INT : rc=130 "Interrupted. Analyzing..." (no signal named); FIFOs after: none
TERM: rc=143 stderr "Compiling the trace hook..." only; scratch dirs
      trace-log-*/ cpu-samples-*/ left in .bga/tmp (killed, no unwind)
KILL: rc=137; scratch dirs left in .bga/tmp
assert 'SIGINT' in err ; assert 'SIGTERM' in err  -> 2 failed, 2 passed
```

The close measured:

```text
$ python -m pytest -q -p no:randomly tests/unit/test_an_interrupted_capture_leaves_no_fifo.py
4 passed in 2.4s
$ python -m pytest -q -p no:randomly tests/unit -k "interrupt or 130 or troubleshooting or walkback or raw_log"
140 passed, 1 skipped
```

Mutation table (code, not test):

| mutation | reddened | printed |
|---|---|---|
| drop `@_sigterm_is_an_interrupt` | `...names_the_signal[15]` | 1 failed, 3 passed |
| `capture_scratch` keeps the scratch (no `rmtree`) | `[2]`, `[15]`, `...after_a_sigkill_starts_clean` | 3 failed, 1 passed |
| `capture_scratch` uses a fixed directory name | `...after_a_sigkill_starts_clean` | 1 failed, 3 passed |

Premises that were false: `close_jobserver` is not what removes the FIFO
on an interrupt (mutated away, 4 passed) - the scratch `rmtree` is; and
there is no stale-FIFO sweep to remove, the next capture's fresh
`mkdtemp` is what makes it start clean.
