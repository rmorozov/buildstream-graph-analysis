# UX-3060: the jobserver empties a bare `JOBS`, and a recipe that writes `-j${JOBS}` fails

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the build-system review, round 275, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_bare_jobs_is_left_to_the_recipe.py`

## Motivation

`_ninja_aware_env` (`tools/jobserver/shim_policy.py`) injects `JOBS=''` beside the auth. cmake composes `JOBS: -j%{max-jobs}`,
so the whole flag vanishes. meson, and any recipe that follows it, composes the bare `%{max-jobs}` and writes the flag
itself, so an emptied value leaves the flag without its number:

```text
$ JOBS='' ; python3 jobserver_pool.py -j${JOBS} ninja -v      # gnome-build-meta's meson-build, 203 meson elements
jobserver_pool.py: error: argument -j/--jobs: invalid int value: 'ninja'      rc 2
$ JOBS='' waf build
ValueError: invalid literal for int() with base 10: ''                        rc 2
$ JOBS='' ; bazel build --jobs=${JOBS} //...
ERROR: While parsing option --jobs=: Parameter '' does not follow correct syntax.
```

`ninja -j ${JOBS}` survives only because our ninja wrapper repairs a dangling `-j`.

## Decomposition

surfaces: `_ninja_aware_env`, `kind_job_env`'s callers in `tools/native_trace/bwrap_shim.py`
inputs: `JOBS` as `4`, `4<NL>`, `-j4`, `-j 4`, empty, absent, `1`; ninja_client, ninja_wrapper, cmake_meson, jobs_env
journey: turn the jobserver on for a GNOME build
gap: one injection serves two shapes of the same variable
track: judgement

## Decision

`Route:` a composed `JOBS` that is a bare integer is left as BuildStream set it; any other value is emptied as today. The
width stays the pool's: the ninja wrapper drops a recipe's `-j` (`bga_ninja_scan`), the make wrapper takes `-jN` as a
ceiling inside the pool, and a tool with no wrapper keeps BuildStream's own bound rather than failing.
`Rejected:` a non-empty sentinel (`JOBS=0`): ninja reads it as unlimited, make refuses it. Emptying for the ninja policies
only: GNOME's failing recipe is one of them.
`Files:` `tools/native_trace/bwrap_shim.py`, `tools/jobserver/shim_policy.py`, `tests/unit/test_a_bare_jobs_is_left_to_the_recipe.py`
`Guard:` the shim's argv over both shapes and each policy; a real `ninja -j ${JOBS}` through the wrapper holds the pool's peak
`Mutation:` empty the bare integer again; keep the `-jN` shape
`Class:` product
`Invariant:` a recipe that writes a flag before `JOBS` parses with the jobserver as it does without; a wrapped or client
tool stays within the pool, and one no wrapper covers within BuildStream's own bound
`Proof:` a BuildStream 2.8.2 build of a meson-shaped element whose recipe is `prog -j${JOBS} ninja` exits 0 with
`--jobserver`, and non-zero on the base.

## Attacks

- High: a make or ninja no wrapper covers (`gmake`, an absolute path) spent as `${JOBS:+-j$JOBS}` joined with `JOBS=''` and
  reads 4 on a pool of 2 with `JOBS=4`. Accepted, the invariant narrowed: the usual spelling, `gmake -j${JOBS}`, was
  unlimited emptied (16 of 16) and is 4 kept.
- High: `ctest -j${JOBS}` holds no token: 1 emptied, 4 kept, BuildStream's own bound. Accepted.
- Low: `JOBS` absent was injected empty, which costs `${JOBS-4}` its default. Fixed.
- Medium (code): that fix dropped a `JOBS` the project declares for a kind (`bga-jobserver-env: "JOBS=-j"`). Fixed: only the
  empty pair goes.
- Low: a quoted `make "$JOBS"` with `-jN` fails emptied, as on the base. Out of scope.

## Required Fix

The Decision's route.

## Out of Scope

Tools with no jobserver client and no wrapper (go, scons, waf, samurai) taking tokens.

## Acceptance Test

`JOBS=4` reaches the sandbox as `4` with the auth beside it under every ninja-aware policy; `-j4` still arrives empty.
Emptying the bare value reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held. BuildStream 2.8.2, 4 cores, `--max-jobs 4 --builders 4`, five elements of GNOME's meson, cmake and bare
ninja shapes, eight gcc compiles each:

```text
$ python3 -m tools.bst_native_build_tracer run --jobserver 4 --raw-log trace.log proj report.json \
    -- bst --no-interactive --max-jobs 4 --builders 4 build pools.bst
tree       jobserver   rc    cc1 at once   what failed
f49a4c261  4           255   -             m0, m1, m2: jobserver_pool.py: error: argument -j/--jobs: invalid int value: 'ninja'
branch     4           0     7             -       the pool of 4 and each builder's own implicit slot
branch     off         0     16            -       four builders of four
```

`pools.bst` stacks m0, m1, m2 (`jobserver_pool.py -j${JOBS} ninja -v -C b`), c0 (`JOBS: "-j4"`, `jobserver_pool.py ${JOBS}
ninja -v -C b`) and n0 (`ninja -v -j ${JOBS} -C b`), `manual` over the host's `/usr`, ninja 1.13.0 and make 4.4.1; `b/build.ninja`
has eight `gcc -c` of one `u.c`. At once: the overlap of the `cc1` START and END stamps in `trace.log`.

### After

`keep_bare_jobs` leaves a composed integer and an absent `JOBS` alone; `-jN` is emptied as before; a `JOBS` the project
declares in `bga-jobserver-env` stands.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | empty the bare integer again | `test_the_sandbox_sees` |
| M2 | keep `-jN` too | `test_the_sandbox_sees` |
| M3 | invent an absent `JOBS` | `test_an_absent_jobs_is_not_invented` |
| M4 | drop a declared `JOBS` | `test_a_declared_jobs_reaches_the_sandbox` |

### Deviation from the Required Fix

None. `ctest` and a make no wrapper covers read the kept integer as their own bound (`## Attacks`).
