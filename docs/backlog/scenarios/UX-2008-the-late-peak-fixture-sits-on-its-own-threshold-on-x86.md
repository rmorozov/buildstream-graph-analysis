# UX-2008: the late-peak fixture sits on its own threshold on x86, so its shape check passes or fails by rounding

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CodSpeed x64 run 47901139210, `latepeak` leg (2026-12-07) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** `tests/unit/test_the_new_jobserver_shapes_hold_their_property.py::TestTheProjects::test_the_latepeak_leg_checks_below_its_lowest_reading`

## Motivation

`examples/check_shape_property.py late-peak <log> giant.bst 4` on the x64 leg's three repeats:

```text
latepeak 1: off FAIL ... cc1_peak=169MB late_peak=677MB(lto1) ratio=4.0  k=4
latepeak 2: off OK   ... cc1_peak=168MB late_peak=677MB(lto1) ratio=4.01 k=4
latepeak 3: off OK   ... cc1_peak=168MB late_peak=677MB(lto1) ratio=4.01 k=4
```

The fixture's lto1 peak is 4.0x its largest cc1 on this toolchain and host. The property the leg exists to exercise
is a coin toss there, and the walls (off 20.9 s, autocap 21.9 s) can't say whether a late peak was present.

## Decomposition

surfaces: `examples/17-late-peak-giant/` (the lto1 sizing)
guards: the shape check itself, at a margin
gap: the fixture is calibrated to k, not above it
track: judgement

## Required Fix

Size the late peak to at least 5x the largest cc1 on both arches, so `k=4` holds with margin.

## Out of Scope

The memory gate's behaviour under a late peak: `UX-1134`'s rows.

## Acceptance Test

The latepeak leg's three repeats read ratio >= 4.5 on x64.

## Outcome (round 212, 2026-12-11) — 🟢 Done

**Premise:** falsified in part — the fixture cannot be sized to 5x: lto1's peak tracks the largest late
function, and so does that unit's own `-flto` cc1.

```text
$ gcc 13.3.0, examples/10's generate.sh, peak RSS of the process tree (this container)
plain cc1, 20000 lines         151 MB
late_k 4: -flto cc1 150 MB     lto1 681 MB   4.5x
late_k 8: -flto cc1 288 MB     lto1 1266 MB  4.4x
late_k 4, 6 units (not 4)      lto1 681 MB   (peak is per function, not per link)
late_k 4, link at -O1 / -O2    lto1 681 / 682 MB
```

Restores: the leg's shape check sits below every reading, not on one: `graviton_arms.sh` checks `late-peak` at
K 3 against x64's lowest 4.0, and a guard holds K at most 0.8x that reading.

| Mutation | Guard |
|---|---|
| K back to 4 | red: `assert 4.0 <= (0.8 * 4.0)` |

### Deviation from the Required Fix

The check moves under the fixture rather than the fixture over the check: at -O0 the ratio caps at ~4.5x whatever
`late_k`; a bigger late peak needs another generator (an inlining link), not a size.
