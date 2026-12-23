# UX-2355: an admission arm hung for 82 minutes on the grant fixture

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-2211` | **Found by:** lane Q's reading, bga-bench run 50519651313, job `probe (grant)` cancelled at the 90 min timeout (CodSpeed x64, 2026-12-19) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`graviton_arms.sh grant` (examples/21, `--builders 32`, 9800 lines) printed ten arms in 6.5 minutes, each 37-50 s, then
printed nothing from 18:07:52 until the job was cancelled at 19:30:33. The next arm was repeat 3 of `auto-adm`
(`BGA_ADMISSION=1`, the ranked Broker); its first two repeats read 49.94 s and 49.63 s with `admit 8 wait 23 s` and
`rss_unsettled` 113-115. The arms' logs are in the run's `arms-grant` artifact, which the session proxy cannot download.
The head carried round 231's controller change (`UX-2140`), which leaves a Broker run's own_demand off; whether the
hang is that change or older is unknown.

At 1800 lines it did not recur: bga-bench run 50666980132 (main eb924277f, x64) ran `auto-adm` 3 of 3, walls
14.79 / 14.89 / 14.99 s against off 11.07 / 10.27 / 10.16 s, `admit 8`, `rss_unsettled` 22 each.

### A cause (round 245, 2026-12-22)

The Broker lends to every element with a decision row, and the shim writes that row before it is admitted. So the
whole pool can sit in the proxy of a sandbox that waits for one token. Real `Pool` and shims, a fake `bwrap`, 15 s bound:

```text
width 8, 2 elements   6/6 hung, 0 admitted, proxies {'e0.bst': 7}, vault 0, pool 7
width 4, 2 elements   2/6 hung      width 8, 16 elements   4/6 hung
```

The driver is `hang.py`, its command in `UX-2211`'s `### Reproduce`; a second set of 18 read 2/6, 3/6 and 6/6.
The pool is at `ceiling - 1`, so the controller adds nothing and the wait has no end. The cancelled run's own ledger is
unread, so this is a cause that fits, not that run's proven one. `UX-2211`'s Decision removes the order that allows it.

## Decomposition

surfaces: `tools/jobserver/broker.py`, `tools/jobserver/admission.py`, `tools/jobserver/controller.py`
guards: the grant fixture's admission arm completes, base and head, N repeats
gap: an admission run on examples/21 can wait forever
track: judgement: read the artifact's `auto-adm-3.log`, then reproduce in a container at 1800 lines

## Required Fix

Name the wait that never ended and make it end, or fail loudly, within a bound.

## Out of Scope

The admission arm's 33% loss on the same fixture (a reading, `UX-2141`'s Outcome).

## Acceptance Test

Ten consecutive `auto-adm` builds of examples/21 complete; a wait past its bound ends the run with a named cause.

## Outcome (round 248, 2026-12-23)

Closed by `UX-2611`, not by its Acceptance Test: the arm that hung is gone. `BGA_ADMISSION=1` now exits 2 before a build
starts, so no capture can wait on an admission token. The hang was reproduced (12 of 18 above) and has a cause that fits;
the cancelled run's own ledger was never read. `graviton_arms.sh grant` runs `off`, `auto` and `patched`.

No mutation of its own: the code is deleted, and `UX-2611` holds the refusal's table.
