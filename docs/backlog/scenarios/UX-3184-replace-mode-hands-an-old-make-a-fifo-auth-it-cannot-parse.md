# UX-3184: `--wrapper-dir-mode replace` hands an old make a `fifo:` auth it cannot parse

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3181`'s second breaker pass, round 282, 2026-12-23 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Low:** `tools/native_trace/bwrap_shim.py` · unrun-mode

**Guard:** `tests/unit/test_replace_mode_hands_no_make_an_auth_it_cannot_read.py`

## Motivation

An element with no known kind whose recipe reads `JOBS` or `MAXJOBS` is not probed for its make's version, and the shipped
make wrapper turns `fifo:PATH` into a pair for a make before 4.4 (`UX-1799`). `replace` mounts the operator's directory
only, so with no `make` in it the sandbox's make 4.3 gets the path and the build stops:

```text
augment  fifo  MAXJOBS=4  rc 0  --jobserver-auth=9,9
replace  fifo  MAXJOBS=4  rc 2  make: *** internal error: invalid --jobserver-auth string 'fifo:/tmp/bgt/js.fifo'.  Stop.
replace  fifo  JOBS=-j4   rc 2  the same line
replace  fd    MAXJOBS=4  rc 0  --jobserver-auth=3,3
```

Repro: [`replace_mode.py`](../../audits/data/round-282-recc/replace_mode.py), GNU Make 4.3. It is the second breaker Low in `bwrap_shim.py`'s modes
no test runs, after round 245's two.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py` `sandbox_make_auth_style`
inputs: augment, replace with a make and without one; make 4.3 and 4.4.1; a kind that is known and one that is not
gap: the version probe is skipped on the word of a wrapper that `replace` leaves out
track: judgement

## Decision

`Route:` where no shipped `make` wrapper is mounted (`replace`, or no wrapper directory), any policy that hands out `MAKEFLAGS` has its
sandbox make probed, and one that is there and below 4.4 takes the fd pair, from which the existing rules follow: a policy whose reader
is no make scrubs it and leaves the recipe's own `-jN`. An absent make, unless the element's kind names one, or a newer make keeps the `fifo:`; one whose probe timed out does not. `augment` is untouched.
`Rejected:` mounting the shipped `make` under `replace`: the guide promises only the operator's directory. Reading whether that
directory has a `make`: it may be any script.
`Files:` `tools/native_trace/bwrap_shim.py`, `tests/unit/test_replace_mode_hands_no_make_an_auth_it_cannot_read.py`
`Guard:` `tests/unit/test_replace_mode_hands_no_make_an_auth_it_cannot_read.py`: a stand-in bwrap, make 4.3 and 4.4.1, `MAXJOBS`, `JOBS` and a
composed `MAKEFLAGS`, both modes and both auth styles
`Mutation:` skip the probe under `replace`; take an absent make for an old one
`Class:` product
`Invariant:` no make is handed an auth it cannot read
`Proof:` `replace_mode.py`'s eight rows end 0 on make 4.3 and on 4.4.1.

## Attacks

- High: a probe that timed out read as "absent", and make 4.3 got the path. Fixed: a third answer, not kept.
- High: ninja 1.13 beside make 4.3. Fixed by the route: every policy that hands out `MAKEFLAGS`.
- High: `replace` with no `ninja` in the operator's directory runs ninja 1.11 at the host's width. Fixed as `UX-3361`.
- Medium: a recipe that reuses the pair's fds (`exec 3>log`) loses the pool. Accepted; the wrapper contract says so.
- Medium: an operator's directory with an older make than the sandbox's, and a forced `fifo` on make 4.3, still end 2. Accepted: both are
  the operator's word.

The code pass, on the merged head:

- High: a policy read off a composed `MAKEFLAGS=-j4` counted as naming a make, so with none in the sandbox a Python's ninja got the pair and ran
  6 at once where the base had 2. Fixed: only an element's kind names its make.
- High, on make 4.3 with `MAXJOBS`: the same Python's ninja 1.13 cannot read the pair, and runs as it does with no pool. Accepted: the make
  stops on the path, and no one auth serves both. `augment`, the default, serves both.

## Required Fix

Under `replace`, an element that would hand a make `MAKEFLAGS` is probed whatever its kind, or gets no auth where the probe
cannot run.

## Out of Scope

An operator's own `make` wrapper that mangles the auth ([wrapper-contract.md](../../guides/wrapper-contract.md)).

## Acceptance Test

The four rows above each end 0, on make 4.3 and 4.4.1; the guard reddens with the probe skipped under `replace`.

## Outcome (session, 2026-12-24)

**Premise:** held. `python3 docs/audits/data/round-282-recc/replace_mode.py`, bubblewrap 0.9.0, make 4.3, on the branch:

```text
augment  fifo  MAXJOBS=4  rc 0  --jobserver-auth=9,9
augment  fifo  JOBS=-j4   rc 0  --jobserver-auth=9,9
replace  fifo  MAXJOBS=4  rc 0  --jobserver-auth=3,3
replace  fifo  JOBS=-j4   rc 0  no auth, the recipe's own -j4
replace  fd    MAXJOBS=4  rc 0  --jobserver-auth=3,3
```

The guard runs both makes (4.3 and 4.4.1 pinned), `MAXJOBS`, `JOBS` and `MAKEFLAGS`, with a ninja in the sandbox and without: 24 of its
36 cells are `replace`, and make 4.4.1 keeps the `fifo:`.

**Mutations**, each reverted:

```text
no probe under replace         6 failed
an absent make is an old one   4 failed
no answer is an absent make    1 failed
a composed width names a make  2 failed
```

**Deviation:** none. `UX-3361` is its neighbour, found by the design pass.
