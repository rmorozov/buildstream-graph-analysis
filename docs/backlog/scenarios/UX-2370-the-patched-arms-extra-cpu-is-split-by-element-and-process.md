# UX-2370: the patched arm's extra CPU is split by element and process

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2216 | **Found by:** UX-2216's Outcome (bga-bench run 50434144593), 2026-12-19 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** `tests/unit/test_the_patched_cpu_split_names_where_the_cpu_went.py`

## Motivation

`UX-2216` read `13-mixed-graph` patched at 210 s host CPU against 160 s off and 163 s auto, same wall, the giant's
`cc1` equal. Patched differs from off and auto in two things at once: the patch, and builders 8 against the safe
cap's 2. A gain at 16 cores would have to beat this cost, so it has to be named first.

## Decomposition

surfaces: `examples/11-serial-giant/graviton_arms.sh` (a `patchedcpu` mode), `tools/patched_cpu.py`,
`.github/workflows/codspeed-probe.yml` (its read step)
guards: the reader's split, its median, its two refusals, the `/proc/<pid>/stat` parse
gap: host CPU is one number per build; nothing says inside which element or process it went
track: one reading, CodSpeed x64

## Required Fix

Run `13-mixed-graph` with the builders and the patch apart: `off` and `auto` at the safe cap and at cores, `patched`
at cores, three interleaved repeats. Beside each build, sample every process's own CPU by command name. Split host
busy CPU into the elements' traced CPU (Plane 2's `binary_cost[*].measured_cpu_us`) and the rest.

## Out of Scope

Making the extra CPU go away; the 16-core owner leg (`UX-1280`); which `sh` burns it (`UX-2371`).

## Acceptance Test

The five-arm table and the per-command delta against `off`, with the run id, pasted into the Outcome.

## Outcome (round 232, 2026-12-19) — 🟢 Done

**Premise:** falsified — the +31% is the builder count, not the patch. `off` at 8 builders burns the same 210 s.

### The gap, measured

`UX-2216`, run 50434144593: mixed `off` 158-160 s, `auto` 163 s at builders 2, `patched` 207-210 s at builders 8.
One host-CPU number per build; the patch and the builder count moved together.

### After

`graviton_arms.sh patchedcpu` on CodSpeed x64 (Ryzen 9950X, the job's 8 of 16 vCPUs, safe cap 2), main `b1386cade` with
this round, bga-bench run 50503098503, three interleaved repeats, 9800-line giant; `tools/patched_cpu.py read`:

```text
arm      n  wall s  host s  traced  outside  top sampled commands
off      3   48.55   161.0  113.61    47.45  cc1:33.6,buildbox-fuse:17.8,sh:13.2
off8     3    46.9   210.0  119.11    90.89  buildbox-fuse:39.5,sh:33.2,cc1:29.5
auto     3   50.33   165.0  113.04    51.28  cc1:32.5,buildbox-fuse:17.9,sh:13.0
auto8    3   49.06   210.0  116.78     93.1  buildbox-fuse:39.1,sh:32.9,cc1:26.5
patched  3   49.52   211.0  116.88    94.14  buildbox-fuse:39.5,sh:33.3,cc1:26.4
patched - off by procs: buildbox-fuse:+21.7,sh:+20.2,cc1:-7.2,python3:+4.2,bst:-1.7,bga:+1.3,buildbox-casd:+0.9
off8 - off by procs:    buildbox-fuse:+21.7,sh:+20.1,cc1:-4.1,bst:+2.1,cmake:+0.7,buildbox-casd:+0.3
```

Host CPU per build, all 15: off 166/161/161, off8 210/209/210, auto 164/165/165, auto8 210/207/210, patched
211/211/212. Builders 2 to 8 adds 45-49 s with or without the jobserver or the patch; the patch adds 1 s over
`auto8`. The elements' traced CPU moves +3 to +5.5 s; the rest is outside it, and two commands carry it:
`buildbox-fuse` +21.7 s and `sh` +20.2 s. `bst` itself moves −1.7 to +2.1 s, so the scheduler does not spin. `cc1`
reads lower under the sampler at 8 builders because more short `cc1`s exit between 0.2 s samples; Plane 2's `cc1`
is 91-94 s in every arm. Wall: `off8` is the fastest arm (46.9 s); `patched` 49.52 s carries the jobserver arms'
~2.1 s head (`bst show` plus the patch check) against `off8`'s 0.5 s. Which `sh` it is, and why no element holds
it, is `UX-2371`.

### Mutations verified red and reverted (5)

| # | mutation (`tools/patched_cpu.py`) | reddened |
|---|---|---|
| A1 | outside = host, traced not subtracted | 2 of 4 |
| A2 | first repeat instead of the median | 1 |
| A3 | a `patched` arm without the live line accepted | 1 |
| A4 | the stat parse splits at the first `)` | 1 |
| A5 | a missing capture accepted | 1 |
| A6 | an element with no measured CPU accepted (Codex P1 on #434) | 1 |
| A7 | a process older than the sampler counted from zero (Codex P2 on #434) | 1 |
| A8 | the age test against zero instead of the sampler's own start | 1 |

### Deviation from the Required Fix

None. The sampler misses processes shorter than 0.2 s, so its per-command figures are lower bounds; the split
itself is host busy minus Plane 2's traced CPU and does not depend on it.

Codex on #434 found two holes in the reader behind this reading. An element whose `binary_cost` was not
`available` was dropped, so its CPU would have read as outside; the reader now refuses such a build. A process
older than the sampler counted its whole lifetime; it now counts from its first sample. The second inflates only
long-lived commands (the kernel's `migration/N` threads read 5.7 s in every arm), which subtract out of the deltas
above; `buildbox-fuse` and `sh` are born inside each build. Whether run 50503098503 had an unavailable element
is not readable here (the artifact is 403), so its table stands on the reader as it was.
