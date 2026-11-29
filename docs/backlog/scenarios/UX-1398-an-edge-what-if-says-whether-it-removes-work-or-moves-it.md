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

The whole 10.0 min reads as saved, nothing says reordered. `host_cpu_count` 4, `host_physical_cores` absent; `capture-context.txt`: 4 logical, 2 cores.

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

**Mutation table** (both guards, 30 tests in the file now; `PYTHONDONTWRITEBYTECODE=1`, reverted from a copy; counts as printed when each row ran):

| mutation | reddened | run printed |
|---|---|---|
| unbounded moved saving (`moved_bound_us = moved_us`); C = logical cores; unattributed builds at rate 0 | saturated window, text, older run | 3 failed, 7 passed each |
| removed-only replay keeps the pruned tasks | pruning drop, removed-only function | 2 failed, 8 passed |
| drop the loader fallback; headroom always 0; no Plane 2 read as a rate of 0 | older run reads its cores; idle cores keep the replay; no Plane 2 reads unbounded | 1 failed, 9 passed each |
| `headroom_us` drops the `min(rate, ...)` cap | headroom never credits more than the head rate | 1 failed, 16 passed |
| a zero-rate head is priced (`if head_rate <= 0` off); all-unmeasured heads keep `moved_bound_us` | no measured CPU rate, both fixtures | 2 failed, 15 passed each |
| `captured_physical_cores` skips `run_dir`; no fall-through past a cpu-less file; "no core count recorded" dropped | capture context, parent fall-through, no core count | 1 failed, 16 passed each |
| restored | - | 17 passed |

A moved head with CPU rate 0 (Plane 2 `cpu_us` 0, or unattributed with an empty bucket) is listed in `moved_bound_unmeasured` (see Second review).

**Review (Codex, #354)**: three findings, all taken. (a) `native_report_beside` reads the snapshot `plane2.json` first, then the
published `native-report.json`, and refuses either over `VIEW_MAX_BYTES` (`moved_bound_refusal`, printed). (b) the bound sums
each head's headroom over its own displacement (its move less what its dependencies' move explains), so two successive
reorders on 8 cores read 20 s, not 10; heads in overlapping windows read unbounded (`moved_bound_overlap`). (c) an
element's CPU spreads over its build attempts by duration (a printed assumption): 20 CPU-s over two attempts integrate to 20, not 40.

| mutation | reddened | run printed |
|---|---|---|
| snapshot sibling not read | stored report, snapshot wins, oversize plane2 | 3 failed, 23 passed |
| published report preferred over snapshot | snapshot wins | 1 failed, 25 passed |
| size refusal off | oversize, both layouts | 2 failed, 24 passed |
| max instead of sum; head only when no dependency moved | successive, cascaded head | 2 failed, 24 passed each |
| overlap ignored | overlapping windows | 1 failed, 25 passed |
| dependency move not subtracted | nine, incl. successive and cascaded | 9 failed, 17 passed |
| per-attempt rate repeats the element total | conservation, both splits | 2 failed, 24 passed |
| attempts assumption unprinted | the text | 1 failed, 25 passed |
| restored | - | 26 passed |

**Second review (#354)**: two findings, both taken. (a) One unmeasured head no longer leaves a subtotal standing as the
bound: `SUCCESSIVE` without `h2.bst`'s CPU on 8 cores read `moved_us` 20 s, `moved_bound_us` 10 s (head h1);
now `moved_bound_us` null and the measured heads' 10 s is `moved_bound_measured_us`; text "unbounded: no CPU rate measured
for head h2.bst. The measured heads alone fit at most 10.0 s." (b) `native_report_beside` returns a `plane2_refusal` (the
replay still runs, the bound null) for an `OSError`, a `JSONDecodeError`/`UnicodeDecodeError`, or a top level that is not an
object; a truncated `plane2.json` exited 1 with `JSONDecodeError`, now 0, bound null, reason in `moved_bound_refusal`.

| mutation | reddened | run printed |
|---|---|---|
| any unmeasured head still bounds (`or unmeasured` off) | h2 unmeasured, both zero-rate fixtures | 3 failed, 25 passed |
| subtotal never exposed | h2 unmeasured | 1 failed, 27 passed |
| text drops the subtotal sentence | h2 unmeasured, unmeasured beside measured | 2 failed, 26 passed |
| `OSError` not caught | unreadable file | 1 failed, 27 passed |
| `JSONDecodeError` not caught | truncated, not UTF-8 | 2 failed, 26 passed |
| `UnicodeDecodeError` not caught | not UTF-8 | 1 failed, 27 passed |
| top level not checked | not an object (3 bodies) | 3 failed, 25 passed |
| subtotal set with no condition | bounded part carries no subtotal, overlap beside unmeasured | 2 failed, 28 passed (30 tests) |
| `and not overlap` dropped from the subtotal | overlap beside unmeasured | 1 failed, 29 passed |
| restored | - | 30 passed |
