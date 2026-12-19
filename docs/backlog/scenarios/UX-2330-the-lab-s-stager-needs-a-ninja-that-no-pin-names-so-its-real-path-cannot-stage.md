# UX-2330: the lab's stager needs a ninja that no pin names, so its real path cannot stage

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** lane L's first real-bst lab run, 2026-12-19: `python3 -m tools.vcpu.stage DEST --source examples/05-cmake-cpp-toolchain/files/toolchain` exits 2, `ninja: none staged and no pin names one` | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_lab_stages_a_pinned_ninja.py

## Motivation

`tools/vcpu/stage.py` (UX-2272) refuses a tree with no ninja (Pre-4), and examples/05's staged toolchain carries
none: `TOOLCHAIN_PINS` pins gcc, binutils and cmake only. `tools/compat_clients.py` already pins ninja 1.13.1 per
arch (UX-1480), but nothing stages it into the model toolchain, so no lab run on real bst could ever start.

## Decomposition

surfaces: `tools/vcpu/stage.py` (`--pinned-ninja`, `stage_ninja`)
guards: a stager run with the closure fetch stubbed links `usr/bin/ninja` into the pinned store path; main stages it only when asked and none is there
gap: two pin tables, and the stager reads neither for ninja
track: bounded

## Required Fix

`--pinned-ninja` stages compat_clients' ninja closure into DEST and links `usr/bin/ninja` at it, before Pre-4 runs.

## Out of Scope

Adding ninja to `nix_toolchain.TOOLCHAIN_PINS` (it would change examples/05's sysroot and its declared rows).

## Acceptance Test

With the closure fetch stubbed, `stage_ninja` links `usr/bin/ninja` to the pinned store path and `find_ninja` reads
it; `main` without the flag stages nothing. A link written elsewhere, or a stage done unasked, reds it.

## Outcome (round 230, 2026-12-19) — 🟢 Done

**Premise:** held. The stager could not stage the lab's toolchain at all.

### The gap, measured

```text
$ python3 -m tools.vcpu.stage /home/user/lab/tc --source examples/05-cmake-cpp-toolchain/files/toolchain
stage: ninja: none staged and no pin names one (nix_toolchain.TOOLCHAIN_PINS, nix_store_fetch.PINS); stage a pinned ninja first
```

### After

```text
$ python3 -m tools.vcpu.stage /home/user/lab/tc --source examples/05-cmake-cpp-toolchain/files/toolchain --pinned-ninja
ca914d9bfb22b15b16c769b5671298093addce975b0b485e0bf33d46e14840f1
usr/bin/ninja -> ../../nix/store/xlyizfr1j0c5v3yzv73zds9b0jzkqv8h-ninja-1.13.1/bin/ninja
```

The pin is compat_clients' (`xlyizfr...-ninja-1.13.1`, references the same `7nbi22...-glibc-2.40-224` the toolchain
stages; aarch64 `3x6xcdaq...`). Every lab run in round 230 staged through it.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the link written at `usr/bin/ninja-x` | `test_the_pinned_ninja_is_staged_and_found`, 1 of 1 |
| A2 | `main` stages ninja unasked | `test_main_stages_it_only_when_asked_and_none_is_there`, 1 of 1 |

### Deviation from the Required Fix

None.
