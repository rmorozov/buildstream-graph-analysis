# UX-2216: the patched single pool is read against off and today's auto

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2213 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The patch is an intervention; it earns a place beside `--jobserver auto` only with a reading. Today's numbers:
`11-serial-giant` auto −19% at bst defaults, `13-mixed-graph` auto at 32 builders 182 s against 143.6 s off at 8,
admission worse (202/217/203 s) (`docs/guides/jobserver.md`).

## Decomposition

surfaces: `examples/11-serial-giant`, `examples/13-mixed-graph`, the CodSpeed x64 workflow in bga-bench,
`docs/guides/jobserver.md`
guards: none new; the arms' notices carry wall, peak width and cores busy
gap: no reading of a single pool serving builders
track: after UX-2213 (and UX-2211); arms off, auto, patched, three interleaved repeats

## Required Fix

Three arms on both examples, three interleaved repeats, on CodSpeed x64: `off` at the guide's builders, `auto` at
the guide's builders, `patched` at builders = cores. Read peak width and cores busy first, wall second.

## Out of Scope

A default change; the 16-core owner host (`UX-1280`).

## Acceptance Test

The table of the three arms per example with run ids pasted into the Outcome (CodSpeed x64).

## Outcome (round 225, 2026-12-19) — 🟢 Done

**Premise:** held — the patched single pool earns no wall on either example at 8 cores; it holds the ceiling and
spends more host CPU.

`graviton_arms.sh patched` on CodSpeed x64 (Ryzen 9950X, the job's 8 of 16 vCPUs), main `9169d0e06` + this round,
bga-bench run 50434144593; `off` and `auto` at the safe cap (2), `patched` at builders = cores (8), three
interleaved repeats, 9800-line giants; medians from `tools/patched_arms.py`:

```text
example arm      peak  busy  wall s  cpu s (3 repeats)
giant   off         8  3.23   33.58  112 108 109
giant   auto        8  3.13   35.48  112 112 111
giant   patched     8  3.19   35.30  113 112 112
mixed   off         8  3.27   48.40  160 159 158
mixed   auto        8  3.27   49.84  163 163 163
mixed   patched     8  4.28   48.88  210 207 210
```

Peak first: every arm holds the giant at 8 on 8 CPUs, patched included. The rehearsal on `d73bb0cfc` (run
50274209033) read the patched giant at peak 16 and filed `UX-2252`, which round 224 closed; this run is its
after. Cores busy: patched raises the mixed graph from 3.27 to 4.28 for +31% host CPU at the same wall
(48.88 s vs 48.40 s off) and identical giant work (`cc1` 65-67 s every arm). On 11-serial-giant the three arms
are one chain and patched reads +5.1% against off, at auto's wall. Both examples finish in under a minute on
these cores, so a gain past the noise needs the owner's 16-core leg (`UX-2250`).

| Mutation (the reader, `test_the_patched_reading_counts_slot_seconds_outside_the_sandbox.py`) | Reddened |
|---|---|
| `Running commands` not subtracted from the slot | 3 of 4 |
| no midnight wrap | 1 |
| a `patched` arm without the live line accepted | 1 |
| an unstamped log accepted | 1 |

### Deviation from the Required Fix

`off` runs at the guide's builders (the safe cap, 2 on 8 CPUs), not BuildStream's defaults, as the row words it.
