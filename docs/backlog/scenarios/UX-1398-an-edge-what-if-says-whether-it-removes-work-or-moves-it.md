# UX-1398: an edge what-if says whether it removes work or only moves it alongside

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R3, R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_edge_what_if_splits_removed_from_moved_work.py`, `tests/unit/test_an_older_run_reads_its_physical_cores_from_the_capture.py`

## Motivation

fdsdk dropped `openssl → cmake-stage1` upstream (`c96095809`). `bga whatif --drop-edge` on the August capture
(`953683fb-cold-b4j4-36850726112`) predicted 3.75 → 3.58 h (−4.5%). On the same host class after the drop
(`dd4b4ece-cold-b4j4-41299870765`), the chain segment gcc-base end → python3 start went 38.7 → 39.0 min. The doxygen edge, which
prunes 27 elements, is trustworthy (−20%); the openssl edge only reorders work onto a saturated host.

## Decomposition

Input classes: a drop that prunes elements; one that only reorders; both. Surfaces: `bga/cli.py` whatif, `bga/correlate.py`
`project_without_edges`, the CPU floor in `bga/floors/cpu.py`. Needs CPU per element where Plane 2 has it; Plane 1 only otherwise.

## Required Fix

The what-if splits its saving into **work removed** (pruned elements) and **work moved alongside**, and bounds the moved part by a CPU
floor over the window it lands in (CPU-seconds of everything overlapping over physical cores). Without Plane 2 it says the moved
part is unbounded by host capacity.

## Out of Scope

Element what-ifs; analyze proposing edges (UX-1401).

## Acceptance Test

On `953683fb-cold-b4j4-36850726112` with its native report, `--drop-edge components/openssl.bst components/_private/cmake-stage1.bst`
reports work removed 0 and a moved saving within 3 min of the measured 0.3 min; the doxygen edge still reads −20 ± 1% as removed work.
A synthetic guard holds both classes; a mutation dropping the floor reddens it.

## Decision

```text
Route:     a second replay splits the saving: removed = before - pruned-only replay (pruned tasks dropped, other edges
           kept); moved = pruned-only - after, capped per moved chain head over its displacement window: spare =
           max(0, C - sum CPU rate of the others running), bound = integral min(r_head, spare) dt / r_head; C =
           host_physical_cores (logical, labelled "physical unknown", as fallback); rate = Plane-2 cpu_us / replay
           duration; unattributed elements take the unresolved bucket's rate, printed with coverage; no native report
           -> "moved part unbounded by host capacity"
Measured:  capture A: removed 0.0%, moved 10.03 min replayed, bound at C=2 0.59 min (1.53 with unattributed at 0), both
           within 3 min of the measured 0.3; at C=4 4.51 min misses; cap783 doxygen edge: removed 20.1%, moved 0
Rejected:  whole-tail CPU/cores (falsified by the run: 3.15 accounted cores at C=2); logical cores as C (getrusage counts
           SMT siblings as full CPUs); stretch-only floor (negative at 2 physical)
Files:     bga/edge_whatif.py, bga/floors/cpu.py (headroom + ASSUMPTIONS: an SMT sibling adds no throughput), bga/cli.py
           (cmd_whatif passes run_store.nearby_native_report), bga/schemas.py (removed_us, moved_us, moved_bound_us,
           cores source), docs/design/architecture.md, tests/unit/test_an_edge_what_if_splits_removed_from_moved_work.py;
           bga/ingest/loader.py reads `cpu: N logical, M cores` from capture-context.txt beside an older run,
           tests/unit/test_an_older_run_reads_its_physical_cores_from_the_capture.py; CONVENTION unchanged
Guard:     pruning drop reads removed > 0, moved 0; reorder into a window at 2.5 others on 2 physical reads bound 0 while
           replayed moved > 0; onto idle cores bound = replay; no Plane 2 reads "unbounded"; older run reads its cores
Mutation:  return the unbounded moved saving; C = logical cores; drop the loader fallback - each reddens
Class:     product
Split:     one track (core + loader fallback), one commit
Question:  none
```

## Outcome

**Gap measured** (base `e83c1b3e`, capture A `953683fb-cold-b4j4-36850726112`, native report one level up):

```text
$ python3 -m bga.cli whatif <A>/run --drop-edge components/openssl.bst components/_private/cmake-stage1.bst
  Replayed makespan: 3.75 h -> 3.58 h (-4.5%); observed wall 3.82 h
  Elements in the target's closure: 126 -> 126
```

The whole 10.0 min reads as saved, nothing says reordered; `host_physical_cores` absent, `capture-context.txt`: 4 logical, 2 cores.

**Close measured** (this worktree):

```text
  (same command, same makespan line)
  Work removed (pruned elements): 0 ms; work moved alongside: 10.0 min (-4.5%) replayed
  Moved part bounded by spare CPU: at most 35.7 s (-0.3%) on 2 physical cores, head
  components/_private/cmake-stage1.bst; CPU attributed for 19 of 126 builds, the rest at the unresolved bucket's 1.04 cores
  --format json: removed_us 0, moved_us 601700000, moved_bound_us 35688221, moved_bound_cores_source host_physical_cores
$ python3 -m bga.cli whatif <cap783>/run --drop-edge components/doxygen.bst components/libxml2.bst
  Replayed makespan: 3.99 h -> 3.19 h (-20.1%); observed wall 4.07 h
  Work removed (pruned elements): 48.2 min (-20.1%); work moved alongside: 0 ms replayed
```

Removed 0, moved bound 0.59 min (measured 0.3, within 3); the doxygen edge reads -20.1% removed (within 20 ± 1).
With the loader fallback off, A reads 4.5 min on 4 logical cores (the Decision's 4.51 at C=4).

**Mutation table** (both guards, `PYTHONDONTWRITEBYTECODE=1`, reverted from a copy; failed/passed of 17 tests then): unbounded moved
saving, C = logical cores, unattributed builds at rate 0: 3/7 each; removed-only replay keeps the pruned tasks 2/8; drop the
loader fallback, headroom always 0, no Plane 2 read as a rate of 0: 1/9 each; `headroom_us` drops the rate cap 1/16; zero-rate
head priced, all-unmeasured heads keep `moved_bound_us`: 2/15 each; `captured_physical_cores` skips `run_dir`, no fall-through
past a cpu-less file, "no core count recorded" dropped: 1/16 each; restored 17 passed.

**Review (Codex, #354)**: three findings, all taken. (a) `native_report_beside` reads the snapshot `plane2.json`, then the
published `native-report.json`, and refuses either over `VIEW_MAX_BYTES` (`moved_bound_refusal`). (b) the bound sums each
head's headroom over its own displacement (its move less what its dependencies' move explains): two successive reorders
on 8 cores read 20 s, not 10; heads in overlapping windows read unbounded (`moved_bound_overlap`). (c) an element's CPU
spreads over its build attempts by duration (a printed assumption): 20 CPU-s over two attempts integrate to 20, not 40.
Mutations (26 tests, failed/passed): snapshot sibling not read 3/23; published preferred over snapshot 1/25; size
refusal off 2/24; max instead of sum 2/24; head only when no dependency moved 2/24; overlap ignored 1/25; dependency move
not subtracted 9/17; per-attempt rate repeats the element total 2/24; attempts assumption unprinted 1/25; restored 26 passed.

**Second review (#354)**: two findings, both taken. (a) `SUCCESSIVE` without `h2.bst`'s CPU on 8 cores read `moved_us` 20 s,
`moved_bound_us` 10 s (head h1), a subtotal called a bound; now `moved_bound_us` null, the 10 s is `moved_bound_measured_us`
(only beside an unmeasured head, never with overlap), text "unbounded: ... The measured heads alone fit at most 10.0 s."
(b) `native_report_beside` returns a `plane2_refusal` for an `OSError`, a JSON/UTF-8 error, or a top level that is not an
object; a truncated `plane2.json` exited 1 with `JSONDecodeError`, now 0, bound null, reason in `moved_bound_refusal`.
Mutations (30 tests, failed/passed): `or unmeasured` off 3/25; subtotal never exposed 1/27; text drops the subtotal 2/26;
`OSError` not caught 1/27; `JSONDecodeError` not caught 2/26; `UnicodeDecodeError` not caught 1/27; top level not checked 3/25;
subtotal with no condition 2/28 (bounded part, overlap beside unmeasured); `and not overlap` dropped 1/29; restored 30 passed.

**Third review (#354)**: one finding, taken. `{"cpu_time":{"per_element":["h.bst"]}}` beside `REORDER` raised `AttributeError: 'list'
object has no attribute 'items'` in `_cpu_rates`; now exit 0, `moved_us` 10 s, `moved_bound_us` null, `moved_bound_refusal` "Plane 2
cpu_time.per_element is a list, not an object, so it is not read here". `cpu_section_refusal` checks each field read: `cpu_time`,
`per_element` and entries objects, `cpu_us` absent or finite and non-negative (not bool), the core count positive. **One bad entry
refuses the whole section**: pricing it at 0 would lower the unresolved bucket and the others' rates, so no bound is the only answer
never below the truth. An entry with no `cpu_us` stays unmeasured (named, aggregate null).
Mutations (51 tests, failed/passed): `cpu_section_refusal` not consulted 17/34; `cpu_time` shape unchecked 4/47;
`per_element` shape unchecked 1/50; entry shape unchecked 5/46; `cpu_us` unchecked 7/44; bool accepted 2/49; str accepted
4/47; infinity accepted 1/50; sign and finiteness both off 4/47; core count unchecked 3/48; restored 51 passed.

**Fourth review (#354)**: three holes, taken. `bga whatif` on `REORDER`, 8 cores, `moved_bound_us` (true 10.0 s):

| `cpu_us` | before | after |
|---|---|---|
| `o1.bst` 10**15 (a 10 s build) | 0, no refusal | null, "cpu_us is 1000000000000000, more than its 10.0 s wall on 8 cores can hold" |
| junk key `zzz` 10**15 | 0, no refusal | null, "entries outside the graph hold 1000000007000000 CPU-us, more than the run's 21.0 s wall ..." |
| `o1.bst` or `zzz` 10**400 | `OverflowError` | null, same two sentences with "(401 chars)" |

`cpu_section_refusal` caps a build's `cpu_us` at its build wall times the cores and the unresolved bucket's sum at the run's
wall times the cores (the larger of `host_cpu_count` and the bound's count; physical alone may refuse an SMT report: null,
never smaller). A float beside an int too large for one is a caught `OverflowError`, refused. A non-string `plane2_refusal`
is `str()`'d. `_number`'s dead `positive` flag is gone: `physical_cores` drops a falsy count first.

Mutations (61 tests, failed/passed): element plausibility off 3/58; `>` for `>=` on it 1/60; bucket plausibility off 3/58, `>=` 1/60;
`OverflowError` escapes 1/60; limit on physical cores only 2/59; refusal echoed unchanged 3/58; huge number printed whole 2/59; restored 61.
**Fifth review:** the bucket passed on the run's wall but is spread over unattributed builds only: `REORDER`, `o2.bst` alone unattributed,
50 CPU-s on 4 cores read `unresolved_rate` 5.0, bound 0. Now also capped at that wall times the cores (`_unattributed_wall`, shared with
`_cpu_rates`): 40 CPU-s kept, 40 s + 1 µs refused. Mutations: check off 1/61; `_cpu_rates` back on all builds 4/58.
