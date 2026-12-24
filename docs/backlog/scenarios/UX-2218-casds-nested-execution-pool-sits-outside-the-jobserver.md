# UX-2218: casd's nested-execution pool sits outside the jobserver

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2210 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_recc_keeps_its_token_while_casd_compiles_here.py`, `tests/unit/test_a_compile_in_casds_pool_is_flagged.py`

## Motivation

BuildStream 2.8.2 starts `buildbox-casd --jobs=builders×max-jobs` (`_context.py:743`,
`_cas/casdprocessmanager.py:108`) for actions sent through `remote-apis-socket` (recc inside a sandbox). Those
actions run beside the pool, not under it, so a project using nested recc oversubscribes past any single pool.

## Decomposition

surfaces: the launcher module (casd's argv), the recc wrapper rows of the recc lane
guards: a patched run's casd `--jobs` value
gap: a third parallelism pool
track: judgement: patch casd's `--jobs` to 1 and gate recc's local executions on tokens, or leave it and say so

## Required Fix

Decide and record: either the patch rewrites casd's `--jobs` and the recc wrapper takes a token per local action,
or the capture says when nested execution is live beside the pool.

## Out of Scope

A buildbox-casd change in C++.

## Acceptance Test

Under the patch a nested-execution element's local actions are counted by the pool, or the capture prints one line
naming the unpooled concurrency (container).

## Outcome

**Premise:** partly false. casd's `--jobs` is a ceiling, not a load: each action has a recc waiting for it, and that recc is a
make's job, so it holds a token. What broke the count was recc giving the token back (`UX-3181`).

### Measured

4 vCPU container, BuildStream 2.8.2, examples/19 without `RECC_CACHE_ONLY` (257 units, all `execute_remote`, casd
`--jobs` 4 builders x 4), the most compilers alive in a 20 Hz read of `/proc`, host-wide:

```text
arm                                        compilers  in casd  reccs  pool's books
jobserver off                                      7        3      5  -
auto                                               4        3      5  balanced
auto, --bst-patch jobserver                        4        2      5  balanced
auto, RECC_USE_JOBSERVER=1, before UX-3181        13        9    131  surplus 1
auto, RECC_USE_JOBSERVER=1, with it                5        3      5  balanced
```

The fifth compiler in the last row is one sample of 1,040; before the fix 461 of 959 were over 4.
The commands and the sampler: [commands](../../audits/data/round-282-recc/commands.txt) 2.

### Decision

casd's `--jobs` stays as BuildStream sets it, and no line is printed: under the patch the pool counts each local action. The
`recc-compiled-elsewhere` finding said "outside the jobserver"; it now says outside the sandbox Plane 2 hooks. Actions
that leave the host are `UX-3182`.

### Mutations

The guard is `UX-3181`'s; its Outcome holds the five mutations that redden it.

### Deviation from the Required Fix

None of its two routes: the count held once recc kept its token.
