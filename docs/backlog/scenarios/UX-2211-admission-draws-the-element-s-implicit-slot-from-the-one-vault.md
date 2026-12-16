# UX-2211: admission draws the element's implicit slot from the one vault

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2210 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_patched_pool_seeds_its_full_width.py

The guard covers the MVP slice; the full row's Acceptance Test file is still to write.

**Partial:** the patched slice landed (`d6e50eb8f`: the patched seed is `max(0, capped_width-1)`); the unpatched half, admission drawing from the vault, remains open.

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

## Outcome (UX-2211 track, MVP slice only, 2026-12-15)

**Premise:** held for the MVP slice (the patched seed; the admission FIFO was already off, `bst_patch_refusal` refuses
`BGA_ADMISSION=1`). Admission drawing from the vault in unpatched runs, the rest of this row, is not done.

### The gap, measured

The guard run on `7b54da8bf`'s code (16 cores, `--builders 16`, max-jobs 8, `--bst-patch jobserver`):

```text
$ python3 -m pytest -q tests/unit/test_the_patched_pool_seeds_its_full_width.py     (at 7b54da8bf)
9 failed, 6 passed     patched seed 0 at share 1.0 and 0.5 (want 15 and 7); without --builders, 7 at 1.0 (want 15)
```

### The close, measured

```text
$ python3 -m pytest -n 2 -q tests/unit/test_the_patched_pool_seeds_its_full_width.py tests/unit/test_the_auto_seed_opens_at_bsts_own_max_jobs.py
24 passed
```

Patched `--builders 16` and none: 15 / 7 / 0 at share 1.0 / 0.5 / 0.05; unpatched `--builders 16`: 0 and 0; unpatched
without: 7 and 3; a typed seed (5) and `n` (11) unchanged; `take_snapshot` seeds "0" unpatched, "15" patched.

### Mutations

| Mutation | Reddens |
|---|---|
| keep `cores - builders` under the patch (`cli.py` headroom) | 9 failed, 8 passed |
| keep the max-jobs clamp under the patch (`tracer.py` `seed_width`) | 2 failed, 15 passed |
| drop the 0 floor (`_io.opening_seed`) | 2 failed, 15 passed (share 0.05 reads -1) |
| `take_snapshot` drops `patched=` | 1 failed, 16 passed |
| `--jobserver=auto` spelling drops `patched=` | 2 failed |
| `--bst-patch=jobserver` spelling not read | 2 failed |
| `--jobserver auto` spelling drops `patched=` | 5 failed |
| `allow_abbrev=False` dropped on the tracer's `run` parser, or on the snapshot parser (verifier finding) | 2 failed, 15 passed (each) |

### Deviation

An abbreviated `--bst-p jobserver` is refused (exit 2) by `allow_abbrev=False` on both parsers, since `bga.cli` reads the flag as a token.

`opening_seed` takes no `patched` parameter: `main` passes `args.jobserver` where it passed `project_max_jobs`, so
`_io.py` is untouched. `seed_bound` reads "cores" (not a new value) when the share does not clamp, "cgroup" when it does.
