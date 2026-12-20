# UX-2141: does grant order ever cost: a giant beside a wide non-critical sibling

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** UX-2016's Decision (round 217, 2026-12-11) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; a reading, its Acceptance Test names the arms

## Motivation

`UX-2016` found grant order cannot matter on examples/13: the giant is the only token client. Grant order costs only
where two token clients share a short pool and one of them is on the critical path. No fixture has that shape, so
`UX-2142` (ranked grants) has no reading to stand on.

## Decomposition

surfaces: a new `examples/21-grant-order` fixture (a giant plus a wide sibling off the critical path, both joined), a
`graviton_arms.sh` mode
guards: none; a reading
gap: no fixture has two token clients at builders > cores
track: judgement — the fixture's shape

## Required Fix

A fixture (`examples/21-grant-order`) and an arms mode (`graviton_arms.sh grant`) that read off, auto (with `UX-2140`),
auto with `BGA_ADMISSION=1` and auto with `--bst-patch jobserver` (the patch refuses admission, so it is its own arm;
under it the scheduler competes with the giant's make for every released token, so grant order is live there), 3
interleaved repeats each, with the giant's span, peak and effective width per arm.

## Out of Scope

Building ranked grants (`UX-2142`).

## Acceptance Test

The four arms pasted in the Outcome with the giant's width; a loss is a gap beyond the arms' own min-max spread.

## Outcome (round 231, 2026-12-19) — 🟢 Done

**Premise:** held. Under `auto` grant order costs the giant: it shares the pool with the wide sibling (effective width
5.8 against off's 7.2, span 12.8 s against 10.5-10.7 s, +20 %, outside both spreads), though the wall does not move on
this fixture. Under the patch the giant keeps off's width; the admission arm loses 33 %.

### The gap, measured

`UX-2016` (round 217): examples/13 has the giant as its only token client, so grant order cannot matter there. The
gap this reading needs is a fixture with two token clients at builders > cores (`examples/21-grant-order`, the giant
plus a wide sibling off the critical path); none existed before this round.

### After

Readings on bga-bench, CodSpeed x64 Ryzen 9950X, 8 of 16 vCPUs, head 3faba4d4f; giant span / peak / effective width,
wall in seconds; 3 interleaved repeats each (`graviton_arms.sh grant`, examples/21, `--builders 32`, GRANT_LINES 9800):

```text
off       wall 39.23 37.13 37.43  head 0.9 0.5 0.5  giant 10.7/8/7.2 10.6/8/7.2 10.5/8/7.2  wide 6.2/8/6.8 5.9/8/6.8 5.8/8/6.9
auto      wall 36.96 36.84 36.64  head 1.9 2.0 1.9  giant 12.8/8/5.8 12.8/8/5.8 12.8/8/5.9  wide 14.5/7/2.2 14.1/7/2.3 13.7/6/2.4  rss_unsettled 37
auto-adm  wall 49.94 49.63        head 2.5 2.5      giant 21.5/6/3.2 21.2/6/3.3  wide 15.6/7/2.3 15.9/7/2.3  admit 8 wait 23 s  (repeat 3 hung, job cancelled)
patched   wall 39.03 39.12        head 2.1 2.2      giant 10.7/8/7.2 10.5/8/7.2  wide 6.0/7/6.2 6.0/7/6.2
```

Wall against off (median of 3 off, median of 3 auto, mean of 2 for patched and auto-adm; arithmetic by the closer
from the rows above):

| arm | wall vs off median 37.43 s | off min-max | arm min-max | beyond spread? |
|---|---|---|---|---|
| auto | -1.6 % | 37.13-39.23 | 36.64-36.96 | no (faster) |
| patched | +4.4 % | 37.13-39.23 | 39.03-39.12 | no |
| auto-adm | +33 % | 37.13-39.23 | 49.63-49.94 | yes |

Verdict: the wall shows no loss for auto (-1.6 %) or patched (+4.4 %, of which about 1.6 s is head, `UX-2354`). The
giant's width does: under `auto` the pool's 8 split giant 5.8 / wide 2.2 (off 7.2 / 6.8, each make oversubscribing), so
the critical-path element runs 2.2 s longer; the wall hides it only because examples/21's tail is 0.3 s and `off` pays
for 2 x 8 jobs on 8 cores. Under the patch the giant keeps 7.2. Ranked admission (`BGA_ADMISSION=1`) loses 33 %
(49.6-49.9 s against 37.1-39.2 s), giant width 3.2. So `UX-2142` (ranked grants) now has a reading to stand on for the
stock `auto` arm: a giant-width loss of 1.4, which a fixture with a longer critical tail would turn into wall.

### Mutations verified red and reverted (0)

None. The Guard stays `none`: this is a reading, and it adds no guard.

### Deviation from the Required Fix

auto-adm and patched have 2 repeats, not 3: auto-adm's repeat 3 hung at admission (`wait 23 s`) and was cancelled at 90
minutes; filed as `UX-2355`. patched has 2 repeats too: it runs after auto-adm in each repeat, so the hang stopped patched-3 before it started; both spreads are read on 2.

```text
make push-check: not run for this reading (no code change; the bookkeeping gate is the session's step 7)
CI on the pull request: none for a reading
```
