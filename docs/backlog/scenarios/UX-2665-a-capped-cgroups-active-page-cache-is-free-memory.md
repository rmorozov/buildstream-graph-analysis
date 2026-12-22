# UX-2665: a capped cgroup's active page cache reads as memory in use

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2610 | **Found by:** `UX-2610`'s breaker pass 3 (round 249) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_patched_pool_fits_the_memory.py

## Motivation

Under a cgroup cap `read_build_memory` takes usage less `inactive_file`. A file read twice is on the active list, which
the kernel also gives back, and which `MemAvailable` counts as free on an uncapped host. A real 1.5 GiB v1 cgroup after a
1 GiB file was written and read back:

```text
482 MiB free by the gate, 1 MiB of RSS; a 900 MiB heap then fits
```

On main that holds adds. With `UX-2660`'s ticket it takes builds: 28 GiB cap, 20 GiB of cache, 8 builds to 3.6.

## Decomposition

surfaces: `tools/jobserver/memory.py` (`_working_set`, `read_build_memory`), `tools/jobserver/controller.py` (the patched gate's reader)
guards: a cap with 20 GiB of `active_file`, patched and stock
gap: the cap's reading and the host's define free differently
track: one Decision with `UX-2610`, round 249

## Required Fix

The patched gate's reading takes `active_file` off the usage too.

## Out of Scope

A stock run, the Broker and the preflight, which keep the kubelet's working set.

## Acceptance Test

The cap above reads 21 GiB free patched and 1 stock; mutation: `inactive_file` alone (container).

## Outcome (round 249, 2026-12-22) — 🟢 Done

**Premise:** held, on a real 1.5 GiB v1 cgroup: 482 MiB read free, a 900 MiB heap then fitted.

### The gap and the close, measured

```text
28 GiB cap, 20 GiB of active file   main 1 GiB free, v11 21 GiB free (patched), 1 (stock)
builds, 2 GiB jobs                  v3 with the ticket 8 -> 3.6, v11 8.0
```

The patched gate's reading takes `active_file` off too; the Broker, the preflight and a stock run keep the working set.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| S | active cache counts as used | `test_a_caps_active_page_cache_is_free_memory` |
| S2 | v1's name not read | `test_a_caps_page_cache_is_read_by_its_own_name[v1]` |
| S3 | no active file, no inactive one | `test_a_caps_page_cache_is_read_by_its_own_name[no-active-file]` |
| T | stock takes the cache off too | `test_a_caps_active_page_cache_is_free_memory` |

### Deviation from the Required Fix

None.
