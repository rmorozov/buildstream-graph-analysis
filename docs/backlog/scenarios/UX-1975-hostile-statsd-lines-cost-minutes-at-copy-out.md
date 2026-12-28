# UX-1975: a hostile recc statsd file in the bind costs half a minute of copy-out per file

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the breaker's code pass 2 on round 208 (recc lane), 2026-12-06; scratch b2* under the lane session's scratchpad | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_recc_line_moves_its_own_counter.py`

**Invariant:** copy-out work is linear in the bytes a sandbox wrote.

## Motivation

One 16 MiB bind file of 4095-character lines repeating `recc.action_cache_hit,:1` took `write_sidecar` 36.98 s against 1.85 s for a valid 16 MiB file. Files are capped in size but not in number.

## Decision

```text
Route:     With UX-1972's parser and UX-1993: the known names of a line are found once, and each step of the pass ends past all
           it read. A sandbox reaches one file (UX-1987), so one is read per sandbox.
Rejected:  A byte budget over the capture: a real recc build of 900,000 compiles writes 330 MB, and would lose counts.
           Giving a line up after 8 cuts: with no rescan it bounds nothing, and its mutation stayed green.
Proof:     Eight hostile 16 MiB files within 2x of a valid 16 MiB.
```

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (and its tracer glue). Input classes: the reproduction above; the
UX-1808 fixtures, which must not move.

## Attacks

None beyond UX-1972's.

## Required Fix

Bound the per-line work (stop scanning a line past its first unparsable fragment) and the number of statsd files read per sandbox.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

The 16 MiB hostile file reads within 2x a valid one; a mutation removing the bound reddens a timing-free work counter.

## Outcome (session, 2026-12-23)

**Premise:** held, up to 32 s for 16 MiB at the base.

### After

CPU seconds of `parse_statsd` for one 16 MiB file of each shape in `HOSTILE`,
`tests/unit/test_a_recc_line_moves_its_own_counter.py`, one line repeated; `valid` is its `RECC_LINES`. Base is main `9e0bfe06b` with
that test file copied in. Python 3.13, 4-core container:

```text
$ PYTHONPATH=. python3 - <<'PY'
import time
from tests.unit import test_a_recc_line_moves_its_own_counter as t
for name, line in {"valid": t.RECC_LINES.format(t=""), **t.HOSTILE}.items():
    lines = (line + "\n").splitlines(True) * ((16 << 20) // (len(line) + 1))
    start = time.process_time()
    t.recc_cost.parse_statsd(lines)
    print(f"{name:14} {time.process_time() - start:6.2f} s", flush=True)
PY
                  here     base
valid            1.08 s   1.14 s
glued            1.13 s  24.34 s
glued_tags       1.13 s  19.06 s
open_tags        0.30 s  26.39 s
torn             0.58 s   0.66 s
cuts             0.32 s  30.74 s
one_far_value    0.34 s  32.20 s
values_no_end    0.47 s   0.15 s
names            0.18 s   0.22 s
```

The slowest is 1.05x the valid file, under the 2x asked.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| M1 | names searched each step | `test_a_hostile_file_costs_about_what_a_valid_one_does` |

### Deviation from the Required Fix

The guard reads CPU time against a valid file (under 6x, for a shared runner's noise), not a counter of steps: the counter stayed green under a scan
repeated inside a step.
