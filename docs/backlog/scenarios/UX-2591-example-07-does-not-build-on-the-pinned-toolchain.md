# UX-2591: `examples/07-declared-vs-used-dependencies` does not build on the pinned toolchain

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-1807, round 244, 2026-12-22 | **Serves:** R2 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Lows:** `guides` · stops

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bst build all.bst` on a fresh checkout after `examples/stage_cpp_toolchain.sh` (BuildStream 2.8.2, this container):

```text
/buildstream/dep-usage-example/user.bst/user.cpp:1:10: fatal error: base.hpp: No such file or directory
```

`base.bst` installs to `/usr/include`, and the pinned nix gcc does not search it. No CI job builds this example, so
nothing reported it. `UX-1807`'s fixture was captured with `environment: CPATH: /usr/include` on `user.bst`.

## Required Fix

Give `examples/07-declared-vs-used-dependencies/elements/user.bst` and `unrelated.bst` the include path the other C++
examples use, and build the example in the `bst-examples` job of `.github/workflows/ci.yml`.

## Out of Scope

The toolchain's own search path.

## Acceptance Test

`bst build all.bst` succeeds in `examples/07-declared-vs-used-dependencies`, and the `bst-examples` job builds it.
Removing the include path reddens that job.
