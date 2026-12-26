# UX-1858: the gate's win, read as cores busy and peak

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-1856 | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** runner:bst-examples

**Guard:** test_the_gates_win_is_read_as_peak_and_cores_busy.py

## Motivation

Owner, 2026-12-11 (decision D3): the cgroup backstop stays report-only. Revisit with this row's numbers. The 16-core arm runs through `UX-2017`.

The gate is an intervention, so it has to show what it buys, read as peak and cores busy, never wall
(`docs/design/continuous-build-improvement.md`).

## Decomposition

surfaces: an example element, `examples/…/arms.sh`, the fdsdk census (`jobserver_escapes`)
guards: 4 and 16 cores, gate on and off, 3 repeats; the fdsdk field capture before and after
owner run: the 16-core arm lands as a `gate` mode of `graviton_arms.sh` (arms `off`, `on`); `tools/owner_reading.py` runs it once the usage line names it (`UX-2017`)
gap: no arm compares gate on against off
track: mechanical

## Decision

```text
Route:     examples/20-forced-width: three elements force -j%{width} by one spelling each (Makefile `MAKEFLAGS +=
           -j%{width}`; UX-1846 `--eval=MAKEFLAGS+=-j%{width}`; UX-1848 `'MAKEFLAGS=-j$$(N)' N=%{width}`), 64 CPU-bound
           `burn` jobs each, the make version in a traced argv. arms.sh picks WIDTH as the first of 8/16/32/64 strictly
           above nproc (8 on 4 vCPU, 32 on 16 cores) and refuses a host with nproc >= 64. The pool's ceiling is <= nproc,
           so every forced width is above anything the pool can grant. It runs `bga capture run --jobserver auto
           --jobserver-capacity $((nproc/2)) --builders max(1, nproc/8)`, gate off (`BST_TRACE_JSGATE=off`) and on,
           interleaved off,on x 3, cold caches. check_gate.py guards one contrast per repeat, the job peak.
           Ungated: an element escapes when its peak (most `burn` alive at once, from the hook's START/END) is > the
           report's `jobserver_pool.ceiling`. Gated: each escaping element's peak is <= max(seed, pool_max) + 1,
           all three read from the gated arm's own `jobserver_pool` (make's implicit slot plus the tokens it holds).
           Each repeat also prints, without gating: cores-busy p95 and max, `busy_over` as count and share of ticks,
           and PSI cpu `some avg10` max. They do not gate because the controller withdraws only unread tokens: under
           a saturating make the gated pool holds at its seed (live PoolController, ceiling 4, capacity 2, seed 3:
           peak 4, pool [3,3,...], busy_over 58/59), so a correct gate keeps nproc busy like the escape does.
           census.py: two fdsdk captures at one ref, gate off then on, minted pools by class, count and CPU-seconds;
           partial rows are counted and left out of the sum; "not priced" for threads. Readings: 4 vCPU (ci.yml on push),
           16 cores (graviton_arms.sh `gate`), fdsdk (real-project-capture.yml x2). Each host is compared with itself.
Rejected:  the gated peak against `capacity` (a correct gate runs max(seed, pool_max) + 1 > capacity: the sim's
           arm exits 1); cores-busy p95 or busy_over as a gate (both saturate in both arms, see Route); a typed low seed
           to make p95 separate (it reads the seed this row picks, not the gate at the setting users run; unmeasured);
           WIDTH fixed at 8 (on 16 cores 8 < ceiling 16: no escape) or first rung >= nproc (on 16 cores it equals the
           ceiling, and a grown pool reaches it); WIDTH > nproc/2 (enough against capacity, not against max(seed,
           pool_max) + 1, which can reach the ceiling); wall clock; Plane 1 `peak_concurrency` (elements, not jobs); a fixed pool;
           an older fdsdk capture as "before"; 4 and 16 cores compared together (UX-418); this container (no bst, bwrap).
Files:     examples/20-forced-width/{project.conf, elements/{all,makefile,eval,expand,toolchain}.bst, files/job/Makefile.in,
           arms.sh, check_gate.py, census.py, README.md}; examples/README.md; examples/stage_cpp_toolchain.sh;
           examples/11-serial-giant/graviton_arms.sh; .github/workflows/{ci.yml, codspeed-probe.yml, real-project-capture.yml};
           .gitignore; tests/fixtures/forced_width/{capture.sh, makefile.trace, eval.trace, expand.trace} (recaptured, replacing
           gated/ungated/wide.trace); tests/unit/test_the_gates_win_is_read_as_peak_and_cores_busy.py;
           tests/unit/test_the_capture_takes_its_cuts_as_an_input.py (9 -> 10)
Size:      this amendment about 170 (check_gate.py 40, census.py 10, arms.sh/ci.yml 10, fixtures script 25, tests 85)
Guard:     test_the_gates_win_is_read_as_peak_and_cores_busy.py. Exit 0 when every repeat has an escaping element
           and each one's gated peak <= max(seed, pool_max) + 1, including the sim's arm (peak 4, pool 3, capacity 2,
           p95 equal to ungated, busy_over 58/59). Exit 1 with `FAIL gate: repeat N: <element> peak P over max(seed,
           pool_max) + 1 = B` when any single repeat (1, 2 or 3) breaks it. Exit 2 (no contrast) when there are fewer than 3 pairs, an arm has fewer than
           20 samples, no element escapes ungated (named, with its make version), elements or pools differ, or the hosts
           differ. census.py: a partial row (cpu None, or measured < descendants) is never in the sum; a missing
           cache_key_set refuses. CI: check exits 0; the mutation leg exits 1 and prints a matching FAIL line.
Mutation:  BST_TRACE_JSGATE=off on both arms (CI leg): exit 1, peak 8. Unit: bound read as capacity (sim arm red);
           failures over pairs[:1] (repeat-3 fixture red); a p95 gate restored (sim arm red); job key = pid (reused-pid
           fixture red); END before START dropped (out-of-order fixture red); partial by `is None` only (measured-count
           row red); census accepts a missing sha (red); CI leg as `test $rc -eq 1` only (missing-dir run red).
Class:     product (R4, R5): the gate's win, read as the job peak, with cores busy reported beside it
Invariant: none. The row writes an example, readers and workflow inputs; nothing under tools/.
Proof:     none (no systems code)
Split:     one track (this amendment), sonnet at high; then the session dispatches the three readings.
Question:  none
```

Depends on UX-1856 shipping `BST_TRACE_JSGATE=off`, which omits `jsgate.so` from `LD_PRELOAD` under
`--jobserver`. That is UX-1856's own mutation, "the shim omits the gate". If UX-1856's Decision names no switch, the
line comes back to this row. It is one line in `bwrap_shim.py`, and it makes this a systems lane: Proof, then the
breaker. The header's `**Reading:** container` becomes `ci`: this container has neither bst nor bwrap.

## Required Fix

An example element that forces `-j%{width}` (the first of 8/16/32/64 above nproc) and carries the `UX-1846`/`UX-1848` spellings, plus `arms.sh` with the gate on and
off, on 4 and 16 cores. Then the fdsdk census of minted pools by class and their CPU, before and after.

## Out of Scope

The cgroup backstop (design §7, Ruslan's call).

## Acceptance Test

On each of 3 repeats, every element whose ungated job peak is above the pool's ceiling has a gated job peak <= max(`seed`, `pool_max`) + 1. All three values come from that arm's `jobserver_pool`. Cores-busy p95 and max, the `busy_over` count and share, and PSI max are printed for both arms on every repeat and do not gate, because a correct gate holding the pool at its seed keeps the cores as busy as the escape does. The residue in design §2 has a number, in CPU-seconds, and partial rows are counted beside it, never in it. Mutation: the gate left out of `LD_PRELOAD` on both arms makes the check exit 1 with a `FAIL gate:` line naming the element and its peak (8 on 4 vCPU).

## Outcome (round 213, in progress)

### The 16-core arm (round 240, 2026-12-22)

`check_gate.py` on the owner's Ryzen 9 5950X (32 threads), pool ceiling 32, capacity 16, forced width 64, make 4.4.1:

```text
repeat   job peak ungated        gated      bound   cores busy p95    psi some avg10 max
1        makefile 64 expand 64   15, 13     15      32.00 -> 16.80    93.03 -> 1.60
2        makefile 64 expand 64   10,  8     15      32.00 -> 16.88    93.36 -> 1.64
3        makefile 61 expand 54    8, 15     15      32.00 -> 16.89    93.01 -> 1.61
```

Holds on 3 of 3. `eval.bst` peaked at 15 ungated, under the ceiling, so it is no contrast here. Still owed: the
4 vCPU reading pasted from CI, and fdsdk x2.

### Round 213

Partial. The instrument landed (`examples/20-forced-width`, `check_gate.py` job-peak gate, `census.py`). Its three
readings are not taken: 4 vCPU CI on push, the 16-core graviton `gate` leg, fdsdk x2. Status stays In Progress.

### Mutations of the instrument (as recorded in the Guard and Mutation lines above, lane B round 213)

| Mutation | Reddened |
|---|---|
| `BST_TRACE_JSGATE=off` on both arms (CI leg) | exit 1, peak 8 |
| bound read as capacity | sim arm red |
| failures over `pairs[:1]` | repeat-3 fixture red |
| p95 gate restored | sim arm red |
| job key = pid | reused-pid fixture red |
| END before START dropped | out-of-order fixture red |
| partial by `is None` only | measured-count row red |
| census accepts a missing sha | red |
| CI leg as `test $rc -eq 1` only | missing-dir run red |

### The last two readings, and the close (round 326, 2026-12-26)

**4 vCPU**, main's CI, run 51828186293, job 160296884464 (`bst-examples`, `aa8cbf58f`). Ceiling 4, forced width 8, bound max(seed 3, pool_max 2) + 1 = 4:

```text
repeat   job peak ungated             gated     bound   cores busy p95   psi some avg10 max
1        makefile 8 expand 8 eval 2   2, 2, 2   4       4.00 -> 2.19     95.17 -> 58.75
2        the same                     2, 2, 2   4       4.00 -> 2.17     95.07 -> 57.46
3        the same                     2, 2, 2   4       4.00 -> 2.19     96.11 -> 58.56
```

Holds on 3 of 3. The leg with the gate off in both arms exits 1: `FAIL gate: ... peak 8 over max(seed, pool_max) + 1 = 4`. `busy_over` barely moves (426 of 436 ticks, 429 of 437).

**freedesktop-sdk**, `real-project-capture.yml` on `e9256cf33`, `fdsdk_ref` `a5eb956a`, `components/libxml2.bst`, `jobserver=auto`, 4 vCPU, the same cache keys and 129,610
processes in both: run 51929245489 (gate off), run 51929247306 (gate on, `jobserver_gate` `staged`). `census.py OFF ON`, exit 0:

```text
reason                     minter   width     gate off -> gate on
sandbox over the ceiling   unread   unknown   2 pools, 0.0 CPU-s (2 partial, left out) -> 1 pools, 0.0 CPU-s (1 partial, left out)
residue (gate on, priced): 1 pools, 0.0 CPU-s (1 partial, left out)
```

So this project's build has nothing for the gate to win: no make in it minted a pool of its own, gate on or off, and none of its element logs (180 a run) shows a
`MAKEFLAGS` word on a make command line. The row left is one sandbox at 5 job slots over a ceiling of 4, for an instant, with no make to blame and no CPU to price.

**What the three hosts say together:** where a makefile forces its width, the gate brings the jobs from 8 to 2 on 4 vCPU and from 64 to 8-15 on 16 cores. Where none does, it
costs no row and no pool. The wall is not compared.
