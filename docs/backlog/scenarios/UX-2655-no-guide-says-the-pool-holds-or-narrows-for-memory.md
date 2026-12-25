# UX-2655: no guide says the pool holds or narrows for memory, or what `--bst-patch` changes in that

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 55, 2026-12-22 | **Serves:** an operator running `--jobserver auto` on a host or a capped agent the build can fill | **Topic:** docs | **Area:** tools/jobserver | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_guide_says_how_the_pool_reacts_to_memory.py`

## Motivation

Without a plan the pool reads measured RSS against free memory (`UX-1134`), and round 249 (`UX-2610`, `UX-2660`..`UX-2666`)
gave the patched pool sums of its own: it posts a withdraw ticket, waits for a make's token and grows back. The sums are in
`jobserver-protocol.md`; no guide has a sentence on them:

```text
$ git grep -c "rss_over\|MemoryGate\|UX-1134\|UX-26[16]" -- docs/guides; echo rc=$?
rc=1
$ git grep -n -o "writes or withdraws a token every 250ms from .cpu_busy_cores. and, where present, ./proc/pressure/cpu." -- docs/guides
docs/guides/cli.md:1452:writes or withdraws a token every 250ms from `cpu_busy_cores` and, where present, `/proc/pressure/cpu`
```

`cli.md`'s bullet names the CPU inputs and, for memory, the `--plan` broker alone. `jobserver.md` says "Check it on
memory-tight agents" and that the patched pool "caps them all at the ceiling". A reader whose pool sits below its
ceiling finds `rss_over_width` in the ledger and no page to read it by but a design one.

## Decomposition

surfaces: `docs/guides/jobserver.md` (What it costs; the patch section's table), `docs/guides/cli.md` (the `--jobserver-pool` bullet)
guards: none; `test_docs_links_and_commands.py` reads the links either adds
gap: shipped behaviour with no sentence; the source is `jobserver-protocol.md`'s "The memory gate's sums" and `memory.py`
track: judgement

## Decision

A section of its own, *When memory is short*, since the cost list and the patch section both need it. It says what a user sees
and which four causes to count; the sums stay in the protocol page.

## Required Fix

`cli.md`'s bullet names memory among the controller's inputs without `--plan`. `jobserver.md` says what a user sees: no
token is added while one more job would not fit, the pool narrows when what runs does not, under `--bst-patch` it asks
bst for a token back and later regrows, a cgroup cap counts, and which ledger causes say so. It links the protocol's sums
and does not restate them.

## Out of Scope

The gate's behaviour; `UX-2667`.

## Acceptance Test

`git grep -c "rss_over" -- docs/guides/jobserver.md` reads at least 1, `cli.md`'s bullet names the memory reading outside its
`--plan` sentence, and `test_docs_links_and_commands.py` is green.

## Outcome

**The gap and the close**

```text
$ git grep -c "rss_over" -- docs/guides/jobserver.md      main: no match    now: 2
$ python3 -m pytest -q tests/unit/test_the_guide_says_how_the_pool_reacts_to_memory.py
12 passed
```

The section also says what the row did not ask for: `--jobserver-pool fixed` watches no memory, and the pool goes by the jobs it has seen, so
several that outgrow them at once can still be killed.

**Mutations**

| mutation | red |
|---|---|
| the guide's `rss_over` row deleted; an action dropped from `memory_psi`'s | 1 failed each |
| a fifth cause in `MEMORY_CAUSES` | 1 failed |
| the pressure bound 10 to 20; a check every 0.5 s | 1 failed each |
| `cli.md`'s memory clause removed | 1 failed |
| the controller given no memory gate | 3 failed |
| a verdict given on an unsettled job; the 4 GiB slot cap off | 1 failed each |
| "It narrows" to "It never narrows" | 1 failed |

**Verifier: HOLD, answered.** The first text was true for stock without `--plan` only. With `--plan` the pool measures no running job; stock does not narrow
while a job is larger than any finished one; the patched pool counts a slot at 4 GiB at most. Each is now said, and the guard runs eight of the section's
sentences through `PoolController.tick`.

**Deviation from the Required Fix:** none. No build was run for this row: the behaviour is `UX-2610`'s and `UX-2660`..`UX-2670`'s, read from
`controller.py` and `memory.py`.
