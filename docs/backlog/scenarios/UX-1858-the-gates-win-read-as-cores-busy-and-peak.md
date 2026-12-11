# UX-1858: the gate's win, read as cores busy and peak

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-1856 | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Owner, 2026-12-11 (decision D3): the cgroup backstop stays report-only. Revisit with this row's numbers. The 16-core arm runs through `UX-2017`.

The gate is an intervention, so it has to show what it buys, read as peak and cores busy, never wall
(`docs/design/continuous-build-improvement.md`).

## Decomposition

surfaces: an example element, `examples/…/arms.sh`, the fdsdk census (`jobserver_escapes`)
guards: 4 and 16 cores, gate on and off, 3 repeats; the fdsdk field capture before and after
owner run: the 16-core arm lands as a `gate` mode of `graviton_arms.sh` (arms `off`, `on`); `tools/owner_reading.py` runs it once the usage line names it (`UX-2017`)
gap: no arm compares gate on against off
track: judgement

## Decision

```text
Route:     A new example, examples/20-forced-width: three elements that each force -j8 by one spelling (Makefile
           `MAKEFLAGS += -j8`; UX-1846 `--eval=MAKEFLAGS+=-j8`; UX-1848 `'MAKEFLAGS=-j$$(N)' N=8`), each running 64
           CPU-bound `burn` jobs of about 1 s (a shell arithmetic loop, so cores busy reads the jobs and not sleep),
           and each printing `make --version` into its build log. arms.sh runs `bga capture run --jobserver auto
           --jobserver-capacity $((nproc/2)) --builders max(1, nproc/8)`, gate on and gate off
           (`BST_TRACE_JSGATE=off`, the switch UX-1856 ships), interleaved off,on x REPEATS (3), cold caches.
           The capacity sits below the cores, so an escape takes cores the pool never granted and cores busy can
           tell the two arms apart. check_gate.py reads per repeat: the most `burn` processes alive at once per
           element, from the raw log's START/END (the hook); the pool's ceiling, from the capture's jobserver block,
           never from arms.sh's arguments; the sampler's `cpu_busy_cores` p95 and max; the control rows whose cause
           is `busy_over`, as a count and as a share of control ticks; and the max PSI cpu `some avg10`, reported
           only, `absent` where the host has no PSI. census.py reads two fdsdk captures taken at one ref,
           gate off then on: minted pools by class (reason, minter program, numeric / unlimited / unknown width),
           with their count and descendant CPU-seconds. The gate-on table is design section 2's residue, priced. A
           row whose CPU was not measured for every descendant is shown as partial and left out of the sum. A class
           no row can name (lld or ThinLTO threads behind a driver) is printed as "not priced". Readings: 4 vCPU on
           CI (a ci.yml step on push to main), 16 cores on CodSpeed Graviton (codspeed-probe.yml, a `gate` leg of
           graviton_arms.sh), fdsdk on real-project-capture.yml dispatched twice. Each host is compared only with
           itself.
Rejected:  wall clock (the jobserver's signal is peak and cores busy, not time); capacity = cores, as auto has by
           default (both arms saturate at nproc busy, so p95 cannot separate them: section 5's noise floor); Plane 1
           `peak_concurrency` (it counts elements, not jobs: the wrong population); a fixed pool (no controller
           runs, so no `busy_over` rows exist); "before" taken from an older fdsdk capture (both the tree and the
           fdsdk ref move); a 4-core reading set beside a 16-core one (a comparison across machines, UX-418); this
           container (`which bst bwrap` finds neither); CPU-seconds read as the gate's saving (the gate moves
           concurrency, not work; CPU-seconds price only the residue).
Files:     examples/20-forced-width/{project.conf, elements/{all,makefile,eval,expand}.bst, files/Makefile.in,
           arms.sh, check_gate.py, census.py, README.md} (new); examples/README.md (the table, one row);
           examples/11-serial-giant/graviton_arms.sh (1-27 the header line, 36-60 a `gate` MODE that execs
           ../20-forced-width/arms.sh); .github/workflows/ci.yml (after 2158: a step beside 18-jobserver-leak's,
           `if: github.event_name == 'push'`, arms then check then the mutation leg, one ::notice::);
           .github/workflows/real-project-capture.yml (138-145 a `gate` input, 210-212 env and REF_MODE `_nogate`
           suffix, 500 the switch exported beside `--jobserver`); tests/unit/test_the_gates_win_is_read_as_peak_and_cores_busy.py (new)
Size:      460 (two tracks: 370 and 90)
Guard:     test_the_gates_win_is_read_as_peak_and_cores_busy.py drives check_gate.py on small arm fixtures and
           claims these exits. 0 only when, on every repeat, each escaping element's gated job peak is <= the pool,
           gated busy p95 + 1 <= ungated p95, and gated busy_over < ungated. 1, naming the element and its peak,
           when a gated peak is above the pool. 2 ("no contrast") when the ungated busy_over is under 10 rows, when
           an arm has fewer than 20 host samples, when no element escapes ungated (an element whose ungated peak is
           <= the pool is left out and named, with its make version), or when the arms' host fingerprints (nproc,
           CPU model, kernel) differ. census.py: the off/on tables at fixed CPU sums, and a partial row is never
           summed. In CI the arms' check must exit 0, and the mutation leg must exit 1.
Mutation:  the gate left out of LD_PRELOAD in the gated arm (BST_TRACE_JSGATE=off on both arms): check
           exits 1, peak 8. In the unit test: the p95 claim without its +1 core margin passes a fixture 0.4 cores
           apart (red); the host fingerprint ignored passes mixed hosts (red); a partial row summed (red).
Class:     product (R4, R5): the gate's win, read as the jobserver reads it
Invariant: none. The row writes an example, readers and workflow inputs, no state another process shares. The
           gate's off switch is UX-1856's line in the shim, so this lane writes nothing under tools/native_trace/.
Proof:     none (no systems code)
Split:     two tracks, run in parallel: A, the example, arms.sh, check_gate.py, the unit test, the ci.yml step and
           the graviton leg; B, census.py and real-project-capture.yml's input. Once both merge, the session
           dispatches the three readings and pastes them in the Outcome.
Question:  none
```

Depends on UX-1856 shipping `BST_TRACE_JSGATE=off`, which omits `jsgate.so` from `LD_PRELOAD` under
`--jobserver`. That is UX-1856's own mutation, "the shim omits the gate". If UX-1856's Decision names no switch, the
line comes back to this row. It is one line in `bwrap_shim.py`, and it makes this a systems lane: Proof, then the
breaker. The header's `**Reading:** container` becomes `ci`: this container has neither bst nor bwrap.

## Required Fix

An example element that forces `-j8` and carries the `UX-1846`/`UX-1848` spellings, plus `arms.sh` with the gate on and
off, on 4 and 16 cores. Then the fdsdk census of minted pools by class and their CPU, before and after.

## Out of Scope

The cgroup backstop (design §7, Ruslan's call).

## Acceptance Test

Gated: peak <= the pool, and on each of 3 repeats both `cpu_busy_cores` p95 and the `busy_over` row count are below
the ungated arm's. The residue in design §2 has a number, in CPU-seconds. Mutation: the gate left out of
`LD_PRELOAD` (the arm's peak reads 8).
