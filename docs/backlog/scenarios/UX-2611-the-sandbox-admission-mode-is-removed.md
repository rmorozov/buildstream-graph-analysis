# UX-2611: the sandbox admission mode is removed

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-2211`, `UX-1931` | **Found by:** the owner's choice on `UX-2211`'s question (2026-12-22): retire it, keep `--bst-patch jobserver` | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_the_admission_mode_is_refused.py, tests/unit/test_cli_resolves_admission_wait_for_normalize.py

## Motivation

`BGA_ADMISSION=1` makes each sandbox wait for a token before it starts. It can hang (`UX-2355`: 12 of 18 runs here) and it
has never read faster than `auto` alone, on three hosts:

```text
Graviton 16, examples/13 (UX-1005)               auto 182 s     admission 202 / 217 / 203 s
CodSpeed x64, examples/21, 1800 lines (UX-2355)  off 10.5 s     admission 14.8 s
container 4 vCPU, 21 / 13 (UX-2211, median of 3) auto 51 / 51 s  admission 67 / 113 s
```

What it was for, one pool over `--builders` and recipe jobs, `--bst-patch jobserver` does (49 / 52 s in the last reading).

## Decomposition

surfaces: `tools/jobserver/`, the shim, the tracer's wiring, the preflight, the harness; `bga`'s advice lines; guides; examples
guards: the two-element race cannot be asked for: the variable is refused; an old capture still reads its waits
gap: an environment that still sets the variable would otherwise get plain `auto` in silence
track: judgement: a removal inside the pool's stop order and the seeded walk

## Decision

Round 248. Architect: the session (opus). Version 2: `v2` marks what the breaker's pass (`## Attacks`) changed.

```text
Route:     1 The mode. `bga capture run` (and what calls it: snapshot, the pilot) with a pool asked for and
             `BGA_ADMISSION=1` in the environment exits 2 before it writes or starts anything:
               bga: BGA_ADMISSION=1 was removed (UX-2611): it could hang and was slower than --jobserver auto alone; unset
               it (without --plan, --bst-patch jobserver gives one pool over builders and recipes); nothing was captured
             v2: one shared check: the tracer runs it before `_model_begin`, `bga snapshot` before `bst --version`, its
             config write and its directory; `bga doctor --jobserver` FAILs with the same line.
             Any other value, or no `--jobserver`, did nothing before and does nothing now. Every capture drops
             `BST_TRACE_ADMISSION_POOL` and `BST_TRACE_ADMISSION_BROKER_DIR` from bst's environment with the pool's other
             names (v2: also with no pool).
           2 The code. `admission.py`, `cached_logs.py`, `structural_ranking`, the shim's `run_admitted` and all it alone
             calls, `PoolSpec.admission`, the admission proxies, `requests.jsonl`, `.admission_status.json` go. The
             Broker's plan is `--plan`'s slack, None only when no `--plan` was given (v2: an unreadable plan is {} and still
             starts a Broker, as today); a Broker exists only under `--plan`, as today without admission.
             `PoolShutdown(controller, broker)`: controller, then broker. The stop's `peer_unsent` goes: no other writer owes.
             The shim takes `_exec_or_run` directly. The tracer's fd fit, under `--plan`, takes one
             proxy set; v2: the doctor's `fit_sets` is 0, as plain `auto` runs no fit.
           3 What was published stays readable. A capture taken before this carries its waits, and its spans still need them
             subtracted. So the readers stay (`bga.plane2`, `normalize`, `admission_wait_us`, `ledger_reductions`,
             which reads an old ledger too), and no key goes and no schema moves: a new capture writes
             `jobserver_admission_pool` null, `jobserver_admission_wait_by_element` {} and a 0 count, the values each key's
             guide row already gives for "admission never ran". The guide says the mode is gone.
           4 The advice. `bga analyze`'s `admission` approach row and its three "with admission" clauses go. The ready-set
             line says what the safe cap rests on; the caveat says wider builders read slower, not that a mode fixes it.
           5 The pilot. v2: `PILOT_ADMISSION=on` with a pool exits 2 as any wrong switch value does, before the build;
             with `PILOT_JOBSERVER=off` it does nothing, as today. The kit still unsets `BGA_ADMISSION` itself.
             `graviton_arms.sh grant` runs three arms (off, auto, patched); CI's step "11's second capture
             ranks admission from the cached logs (UX-1013)" goes; its sibling that reads `bst artifact log` goes with it.
           6 The harness drops the admission actor, its events, faults and files; `UX-1880`'s pin and its keep-out go.
             Seeds draw another schedule after this, so the tier is walked on 0-3999 and any red is triaged, not re-seeded.
             v2: a `REVERTED` or named seed is searched again until its mutant reds; digests are re-pinned after that.
             v2: `tests/capture_cells.py`'s signal cells, which ran a Broker through the variable, pass a real `--plan`.
Rejected:  - Accept the variable and run plain `auto` with a warning. A CI log's warning is not read, and the capture would be
             compared as the arm it was named for.
           - Drop the keys at plane2/v5 and correlate/v3. The v4 readers must stay for old captures either way, so the
             bump costs every consumer a version and removes no reader.
           - Keep the ranking for `UX-2142`. It has no caller; the row can take it from history (7fcf16725).
           - Fix the hang by ordering alone, or build `UX-2211`'s pool: the owner chose removal.
Files:     tools/jobserver/admission.py, tools/jobserver/cached_logs.py (both deleted), tools/jobserver/__init__.py,
           tools/jobserver/lifecycle.py, tools/jobserver/shutdown.py, tools/jobserver/broker.py, tools/jobserver/_io.py,
           tools/jobserver/ledger.py, tools/jobserver/model_sensors.py, tools/native_trace/bwrap_shim.py,
           tools/bst_native_build_tracer.py, tools/bga_snapshot.py, tools/jobserver_preflight.py, tests/jobserver_harness.py,
           tests/jobserver_longrun.py, tests/capture_cells.py, bga/cli.py, bga/correlate.py, bga/schemas.py,
           examples/ci/bga-pilot.sh, examples/11-serial-giant/graviton_arms.sh, .github/workflows/ci.yml,
           docs/design/jobserver-protocol.md (version 9), docs/guides/
Size:      about 150 added, 2500 removed, tests included
Guard:     tests/unit/test_the_admission_mode_is_refused.py: `BGA_ADMISSION=1` with `--jobserver` exits 2, one line, no
           output file, no bst started; without `--jobserver`, and with `0`, the capture runs; an inherited
           `BST_TRACE_ADMISSION_POOL` never reaches bst; v2: the same for snapshot (config
           unchanged, a fake `bst` never run) and the doctor; `--plan missing.json` still starts a Broker; a stored v3 and v4 report with waits still normalizes them.
Mutation:  drop the refusal; drop the `pop` of the inherited name; return {} from the v3 reduction: each reds a cell.
Class:     product
Invariant: V + sum(P) + H + U + D + O == pool, as today with the admission terms gone; the controller stops before the
           broker's `final` row; a plain `auto`, `--plan` and `--bst-patch` capture is byte for byte what it was, except
           that a leftover `.admission_status.json` is no longer read as this run's (v2); no process waits for a token before bwrap starts.
Proof:     Without the variable main builds no AdmissionBroker, sets neither name and calls `_exec_or_run`, so the paths
           left are the ones every default capture runs now. The stop loop with `admission` None skips its step today;
           removing the step leaves (controller, broker) with `peer_unsent` 0, its value there. No writer of the vault
           is added. The one new behaviour is the refusal, before any file or child exists.
Split:     A the mode, code and harness (1, 2, 3, 6); B the advice, guides, examples and CI (4, 5); one pull request (v2)
```

## Required Fix

The Route.

## Out of Scope

- The pool itself, `--plan`'s Broker and the patch: no change. `UX-2142`'s ranking without a plan.
- `tools/vcpu`'s `admission_width` and `bga`'s export "admits": other subjects.

## Acceptance Test

The guard above; no name in `tools/` or `bga/` reaches a removed function; the seeded tier on 0-3999 green; `off`, `auto`,
`--plan` and `--bst-patch jobserver` captures of examples/21 still complete.

## Attacks

The breaker's design pass (round 248, on 7fcf16725): no new High. Each line is an input for the first guard.

- medium · capacity · the doctor with one proxy set · soft limit 512, 600 elements · `fit_sets` 1 silences the sub-pool warning
- medium · unrun-mode · the signal cells lose their Broker with the variable · no cell signals a capture in a Broker's stop
- medium · ordering · pinned seeds draw another schedule · 32 digests, five `REVERTED` seeds, seeds 25, 56, 399 reach nothing
- medium · unrun-mode · `PILOT_ADMISSION=on`, `PILOT_JOBSERVER=off` · an exit 2 fails a build that works today
- medium · unrun-mode · `BGA_ADMISSION=1` exported, `PILOT_ADMISSION=off` · the kit must still unset it
- medium · ordering · `BGA_ADMISSION=1 bga snapshot --trace-spine off --jobserver auto` · the sticky config is written first
- low · ordering · the variable with `--bst-patch` or `--model-manifest` · bst's interpreter starts before the refusal
- low · unrun-mode · the variable with `--plan` · a remedy that is itself refused
- low · unrun-mode · the doctor passes what the capture refuses
- low · failed-write · `--plan missing.json` · a truthiness test drops its Broker
- low · identity · a `.admission_status.json` left by an earlier run is published as this run's
- low · ordering · the code merged without the advice · `bga analyze` names a refused variable

## Outcome (round 248, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
BGA_ADMISSION=1, main 400aa292e, 4 vCPU, bst 2.8.2     12 of 18 harness runs hang (UX-2355's Outcome)
examples/21 | 13, median of 3                          auto 51 | 51 s, admission 67 | 113 s
```

### After

```text
$ BGA_ADMISSION=1 bga capture run --jobserver auto . out.json -- bst build all.bst      (bst 2.8.2, examples/21)
bga: BGA_ADMISSION=1 was removed (UX-2611): it could hang and was slower than --jobserver auto alone; unset it (...)
rc 2, no file written          off, auto, --plan, --bst-patch jobserver: rc 0
$ git diff --shortstat origin/main HEAD -- tools bga
20 files changed, 126 insertions(+), 796 deletions(-)
```

`analyze`, `correlate` and `capture report` give the same JSON on main and here for three real admission captures, a fresh
one and hand-made v3 and v4 reports. The breaker on the merged code: no new find; 900 walk seeds and 120 signal storms green.

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the capture's refusal dropped; the snapshot's; the doctor's row | 3; 1; 2 |
| the refusal ignores whether a pool was asked for | 2 |
| the inherited `BST_TRACE_ADMISSION_*` names kept | 4 |
| a missing `--plan` read as no plan | 1 |
| `--plan`'s slack never reaches the Broker | 1 |
| the v3 and v4 waits read as none | 2; 2 |

### Deviation from the Required Fix

- The tier on 0-3999 is not green: 14 red over its four tiers, none from this change. Each class reds on main `25f6d2875`,
  by a script or by its message at another seed:

| class | seeds | row |
|---|---|---|
| `unseen` too high at a dead bst's last count | 1089, 1630, 375, 1448, 3261, 3975 | `UX-2671` |
| a cut ledger forgets a holder | 850, 1961, 2346, 2767 | `UX-2613`, filed |
| a second `Scheduler.run` starts nothing | 1362, 3471 | `UX-2612`, filed |
| the harness judges a zombie alive for one pass | 1224, 3441 | `UX-2082`, open: the harness's own check |

- The seeds draw another schedule, so eight seed tests lost their red. Each has a scripted cell that reds on the same mutant;
  two of those cells are new.
- An old capture's admission block stays in the export fixture, set by hand (the opus verifier's find).
- The doctor's `fit_sets` is gone, not 0.
