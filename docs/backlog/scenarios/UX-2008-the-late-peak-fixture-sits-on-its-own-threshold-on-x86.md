# UX-2008: the late-peak fixture sits on its own threshold on x86, so its shape check passes or fails by rounding

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** CodSpeed x64 run 47901139210, `latepeak` leg (2026-12-07) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open, no guard named yet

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

## Outcome
