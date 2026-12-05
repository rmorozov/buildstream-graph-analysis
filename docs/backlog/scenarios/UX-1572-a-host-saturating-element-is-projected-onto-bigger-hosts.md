# UX-1572: an element that saturates its host says what 8, 16 and 32 cores would buy it

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R5, R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_host_saturating_element_is_projected_onto_bigger_hosts.py`

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores), llvm is 136.5 of 139.4 min and keeps 3.81 of 4 logical cores busy (`cpu_per_wall_second`), 95.6% of it `cc1plus`, 148 s serial. `analyze` says "chain-bound … make these elements faster" and Certified Floors says max-jobs is "a separate, currently unmodeled axis"; `correlate` says "a `cc1plus` problem". By hand from the same report: 148 s + 31,000 CPU-s / 16 ≈ 35 min, 35-45 min with ninja's own chain, at 8 physical / 16 logical, which is the agent-sizing question and Ruslan's LLVM selling story.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surfaces: `bga/correlate.py` per-element rows; `bga/report/text.py` Key Findings. Input classes: one element over half the wall at >= 90% of logical cores; under 90%; SMT host; no CPU samples.

## Required Fix

For an element over half the wall, print its CPU-seconds, serial seconds and mean width, and `serial + (CPU - serial CPU) / N` for N = 8, 16, 32 logical, labelled a lower bound (ninja's own critical path is not modelled) with the SMT caveat when physical < logical.

## Out of Scope

Ninja/make graph integration; recommending a host.

## Acceptance Test

On L the line reads 30-45 min at 16 logical; a fixture with a 120 s serial stretch and 3,750 CPU-s projects 345 s at 16 (the serial stretch's CPU is subtracted too); a mutation dropping the serial term reddens it. A 16-core capture (UX-1280's host) is the falsifier, recorded in Outcome when it exists.

## Decision

```text
Route:     new bga/element_scaling.py: for an element over half the Plane 1 wall at >= 90% of logical cores, project
           `serial + (CPU - serial x serial_cores_line) / N` for N = 8, 16, 32 from binary_cost `measured_cpu_us`,
           serial wall and run_context cores; labelled a lower bound (ninja's own chain unmodelled), SMT caveat when
           physical < logical; under 90% "not host-bound at X of N"; one Plane 2 finding plus correlate's row
Rejected:  no serial CPU subtracted (not a bound once a stretch uses > 1 core); serial CPU = wall x 1.0 (overstates);
           a ninja graph model (out of scope)
Files:     bga/element_scaling.py (new); bga/findings.py (Plane 2 block ~2505-2560); bga/correlate.py (`_recommend`);
           bga/provenance.py; bga/schemas.py; tests/unit/test_a_host_saturating_element_is_projected_onto_bigger_hosts.py
Guard:     that file - 120 s serial and 3,750 CPU-s project 345 s at 16; L's figures at N = 4 project <= its span
           (the lower-bound property); 2.0 of 4 cores prints no projection
Mutation:  drop the serial term (345 -> 225) - reds
Class:     product
Invariant: none
Split:     track C with UX-1576, wave 2
Question:  none
```

## Outcome

Track C. A 16-core capture (UX-1280's host) is the Acceptance Test's falsifier and does not exist yet; L (4 logical /
2 physical) is the one real reading.

**Gap measured** (L, the code before this commit):

```text
$ python3 -m bga.cli correlate <L>/run <L>/native-report.json | grep -c "lower bound"
0                 (llvm: "a `cc1plus` problem", "holds 97.9% of the critical path"; no figure for a bigger host)
```

**Close measured** (L: components/llvm.bst, 31,164 CPU-s over 8,180 s = 3.81 of 4, 148.1 s serial at the 1.25 line):

```text
$ python3 -m bga.cli correlate <L>/run <L>/native-report.json | grep "keeps 3.81"
    - keeps 3.81 of 4 logical / 2 physical cores busy: 8.7 h CPU, 2.5 min of it serial (at 1.25 cores); on more
      logical cores no less than 67.0 min on 8, 34.7 min on 16, 18.6 min on 32 (from 2.3 h here) — a lower bound:
      ninja's own critical path is not modelled; logical cores here are hardware threads (2 physical), and the
      figures assume the host keeps that ratio
$ python3 -m bga.cli analyze <L>/run --plane2 <L>/native-report.json | grep "at best on"
  34.7 min at best on 16 cores, from 2.3 h: components/llvm.bst keeps 3.81 of 4 busy
```

34.7 min at 16 sits in the 30-45 min the Acceptance Test names; at N = 4 the formula gives 7,893 s <= the 8,180 s
span. The fixture (120 s serial, 3,750 CPU-s) projects 345 s at 16. The CPU is the join's `cpu_us`
(`cpu_time.per_element`), which equals `binary_cost.measured_cpu_us` on L (31,164,409,287 both) and is the numerator of
the 90% test. `wall_span_us` is new on the join's Plane 2 view. The finding is `host-saturated` (medium, reader
`capacity-operator`), restricted to declared Plane 1 elements as correlate is (a `buildstream-build` forced to 3.9
busy is not named); correlate's step of the same id is high. A not-host-bound element gets its own step,
`not-host-bound` at info, and no finding. The 90% test is met within 1e-9 (0.9 x 13 is 11.700000000000001).

**Mutation table** (guard file, 18 tests; each applied, run, restored from the original text; 18 passed after):

| mutation | reddened | count |
|---|---|---|
| drop the serial term (`serial_wall_us +` -> `0 +`; 345 -> 225) | 345 at 16; L at 16; the correlate line; clamp | 4 failed, 14 passed |
| keep the serial CPU in the parallel part | same four | 4 failed, 14 passed |
| 90% line -> 80% | 3.4 of 4 reads host-bound; the line itself | 2 failed, 16 passed |
| 90% line `>=` -> `>` | the line itself is inclusive | 1 failed, 17 passed |
| float slack removed | 13 cores; the line itself | 2 failed, 16 passed |
| SMT caveat always on | physical = logical prints it | 1 failed, 17 passed |
| the half-the-wall gate removed | under half the wall; exactly half | 2 failed, 16 passed |
| the half-the-wall gate `<=` -> `<` | exactly half projects | 1 failed, 17 passed |
| the `max(..., 0)` clamp dropped | serial CPU past the CPU | 1 failed, 17 passed |
| `n > host_logical` -> `>=` | a 16-core host projects 32 only | 1 failed, 17 passed |
| the finding's `max` over wall -> `min` | the longer of two is named | 1 failed, 17 passed |
| the declared-element filter removed | `buildstream-build` named | 1 failed, 17 passed |
| the not-host-bound step on `host-saturated` | its own id | 1 failed, 17 passed |
| the not-host-bound step at high | info severity | 1 failed, 17 passed |

**Codex review** (#366 at ac4f0386, P1): a not-host-bound element that siblings starved was told more cores would not
help. 2.4 of 4 cores over 1,000 s, 800 s starved against a 4-core uncontended rate, before and after:

```text
ac4f0386:  starved-by-siblings "... about 6.7 min lost to it"; not-host-bound "... — more cores would not shorten it much"
this fix:  not-host-bound "not host-bound at 2.40 of 4 logical cores busy, but contended: other work held the cores it
           lacked for 13.3 min of its 16.7 min — what more cores would buy is unknown"
```

Contended once correlate's own starved reading is measured and over its 15% line; under it (100 s) the old answer
stands. `bga correlate` on L and D: byte-identical to ac4f0386 (L is host-bound; D has no element over half the wall).

| mutation | reddened | count |
|---|---|---|
| starvation ignored (`scaling_sentence(scaling, None)`) | the 800 s fixture | 1 failed, 19 passed |
| any known starved reading, the 15% line ignored | the 100 s fixture | 1 failed, 19 passed |
| the contended sentence never taken | the 800 s fixture | 1 failed, 19 passed |
