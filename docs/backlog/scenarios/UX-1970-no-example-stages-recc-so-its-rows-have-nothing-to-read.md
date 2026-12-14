# UX-1970: no example stages recc beside casd's remote-apis-socket, so the recc rows have nothing to read

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the recc lane, 2026-12-06 (readings in /mnt/project-files/recc-lane-2026-12-06/readings.md) | **Serves:** R1, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_recc_is_pinned_for_both_arches.py (pin, link, the check's verdicts); the cold/warm hit counts are read by `examples/19-recc-cache-only/check_recc.py` off a real build, not in CI

## Motivation

UX-1808, UX-1812 and UX-1813 read recc's process tree and metrics, but no example sandbox carries recc and no
element is served an action cache, so every one of them would be written against synthetic records only.
nixos-25.11's `buildbox-1.4.7` ships `bin/recc`; staged with `nix_closure` it runs on the host and writes
`recc.action_cache_hit|miss` per invocation (readings §1-4).

## Decomposition

Surfaces: the recc pin (`tools/nix_buildbox.py`); the staging script; a new example project and its check. Input
classes: cold; warm after `bst artifact delete`; recc off; x86_64 and aarch64 pins.

## Required Fix

An example whose compile-bound element builds through recc in cache-only mode against the socket casd serves
under `sandbox: remote-apis-socket`, with a parallel neighbour that does not, recc pinned per arch, and a
check that reads the cold and warm hit counts out of the build log.

## Out of Scope

Remote execution. A shared action cache. Reading recc in bga (UX-1808).

## Acceptance Test

A cold build reads 0 hits and as many misses as units; after `bst artifact delete` a warm build on the same
cache reads as many hits as the cold misses. Turning `RECC_CACHE_UPLOAD_LOCAL_BUILD` off makes the warm hits 0
and the check exit 1. The pin guard reds when the x86_64 store path is mutated.

## Decision

A new example `examples/19-recc-cache-only`: `giant.bst` builds 11's generated C with cmake, and a project option
`recc: off|on` sets `CMAKE_C_COMPILER_LAUNCHER=recc`; `neighbour.bst` is the same generator without recc, ready
at the same time; `recc.bst` imports the pin's `bin/recc` closure. `giant.bst` gets
`sandbox: remote-apis-socket: {path, action-cache-enable-update: true}` and the environment `RECC_SERVER=unix:<path>`,
`RECC_CACHE_ONLY=1`, `RECC_CACHE_UPLOAD_LOCAL_BUILD=1`, `RECC_ENABLE_METRICS=1`,
`RECC_METRICS_FILE=%{build-root}/recc.statsd`, `RECC_PROJECT_ROOT=%{build-root}`; its last command is
`cat "$RECC_METRICS_FILE"`, so the counters land in `bst artifact log`. `nix_buildbox.RECC_PINS` carries x86_64
`/nix/store/7h05jis8vbm397r7nn5w2fs42fd3cp29-buildbox-1.4.7` and reuses `BUILDBOX_PINS`' aarch64 path; the host's
casd is unchanged (the wheel's on x86, the pin on aarch64). Rejected: recc on 14-two-giants (moves the `twogiants`
leg's keys), on 11's giant (no parallel neighbour), x86_64 in `BUILDBOX_PINS` (puts nix casd on x86's PATH).
Files: tools/nix_buildbox.py
    examples/stage_cpp_toolchain.sh
    examples/19-recc-cache-only/project.conf
    examples/19-recc-cache-only/xdg_config_home/buildstream.conf
    examples/19-recc-cache-only/elements/all.bst
    examples/19-recc-cache-only/elements/giant.bst
    examples/19-recc-cache-only/elements/neighbour.bst
    examples/19-recc-cache-only/elements/recc.bst
    examples/19-recc-cache-only/elements/toolchain.bst
    examples/19-recc-cache-only/check_recc.py
    examples/README.md
    tests/unit/test_recc_is_pinned_for_both_arches.py
Proof: in the container (bst 2.8.2 in `/tmp/bstvenv`, `/usr/bin/bwrap`), `-o recc on -o giant_lines 1800`: build
`all.bst`, `bst artifact delete giant.bst neighbour.bst`, build again on the same cache. `check_recc.py` reads cold
hits 0 and misses = units, warm hits = cold misses and misses 0. Mutations: `RECC_CACHE_UPLOAD_LOCAL_BUILD: '0'`
and dropping `action-cache-enable-update` each make warm hits 0 and the check exit 1; the pin test reds on a
mutated x86_64 path and refuses a third arch. Also paste reading (b): `bga capture run` on the fixture traces the
recc processes and the shim leaves the socket's bind intact.
Size: 220
Invariant: none
Inputs: cold; warm after artifact delete; option off (no recc in the tree); x86_64 and aarch64 pins.
Class: product.

## Outcome (round 208, 2026-12-06) — 🟢 Done

**Premise:** held — recc 1.4.7 from the pinned closure runs in the sandbox against casd's `remote-apis-socket` and
writes `recc.action_cache_hit|miss` per invocation into a statsd file the element prints.

### The gap, measured

```text
$ ls examples/ | grep -i recc; grep -c recc tools/nix_buildbox.py
0
```

No example, no x86_64 recc pin. BuildStream 2.8.2's `sandbox/_config.py` `new_from_node` validates `remote-apis-socket`
keys `[path, action-cache-enable-update]` and `_sandboxbuildboxrun.py:135` turns the latter into `--nested-ac-enable-update`;
the Decision's syntax is right as written and the wheel's bundled casd and buildbox-run accepted it.

### After

```text
$ cd examples/19-recc-cache-only; export XDG_CONFIG_HOME=$PWD/xdg_config_home   # fresh XDG_CACHE_HOME each run
$ bst -o recc on -o giant_lines 1800 build all.bst          # rc=0, 5 elements, 0 WARNING lines
$ bst ... artifact log giant.bst > cold.log; bst ... artifact delete giant.bst neighbour.bst
$ bst ... build all.bst; bst ... artifact log giant.bst > warm.log
$ python3 check_recc.py cold cold.log neighbour.log      -> cold: hits=0 misses=257 units=257   rc=0
$ python3 check_recc.py warm warm.log cold.log           -> warm: hits=257 misses=0 units=257   rc=0
$ bst -o recc off show --deps all --format '%{name}' all.bst   -> no recc.bst in the list (on: recc.bst first)
```

257 = 256 generated units + `main.c`; cold + delete + warm 1m56 here. Reading (b), `bga capture run --trace-spine on`
on the same fixture, cold then warm, both `Wrapped command exit code: 0`:

```text
by_binary cold (2379 processes): recc 257  gcc 519  cc1 516  as 259  cmake 272  sh 537  ld 7  make 6
by_binary warm (1608 processes): recc 257  gcc 262  cc1 259  as 2    cmake 272  sh 537  ld 7  make 6
warm artifact log through the shim: hits=257 misses=0   (the socket's bind survived the capture's bwrap shim)
raw log, warm: 1871 spine START records and hook (argv=whole) ones for recc 257, gcc 261, cc1 259; one unit:
  recc /usr/bin/cc -MD -MT CMakeFiles/giant.dir/unit_00.c.o -MF ... -o ... -c /buildstream/.../unit_00.c
   -> /bin/sh /usr/bin/cc -c /buildstream/.../unit_00.c -M   -> .../gcc-14.3.0/bin/gcc -B... -c ... -M
        -> .../gcc-14.3.0/libexec/gcc/x86_64-unknown-linux-gnu/14.3.0/cc1 -E -quiet ... -M .../unit_00.c ...
  spine records with `cc1 -E ... -M`: 257 of 259 cc1; no compiler-proper cc1 and no `as` under a hit (as 2 = cmake's configure)
```

A hit is the readings' tree (no compiler proper, no as); a cold miss adds `gcc -c -o` -> cc1 -> as (cold gcc 519 = 2 x 257 + 5).

### Mutations verified red and reverted

| # | mutation | reddened |
|---|---|---|
| E1 | `RECC_CACHE_UPLOAD_LOCAL_BUILD: '0'` | **not red**: warm hits=257 misses=0 — recc reads it by presence |
| E2 | the `RECC_CACHE_UPLOAD_LOCAL_BUILD` line deleted | warm hits=0 misses=257, `check_recc.py warm` rc=1 |
| E3 | `action-cache-enable-update: true` deleted | warm hits=0 misses=257, `check_recc.py warm` rc=1 |
| G1 | x86_64 hash `...cp29` -> `...cp28` in `RECC_PINS` | 2 failed (pin literal, link target), 13 passed (15 after the last guard) |
| G2 | `riscv64` added to `RECC_PINS` | 1 failed (`test_only_those_two_arches_are_pinned`) |
| G3 | `stage_recc` links `bin/trexe` | 1 failed (link target) |
| G4 | `check_cold`: hits check removed | 1 failed (`test_a_cold_hit_fails`) |
| G5 | `check_warm`: hits == cold misses removed | 1 failed (`test_a_warm_log_short_of_hits_fails`) |
| G6 | `check_warm`: misses == 0 removed | 1 failed (`test_a_warm_miss_fails_beside_all_the_hits`) |
| G7 | `check_cold`: misses == units removed | 1 failed (`test_a_cold_miss_short_of_the_units_fails`) |
| G8 | `check_cold`: neighbour counters check removed | 1 failed (`test_the_neighbour_carrying_counters_fails`) |
| G9 | `action-cache-enable-update` renamed in `giant.bst` | 1 failed (`test_giant_enables_both_halves_of_the_upload`) |
A first G4/G5 run stayed green (13 passed); rebuilt so each fails on one clause alone. Verifier (Haiku): cold/warm are
guarded live only (`check_recc.py`; CI stages no bst for 19), declined: the live reading passed twice.
Verifier (Haiku, round 208): cold/warm clauses are guarded live only (`check_recc.py`; CI stages no bst for 19), declined: the live reading passed twice.

### Deviation from the Required Fix

Three. (1) `RECC_CACHE_UPLOAD_LOCAL_BUILD: '0'` does not turn upload off (E1); the Acceptance Test's mutation is the
variable deleted (E2). (2) The Decision's `giant.bst` ran every unit twice — cmake's `--target install` re-ran all 257
compiles (514 recc runs, 257 cold hits) — so `install-commands` is `cmake --install` then the `cat`. (3) Surfaces beyond
Files: `.gitignore` (`examples/19-recc-cache-only/files/`, 2 lines), and `stage_cpp_toolchain.sh` clones the sysroot
and generator into 19 as it does for 11-17; `toolchain.bst` and `recc.bst` carry `overlap-whitelist: /nix/**` (glibc and
bash store paths are in both closures, byte for byte).

```text
python3 -m pytest -n 2 -q tests/unit/test_recc_is_pinned_for_both_arches.py tests/unit/test_buildbox_is_pinned_for_aarch64.py
18 passed, 1 skipped
touching selector (267 files, -n 2): 18 failed, 6449 passed, 106 skipped. Not from this diff: the records
(tests/ci_reference.json, flake_ledger.json, touch_map.json, docs/audits/mutation.md) are not fetched in this worktree;
the 2 signal tests pass alone; the shape/Decomposition reds were fixed at integration (shape judgement).
```
