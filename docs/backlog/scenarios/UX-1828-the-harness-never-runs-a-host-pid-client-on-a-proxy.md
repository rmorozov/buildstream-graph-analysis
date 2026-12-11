# UX-1828: the jobserver harness never runs a host-pid client on a proxy FIFO

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1721` | **Found by:** round 202's breaker (`defer_double.py`, /mnt/project-files/round-202-breaker/brk/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_the_walk_draws_a_host_client_on_a_proxy.py, tests/unit/test_each_breaker_find_replays_under_the_harness.py (the UX-2083 pin)

## Motivation

`spawn(element=None)` always reads the vault, so no seed puts an untagged host-pid holder on a sandbox's proxy.
The breaker's double refund (an untagged holder dying while its element's exit is deferred: vault 5, pool 4) lived
in exactly that gap while 4,050 seeds stayed green.

## Decomposition

surfaces: `Harness.spawn` and the client model in `tests/jobserver_harness.py`
guards: the walk with host-pid clients on proxies
gap: an actor the product meets the walk never draws
track: bounded

## Required Fix

The walk draws host-pid clients on proxy FIFOs.

## Out of Scope

A client in a third pid namespace.

## Acceptance Test

defer_double.py's schedule reached by a seed; `python3 -m tests.jobserver_harness 0 2000` 0 red at the head. Mutation: the round-202 fix to the audit skip reverted (a seed reds).

## Decision

The architect's, 2026-12-11, on main a9a73860, v3 after breaker passes 1 and 2 (brk213: no High open). Prototype diffs: (/mnt/project-files/laneC-round-214/laneC-protoA-v3.diff, /mnt/project-files/laneC-round-214/laneC-protoBC-v3.diff).

```text
Route:     `Harness.spawn(element=None, via=e)`: a host-pid client on a running element's proxy (fifo proxies[e], unit
           ("E", e)). The walk draws it; lets a reused unstamped host pid read another FIFO than its predecessor; maps a
           stale host pid to another element; books a foreign-FIFO client (ledger env, no pool env); and in a solo walk
           leaves a live or unvouched holder at stop. Every draw for these actors, `_next_move`'s included, comes from a
           second `random.Random(seed ^ K)`, so the pinned seeds keep their schedules.
Rejected:  the main stream (shifts 7362, 10808, 4924, 1009 - brk213 suspect); scripted repros alone (one window each).
Files:     tests/jobserver_harness.py (`spawn`, `_next_move`, the pid map, the stop, the kept-out signatures);
           tests/unit/test_the_walk_draws_a_host_client_on_a_proxy.py (new: each actor's counter > 0 over the tier's
           seeds, the pinned seeds' traces unchanged); `_SITES` (`_vouched`'s open becomes PAUSED)
Size:      100
Guard:     `python3 -m tests.jobserver_harness 0 2000` 0 red at the head, UX-2083's surplus kept out by its signature
           until that row lands; /mnt/project-files/round-202-breaker/brk/defer_double.py's schedule reached by a named
           seed; test_the_walk_interleaves_and_faults_every_paused_site green with `_vouched` PAUSED.
Mutation:  each fix of track A and B reverted in turn reddens a seed in 0-2000 (record it); one no seed reddens is named,
           its scripted cell stays its guard.
Class:     product (R4): the walk is the lane Invariant's guard
Invariant: the lane's (UX-1832), read by the walk's conservation oracle.
Proof:     none (harness only)
Split:     track D, after tracks A and B are merged.
Question:  none
```

## Attacks

The lane's two design passes are in UX-1832's `## Attacks` (brk213, 2026-12-11). This row's: pass 1 #8 (filed UX-2083) and the second-stream suspect; each answered in the Decision above or filed.

## Outcome (round 214, 2026-12-11) — 🟢 Done

**Premise:** held — `spawn(element=None)` read the vault only; no seed put a host pid on a proxy, a second hold on a
process, a make's own FIFO or a live holder at a solo stop.

### The gap, measured

```text
$ python3 -m tests.jobserver_harness 0 2000 --landed        # 7cf0426a0, before
0 red of 2000   kept out by signature: UX-1820, UX-1880, UX-1881        real 2m49.1s
$ <lane fix reverted>, hosts off (HOSTS_P=0), same seeds       # green where only a host draw reaches it
M3 2,25,57 | M4 612,706,1990 | M5 25,82,108,143 | M9 56,82 | M1 27 | M8 27: 0 red each
```

The lane's fixes of UX-1832/1834/1835 and the round-202 skip were guarded by scripted cells only; the walk was green
over 2000 seeds on `7f9703678` too (UX-1834's Outcome), and five of the six reverts below read 0 red at their seed without a host draw.

### After

```text
$ python3 -m tests.jobserver_harness 0 2000 --landed        # head, 2m33.5s alone (before 2m49.1s)
0 red of 2000   kept out by signature: UX-1820, UX-1880, UX-1881, UX-2083
$ python3 -m tests.jobserver_harness 0 2000 --release UX-2083     # the signature bites
6 red of 2000   25 345 775 ...  _repay refunded 1 for ('E', 'n.bst'), which lost 0
```

Every host draw is the second stream's (`Random(seed ^ 0x1DD3F)`): `_host_step` runs beside `step`'s draws and takes none
from `rng`; 28 of the tier's 100 seeds and 491 of 2000 draw host clients, and each of the 32 seeds some test names
(4235, 7362, 10808, 1009, ...; 4924 is red on base, UX-1833) has them off - the key is the first from 0x1828 that
leaves them so - and their traces equal 7cf0426a0's (digests in the guard). A host-off walk is the old one but for
one fault: `_vouched`'s open is PAUSED in `_SITES` and `RARE_P` faults it at 0.5 (as `_boottime_ticks`), where the old
walk parked there and drew against `FAULT_P`: seed 399 differs at step 237 (EIO for None) and equals 7cf0426a0's
trace once that fault is read as None (`d5dc8939ae31a930`). Over 0-2000: 3193 hosts on a proxy, 1079 on the vault,
2621 on a make's own FIFO, 2355 second holds of one process, 1445 reused host pids on another FIFO, 997 stale pid-map
names, 169 holders alive at their element's exit, 89 live holders at a solo stop, 5 dying at the final read's vouch,
28 audits meeting a dead untagged holder of a deferred exit. Reached by seed 56: `defer_double.py`'s schedule.

Oracle relaxations, each with a cell that reds without it: `_judge_final` reads balanced when vault + the live acquired
holders' tokens == pool (`a_live_vouched_holder_at_the_stop`); `report_check` names no live holder whose element's exit
paid it (`c.held > c.paid`: `a_holder_its_elements_exit_paid_reads_closed`); `readers_check`'s ceiling counts no token
of a make's own FIFO (`uncaught += booked`: `a_make_fifos_tokens_are_no_pool_tokens`); `_refunded` pays the holds that
read the refunded FIFO first, and names a refund into a proxy no owner read (the mutation cells).

### Mutations verified red and reverted (6 reds; 1 no seed reddens)

| # | mutation (broker.py) | first red seeds of 0-2000 | hosts off, same seed |
|---|---|---|---|
| M1 | UX-1832 running proxy hold refunded to the vault | 11 27 33 36 47 65 | 27 green; 11 33 36 47 red |
| M2 | UX-1832 `_exited` ignored (`own or src not in self._exited` -> True) | none in 3 sweeps | scripted straddle cell stays its guard |
| M3 | UX-1832 foreign close dropped (`kind == "foreign" or`) | 2 25 57 65 71 82 | 2 25 57 green |
| M4 | UX-1834 one run per scope (`_runs`: `if runs:`) | 612 706 1990 | all green |
| M5 | UX-1835 pid map before the row's fifo (`_source`) | 25 82 108 143 217 220 | 25 82 108 143 green |
| M6 | UX-1835 foreign fifo read as the vault | 2 25 57 65 71 82 | 2 25 57 green |
| M9 | round-202 skip: an untagged holder of an exited proxy refunded | 41 56 82 135 285 | 56 82 green |

M8 (`paid = False`) reds 11 27 30 32 36 41, but 32 36 41 also hosts off: not a gap this row closed. M7 (the
`kind == "element"` deferred skip) reds no seed: it needs a row with no `fifo`, an old client, which the walk does not draw.
M2: a straddle needs a vault hold, a proxy hold, the exit, a restart and a second proxy hold of one live process;
seeds 0-2000 never joined them (scripted: unmutated green, M2 `refunded 3 for ('E','a.bst'), which lost 2`).
Guard cells: `test_a_seed_reds_for_each_fix_of_the_lane_reverted` runs each of M1 M3 M4 M5 M6 M9 at its seed, reverted
red, fixed green, hosts off green.

Falsified guards (harness edited, file run): SURVIVE_P=0, STALE_P=0, the deferred counter, the exit paying no
live holder -> `every_host_actor_is_drawn`; `_host_move` or `_dies_at_the_vouch` on `self.rng` -> `takes_nothing_from_the_main_stream`;
a main-stream draw in `step` -> `a_pinned_walk_keeps_its_schedule[3]`; VIA_KEY moved -> `draws_no_host_client[259]`;
`vault + live` -> `vault`, `c.held > c.paid` -> `c.held`, no `uncaught += booked`, RARE_P 0.5 -> 0.05 -> their cells;
`_vouched`'s EIO read as True (audit.py) -> `..cannot_vouch_for_is_no_verdict`; `_dies_at_the_vouch` off or the RARE_P
entry removed -> `test_the_walk_interleaves_and_faults_every_paused_site`; the exit paying nothing -> the UX-2083 pin.

### Deviation from the Required Fix

`readers_check` compares no key an unlanded closing row sits beside a second hold of (UX-2084; seed 98 read it red);
the exit-status pin moved from seed 271, red on `7cf0426a0` too, to 757.

```text
$ python3 -m pytest -n 2 -q <the 33 harness files + tiers, register, loop, invariants>     # 3421 passed, 1 failed (271)
$ make lint                                                                               # clean
```
