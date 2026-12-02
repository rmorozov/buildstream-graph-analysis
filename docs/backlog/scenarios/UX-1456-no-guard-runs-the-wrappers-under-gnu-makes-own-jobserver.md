# UX-1456: no guard runs the token-holding wrappers under GNU make's own jobserver, so oversubscription and token loss pass

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-846, UX-1452 | **Blocks:** — | **Found by:** the jobserver corner-case inventory, 2026-11-30 (Ruslan's thread): every wrapper guard drives a FIFO the test seeded, none a real make | **Serves:** every jobserver capture with a token-holding wrapper | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_gnu_make_and_the_wrappers_share_one_ceiling.py`

## Motivation

The wrapper guards seed their own FIFO and count it back. None puts
the wrapper where it lives - inside a make recipe, drawing from make's
pool beside make's own job slots - so two failures no guard sees:
holding more threads than the tokens read (oversubscription), and a
release that leaks or mints. make itself is the witness for the second:

```text
$ make -j16 (a wrapper that never writes its tokens back)
make: INTERNAL: Exiting with 4 jobserver tokens available; should be 16!
rc=0
```

The build still exits 0.

## Decomposition

Input classes: `-j1` (no jobserver), `-j2`, `-j4`, `-j16` with more
targets than slots and with fewer; a `+` recipe line (fds kept) and one
without (fds closed, auth kept). Journey: a make element whose recipe
links through a wrapped `ld.lld`.

## Required Fix

A guard over the host's make 4.x: a fake linker logs start and end in
nanoseconds with its `--threads` width; the peak of the summed widths
stays at or under `-jN`, and make's stderr carries no `jobserver
tokens` line.

## Out of Scope

make 4.4's `fifo:` style: the host has 4.3; the `bst-examples` switch
arms carry 4.4.

## Acceptance Test

Five `-j`/target shapes on `+` lines hold the peak; three linkers under
`-j16` take spare tokens; a line without `+` runs every linker at width
1 with the warning. A wrapper that over-claims, leaks or mints reddens.

## Outcome (round 179, 2026-11-30) — 🟢 Done

**Premise:** held — measured above; nothing in the suite ran a real make
under a wrapper outside the CI-only `bst-examples` captures.

### After

```text
$ python3 -m pytest -q tests/unit/test_gnu_make_and_the_wrappers_share_one_ceiling.py
7 passed in 5.73s
```

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | `bga_held=$cap` (claims tokens it did not read) | 3 of 7: peaks past `-jN` |
| A2 | `bga_release` writes nothing back | 3 of 7: make's exit count |
| A3 | `bga_release` writes two per token | 3 of 7: make's exit count |

A2 stayed green until the exit-count clause existed: make finishes on
its implicit token whatever leaks, so completion is no witness.

**Verifier notes, answered.** A start and an end on the same nanosecond
are now counted start first, so the peak can read high, never low. Only
make 4.3's pipe pair runs here; 4.4's `fifo:` is the `bst-examples`
switch arms'. A leak needs spare slots to show, which is why the
`-j16` shapes carry the exit-count clause.

### CI on `0ced0dea`

The runner's make passed no auth to a line without `+`, so the wrapper had nothing to name and stderr was
empty (`test (3.12)`, job 142467540878). The guard now asserts the message only when the fake tool saw an
auth in MAKEFLAGS. Mutation: the wrapper's `unavailable` line removed - red here, where make 4.3 keeps the auth.
On `7d6b3bc8` the runner's make kept a `fifo:` auth (make 4.4), which stays reachable on such a line, so the
wrapper joined and said nothing. The message is now required for an fd-pair auth only.

### Deviation from the Required Fix

None.

### Review answered (PR #361)

Finding 4: the guard ran the host's make, so its auth style was whatever the host shipped (4.3 pipe, 4.4.1 fifo).
It now runs the pinned make 4.4 on `--jobserver-style=pipe` and `fifo`, both parametrized, and the plain-line case
asserts the style it asked for (`auth == fds|fifo`). Mutation: drop the style flag from the make argv ->
`1 failed, 13 passed` (the plain-line case; the others hold their peak on either style).
