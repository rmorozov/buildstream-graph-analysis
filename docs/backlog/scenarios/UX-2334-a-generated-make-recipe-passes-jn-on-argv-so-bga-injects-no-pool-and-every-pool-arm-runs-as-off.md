# UX-2334: a generated make recipe passes -jN on argv, so bga injects no pool and every pool arm runs as off

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** lane L's real-bst runs, 2026-12-19: at N 13 `off`, `auto` and `patched` all peak at 19 cc1 (ceiling 13), 3.2 s above; jsauth `fifo:/tmp/GMfifo4@50:3` (make's own) and `jobserver_decisions` policy `unknown_kind` | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_generated_make_recipe_joins_the_pool.py

## Motivation

`topology._recipe` (UX-2274) writes `kind: manual` with `make -j%{max-jobs}`. bga's shim injects the pool's auth only
where the recipe promises a width it can replace (`recipe_promise`: `JOBS`, a `-jN` in `MAKEFLAGS`, a declared env);
a manual element with none reads `unknown_kind` and gets nothing, and an argv `-jN` mints make's own pool anyway. So
every `auto` and `patched` run the lab drove built exactly as `off`: C2 failed on 8 of 8 pool-arm runs at N 13 and 32
("19 work processes at 17"), and the patched arm's only pool use was bst's three builder tokens.

## Decomposition

surfaces: `tools/vcpu/topology.py` (`_recipe`: `environment: MAKEFLAGS: -jN`, `make` and `cmake --build build` with no argv `-j`)
guards: every make and cmake-make recipe, read through `shim_policy.recipe_promise` and `kind_job_env`, gets the pool's auth; `-j1` stays pinned
gap: the lab's guards stub bst, so no recipe ever passed through the shim's decision
track: judgement

## Required Fix

make and cmake-make recipes declare `MAKEFLAGS: -j%{max-jobs}` and run `make` / `cmake --build build` with no argv
width, so the shim's `make` policy replaces MAKEFLAGS with the pool's auth (and `off` keeps `-jN`).

## Out of Scope

ninja and cmake-ninja recipes (still `-jN` on argv; ninja under the pool is unmeasured here); the product's own handling of a manual `make -jN`.

## Acceptance Test

Each make and cmake-make recipe's composed `--setenv` reads `recipe_promise` `MAKEFLAGS` and `kind_job_env` policy
`make`, and no build command carries `-j`. With `pooled` forced false, or `-jN` kept on argv, the guard reds.

## Outcome (round 230, 2026-12-19) — 🟢 Done

**Premise:** held. Every pool arm ran as `off` on the generated topologies: make minted its own GMfifo pool.

### The gap, measured

```text
$ python3 -m tools.vcpu.lab topo-8baf86f4d8d2 --out cmp1 --cores 13 --arms off,auto,patched --seeds 1 --repeats 1
$ python3 c2probe.py <run>.modelled.log        # peak concurrent tool processes from the bst trace
off peak 19 · auto peak 19 · patched peak 19   (ceiling 13; jsauth fifo:/tmp/GMfifo4, policy unknown_kind)
```

### After

```text
$ python3 -m tools.vcpu.lab topo-8baf86f4d8d2 --out cmp2 --cores 13 --arms off,auto,patched --seeds 1 --repeats 1
off peak 19 · auto peak 13 · patched peak 13   (auto: 4 elements policy make, 6 held; C2 pass on both pool arms)
$ pytest -q tests/unit/test_a_generated_make_recipe_joins_the_pool.py
3 passed
```

At N 13 and 32 with the patched arm (pc3, seeds 1 and 2) every normal run read C1-C4 pass, or was refused on
lateness; before, C2 failed on every pool-arm run (19 against 13, 38 against 32).

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | `pooled = False` | 3 of 3 |
| A2 | argv `-jN` kept beside MAKEFLAGS | 2 of 3 |

### Deviation from the Required Fix

None. `test_a_topology_is_named_by_its_parameters.py`'s recipe assertion follows the new commands.
