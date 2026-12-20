# UX-2331: a generated recipe installs with mkdir and cp, which the staged toolchain does not have

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** lane L's first real-bst lab run, 2026-12-19: chain-00.bst `Command 'mkdir -p "/buildstream-install/usr/lib"' failed with exitcode 127` | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_generated_recipe_runs_without_coreutils.py

## Motivation

`topology._recipe` (UX-2274) installs each artifact with `mkdir -p` and `cp`. The model toolchain is examples/05's,
whose `usr/bin` stages 18 binaries and no coreutils, so every element fails its install at exit 127 and every run
the lab drives on real bst is refused at `exit`. The lab's guards stub bst, so none ever built a recipe.

## Decomposition

surfaces: `tools/vcpu/topology.py` (`_recipe`, `GENERATOR_VERSION`)
guards: every command of every recipe, each family by each build system, starts with a staged tool
gap: the recipe assumed a host userland the sandbox never had
track: bounded

## Required Fix

Install with `cmake -E make_directory` and `cmake -E copy` (cmake is staged), and bump `GENERATOR_VERSION` so a topology
generated before names itself apart.

## Out of Scope

Staging busybox or coreutils into the model toolchain.

## Acceptance Test

Each recipe command of each family x build system starts with `cmake`, `make` or `ninja`; with `mkdir -p` or `cp`
back in the install, it reds.

## Outcome (round 230, 2026-12-19) — 🟢 Done

**Premise:** held. The lab's first run on real bst could not install a single element.

### The gap, measured

```text
$ python3 -m tools.vcpu.lab topo-c20cf93843a3 --out out1 --cores 4 --arms off --seeds 1 --repeats 1
    Command 'mkdir -p "/buildstream-install/usr/lib"' failed with exitcode 127
normal-n4-off-s1-r0: refused refused: exit
```

### After

```text
$ python3 -m tools.vcpu.lab topo-d5da23c751d3 --out out1 --cores 4 --arms off --seeds 1 --repeats 1
normal-n4-off-s1-r0: passed
$ pytest -n 4 -q tests/unit/test_a_generated_recipe_runs_without_coreutils.py
24 passed
```

The install is `cmake -E make_directory` and `cmake -E copy`; `GENERATOR_VERSION` 1 -> 2, so a topology generated
before names itself apart. The refusal was honest: the harness read `exit` and printed no costs.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | `mkdir -p` back in the install | 24 of 24 (each family x build system) |
| A2 | `cp` back in the install | 24 of 24 |

### Deviation from the Required Fix

None.
