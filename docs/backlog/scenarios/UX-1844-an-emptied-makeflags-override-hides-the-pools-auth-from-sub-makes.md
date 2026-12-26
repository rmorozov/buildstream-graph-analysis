# UX-1844: a make or a tool below a gated make takes no auth, or the wrong one, and leaves the pool

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 203's fourth breaker pass (`P2.mk`, `P3.mk`, scratch) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `make-client` · over-pool

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A wrapped make given `MAKEFLAGS=-j3` (also `:=`, or `MAKEFLAGS=-k` with an option `-j3`) is rewritten to an empty
`MAKEFLAGS=` override; under a 4.4.1 `-j6` pool, `ceiling` mode, a `$(MAKE)` chain 2 or 3 deep peaks at 1, against
3 for `-j3` alone and for `MAKEFLAGS+=-j3`: the override hides `--jobserver-auth` from recipes, so each sub-make
runs serial. The user's own `MAKEFLAGS=-k` does the same in plain make. It also escapes, one level down (the
steward's breaker on 7e737b80): a recipe's `$(MAKE) -j6` under `MAKEFLAGS=-j3` finds no auth and runs 6 under a
pool of 4, 10/10 on 4.2.1, 4.3 and 4.4.1 under dash and bash, on main too.

**Priority, 2026-12-25:** High until the gate; Ruslan lowered it to Medium. `jsgate.so` feeds the pool such a make mints (`UX-1854`), so this is left
where the gate does not load: a static make, or a musl or older glibc sandbox (`UX-2045`).

**Priority, 2026-12-26:** High again, Ruslan's decision. The case above also escapes with the gate loaded, so the reason for Medium is gone.

## Joined in round 325

One cause: below the top make, whoever asks for a token is told by an inherited word or descriptor that something in between can hide, close or replace. **Seen again with the gate loaded:** `$(MAKE) -j6` under `MAKEFLAGS=-j3` ran 6 jobs over a pool of 4 on 4.2.1, 4.3 and 4.4.1, so the note of 2026-12-25 above, that this is left only where the gate does not load, does not hold.

This row was "an emptied MAKEFLAGS override hides the pool's auth from sub-makes".

- [`UX-1932`](UX-1932-a-relay-that-refuses-its-procfd-auth-runs-make-uncapped.md) a relay that refuses a `/proc/self/fd/N` auth still runs make on that pool, with no ceiling. *Seen again: wrapper trusts a procfd auth the relay then refuses.*
- [`UX-2047`](UX-2047-an-auth-whose-fd-is-closed-on-entry-lets-a-sub-make-run-ungated-and-say-cannot-see-a-parents-pool-the-gate-nev.md) an auth whose fd is closed on entry lets a sub-make run ungated, and say() cannot see a parent's pool the gate never saw. *Seen again: a closed auth fd leaves the sub-make ungated, silently.*
- [`UX-3540`](UX-3540-a-cargo-told-one-job-in-another-kinds-element-is-widened-by-the-pool.md) a cargo told one job in another kind's element is widened by the pool. *Filed after 2026-12-13, not run again.*
- [`UX-3665`](UX-3665-a-wrapper-takes-another-programs-name-or-descriptor-for-the-pools.md) a wrapper takes another program's name or descriptor for the pool's. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `bga_make_mf`'s rewrite in `_common.sh`
guards: a 2- and 3-deep `$(MAKE)` chain under a pool, the width the `-j` ceiling
gap: the rewrite keeps the override's reset of the inherited flags
track: judgement — keep the user's override as theirs, or carry the auth through it

## Required Fix

A sub-make under a rewritten `MAKEFLAGS=` override joins the pool, at the ceiling the dropped `-j` named.

## Out of Scope

An override the user wrote with no `-j` (make's own behaviour).

## Acceptance Test

`P2.mk`/`P3.mk` under a 4.4.1 `-j6` pool, `ceiling`, `MAKEFLAGS=-j3`: peak 3. Mutation: the fix undone (red).

Each joined row's own case passes too, or has ended with a reason.
