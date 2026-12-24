# UX-3362: a `notparallel` cargo element is widened by the pool

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3064`'s design, round 295, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_cargo_pinned_at_one_stays_serial.py`

## Motivation

A `notparallel` element is pinned and joins nothing (`UX-842`). The shim reads the pin off `MAKEFLAGS`, `JOBS` and `MAXJOBS`, and a cargo
element shows it as `CARGO_BUILD_JOBS=1`, which `kind_job_env` unsets beside the auth. Leaving it set would not help: cargo reads no
width of its own once it has a jobserver. cargo 1.97.0, eight independent crates, `CARGO_MAKEFLAGS` with seven tokens:

```text
CARGO_BUILD_JOBS   unset  1  2  4
rustc at once      8      8  8  8
```

`UX-3064` reads the 1 for `pyproject` alone.

## Decomposition

surfaces: `parse_element_max_jobs` and `recipe_promise` in `tools/jobserver/shim_policy.py`
inputs: `CARGO_BUILD_JOBS` as 1, 4, absent; kinds cargo, make beside it, one a shared root hides
journey: a crate whose build script cannot run beside another
gap: the pin rule reads three variables and cargo has a fourth
track: judgement

## Decision

`Route:` on `CARGO_BUILD_JOBS=1` as BuildStream composed it, for an element of kind `cargo` alone.

- No other width is composed: `parse_element_max_jobs(opts, kind)` answers 1, so the decision is `pinned`: no auth, no proxy. As for any
  pinned element (`UX-842`), a `make -j8` its recipe writes runs as it does without bga.
- `MAKEFLAGS`, `GNUMAKEFLAGS`, `JOBS`, `MAXJOBS` or a declared name is composed: it decides, as today, a form the shim cannot read (`-kj8`) included. A build script's make then holds to
  the pool, `CARGO_BUILD_JOBS` keeps its 1, and `CARGO_MAKEFLAGS=` (empty) goes beside the auth unless the project composed one. cargo reads
  that variable before `MAKEFLAGS`, finds no auth and keeps its own width. No make reads it.

```text
cargo 1.97.0, eight crates, seven tokens in MAKEFLAGS      rustc at once   tokens home
no CARGO_BUILD_JOBS                                        8               7 of 7
CARGO_BUILD_JOBS=1                                         7               7 of 7
CARGO_BUILD_JOBS=1  CARGO_MAKEFLAGS=                       1               7 of 7
CARGO_BUILD_JOBS=4  CARGO_MAKEFLAGS=                       4               7 of 7
```

Every other kind stays as it is (`UX-3540`): a `notparallel` one shows its 1 in `MAKEFLAGS`, `JOBS` or `MAXJOBS` too and is pinned by that.
`Rejected:` pinning a cargo element whatever else is composed: a build script's make then runs the composed `-j8` outside the pool, 8 at once where
it had 3. Pinning every kind: a project that sets 1 for cargo alone would lose the pool for all its make elements. The empty variable in every
kind: rustc reads it too, so one that a make starts runs 16 codegen threads on a pool of its own where the pool allowed 4.
`Files:` `tools/jobserver/shim_policy.py`, `tools/native_trace/bwrap_shim.py`, `tests/unit/test_a_cargo_pinned_at_one_stays_serial.py`,
`docs/guides/jobserver.md`
`Guard:` `tests/unit/test_a_cargo_pinned_at_one_stays_serial.py`: the shim over a stand-in bwrap and a real cargo
`Mutation:` drop the pin; pin before a composed width; pin or hide in every kind; drop the empty variable; unset the 1
`Class:` product
`Invariant:` a cargo element told 1 runs one rustc under cargo whatever else its sandbox is handed; a make the project gives a width holds to the pool as before; no other kind's
environment changes; no token is lost
`Proof:` the acceptance test's real cargo and its count of rustc at once; the environment of each kind

## Attacks

On the first design, which pinned every `cargo` element told 1 and hid the auth in every other kind:

- High: the pin freed a build script's make from the pool, 8 at once for 3. Fixed: a composed width decides first.
- High: rustc reads the empty variable too: with 2 tokens, 16 threads at once for 4. Fixed: the `cargo` kind alone.
- Medium: the empty pair placed before `MAKEFLAGS` would be rewritten to the auth. Holds: it is added last; guarded under `fd` with make 4.4.
- Medium: `record_gate_state` took `CARGO_MAKEFLAGS` for "no make reads this pool". Fixed.
- Medium: kinds are read by short name, so a junction's make element can be read as `cargo`. Its own `MAKEFLAGS` now decides.
- Medium: one caller left without the kind splits the decision. Guarded: the row, the environment and the proxy's marker.
- Low: cargo reads `01`, `+1` and, on 4 cores, `-3` as 1. Accepted: BuildStream composes a bare `1`.

The code pass, on the built head:

- High: `MAKEFLAGS=-j`, `-kj8` or `MAXJOBS=-j8` was no width to the shim, so the element was pinned and its make ran 8 to 12 at once for 3. Fixed: anything
  composed in a variable the shim reads, a declared name, or make's own `GNUMAKEFLAGS` leaves the element joined (the last two found by the pass on the fix).
  A `make -j8` in the recipe itself is the pin's own rule (`UX-842`), above.
- Medium: `01` moved a wheel's decision. Fixed: only a bare `1` is read, as on the base.
- Medium: a rustc that the element's make starts reads the empty variable: 16 threads for 3. Accepted here; `UX-3540` holds the way out.

## Required Fix

`CARGO_BUILD_JOBS=1` pins an element whose kind is `cargo`, and its decision row reads `pinned`. Decide whether it pins the other kinds too: a
project that sets it for every element gives a `notparallel` make element both.

## Out of Scope

A width between 1 and the pool.

## Acceptance Test

A cargo element with `CARGO_BUILD_JOBS=1` is handed no auth, and its real cargo runs one rustc at a time; with 4 it holds to the pool.
Dropping the variable from the pin rule reddens it.

## Outcome (session, 2026-12-24)

**Premise:** held. [`shared_root.py`](../../audits/data/round-305-shared-root/shared_root.py), bubblewrap 0.9.0, cargo 1.97.0, eight crates, three tokens beside the slot:

```text
kind cargo                           rustc at once, base   branch   decision   tokens home
CARGO_BUILD_JOBS=1                   4                     1        pinned     3 of 3
CARGO_BUILD_JOBS=1  MAXJOBS=4        4                     1        joined     3 of 3
CARGO_BUILD_JOBS=4                   4                     4        joined     3 of 3
```

### Mutations verified red and reverted (11)

| mutation | failed |
|---|---|
| drop the pin | 5 |
| pin before a composed width | 4 |
| pin every kind | 5 |
| hide the auth in every kind | 5 |
| drop the empty variable | 4 |
| unset the 1 | 6 |
| write the empty variable over a composed one | 1 |
| write it with no auth | 1 |
| read the gate's silence off the variable's name | 2 |
| ask the proxy, or write the row, with no kind | 1 and 1 |
| pin beside a width the shim cannot read, whole, in `GNUMAKEFLAGS`, in a declared name | 4, 1 and 1 |

### Deviation from the Required Fix

The 1 pins a `cargo` element only where nothing gives its make a width. Other kinds are not pinned; what a cargo told 1 does there is `UX-3540`.
