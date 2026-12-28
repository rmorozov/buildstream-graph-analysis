# UX-1940: `cli.md:1365` says `--jobserver-capacity` defaults to `os.cpu_count()`, and `UX-1662` made the default the CPUs the job may use

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 48, 2026-12-07 | **Serves:** an operator on a cpuset-confined runner reading what the pool's width is compared against | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

```text
$ grep -n "defaults to .os.cpu_count" docs/guides/cli.md | cut -c1-60
1365:- `bga capture run --jobserver-capacity N` (`UX-845`) — overrides the host core count ... defaults to `os.cpu_count()`.
$ python3 -m bga.cli capture run --help | grep -A2 -- "--jobserver-capacity N$"
  --jobserver-capacity N   UX-845: override the host core count the dynamic pool compares busy cores against (default: usable CPUs).
$ grep -n "def pool_capacity" -A3 tools/bst_native_build_tracer.py | tail -2
    """The dynamic pool's capacity: `--jobserver-capacity`, else `usable_cpus()`; ..."""
    return requested if requested else usable_cpus()
```

`UX-1662` (closed in this window) changed the default to `usable_cpus()` (the affinity mask, then the tightest cgroup quota);
the flag's help says so, `cli.md` does not.

## Decomposition

surfaces: `docs/guides/cli.md` (line 1365)
guards: none
gap: a code row changed a flag's default and the guide sentence under an earlier row did not restate it
track: judgement

## Required Fix

Line 1365 reads "defaults to the usable CPUs (the affinity mask, then the tightest cgroup quota; `UX-1662`)".

## Out of Scope

`UX-1936`..`UX-1938`, which are about the quota against the affinity set in the busy read, not the prose.

## Acceptance Test

`grep -c "defaults to .os.cpu_count" docs/guides/cli.md` prints 0.

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): the row's own grep; fixed by 616b604d3 (review 53), later reworded for UX-2252.

```text
grep -c "defaults to .os.cpu_count" docs/guides/cli.md -> 0
cli.md:1888 ... defaults to the CPUs the build may use (affinity, then the cgroup quota, `UX-2252`).
```

Control: 616b604d3's diff removes the line 'defaults to `os.cpu_count()`'
