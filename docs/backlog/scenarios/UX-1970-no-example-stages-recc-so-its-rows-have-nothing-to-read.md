# UX-1970: no example stages recc beside casd's remote-apis-socket, so the recc rows have nothing to read

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the recc lane, 2026-12-06 (readings in /mnt/project-files/recc-lane-2026-12-06/readings.md) | **Serves:** R1, R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

UX-1808, UX-1812 and UX-1813 read recc's process tree and metrics, but no example sandbox carries recc and no
element is served an action cache, so every one of them would be written against synthetic records only.
nixos-25.11's `buildbox-1.4.7` ships `bin/recc`; staged with `nix_closure` it runs on the host and writes
`recc.action_cache_hit|miss` per invocation (readings §1-4).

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
