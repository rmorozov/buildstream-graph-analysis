# UX-2211: admission draws the element's implicit slot from the one vault

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2210 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-1005`'s admission takes one token from its own FIFO, `BST_TRACE_ADMISSION_POOL`, sized to the jobserver
width, while the recipes' `make` draws from the vault: two pools metering one CPU. The vault cannot see a
`notparallel` element (pinned at 1, no auth, `UX-2016`), and the make inside an admitted sandbox still counts
an implicit slot the vault never lent. The single-jobserver goal needs one pool before any BuildStream patch.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py` (`run_admitted`, the admission client), `tools/jobserver/admission.py`,
`tools/jobserver/controller.py` (the seed), `tools/bst_native_build_tracer.py` (pool sizing),
`docs/design/jobserver-protocol.md` (the pool, the actors, the invariant)
guards: the jobserver harness walk extended with an admitted sandbox per kind (pinned, make, ninja)
gap: admission and the vault are two pools
track: from UX-2210's Decision

## Required Fix

The admission token comes from the vault and is the implicit slot of the element's top client; the vault seeds at
`ceiling`, not `ceiling - 1`, since every implicit slot is now lent explicitly; a pinned element holds its one
token for its sandbox's life. The separate admission FIFO goes.

**Invariant:** at every tick, tokens held by admitted sandboxes plus tokens held by their clients plus the vault
equal `ceiling` (the conservation row of `jobserver-protocol.md`, with admission inside it).

**MVP slice (Ruslan, 2026-12-15):** under `--bst-patch jobserver` the merge is built in: `UX-2213`'s builder token
comes from the vault, the shim's admission FIFO stays off and the vault seeds at `ceiling - 1` whatever `--builders`
says (bst's first build is the free implicit slot, so `ceiling - 1` tokens give `ceiling` slots; UX-2210's
Decision). The patched-mode seed
and the admission switch-off ride the MVP; admission drawing from the vault in unpatched runs comes after.

## Out of Scope

Ranking admissions (`UX-1005` track C stays as it is); the BuildStream patch.

## Acceptance Test

`tests/unit/test_admission_draws_from_the_vault.py`: a seeded walk with injected faults (`UX-1492`) over admitted
pinned and make sandboxes holds the invariant at every tick; mutation: seed at `ceiling - 1` or read admission
from a second FIFO, and the walk reds (container).
