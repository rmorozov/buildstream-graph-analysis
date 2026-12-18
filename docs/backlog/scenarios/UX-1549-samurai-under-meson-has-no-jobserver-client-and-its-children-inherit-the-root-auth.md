# UX-1549: samurai under meson has no jobserver client, and its children inherit the root auth

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1522` | **Found by:** the round-184 `UX-1522` track | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_samu_under_an_inherited_auth_is_an_escape_of_its_own.py`

## Motivation

`samurai` 1.3 under meson has no jobserver client. Under `make -j2` it peaked at 6 workers against a pool of 2. Its
children inherit the root auth, so `UX-1542`'s classifier reads them as the pool's own and cannot report the escape.
Measured in the round-184 `UX-1522` track:

```text
make -j2 -> meson -> samurai 1.3     peak 6   (pool width 2)
```

## Decomposition

surfaces: the `samurai` client in `tools/jobserver/` and the escape classifier of `UX-1542`
guards: a samurai build under the pool peaks at no more than the pool width
gap: no client, and the classifier cannot see the children's auth
track: judgement

## Required Fix

Give samurai a jobserver client, or have the classifier name a child that reads the root auth without a client.

## Out of Scope

Ninja, which has a client; make's own `-j` (`UX-1543`).

## Acceptance Test

A samurai canary under `make -j2` peaks at no more than 2. Mutation: remove the client, and the canary peaks at 6 (red).

## Outcome (round 189, 2026-12-04) — 🟢 Done

**Premise:** held — the reader named nothing over a samu running 6 tools under a pool handed down a plain make.

### The gap, measured

`test_a_samu_under_a_plain_make_is_the_one_escape`'s run (scratch `samu_show.py` around it): `meson compile` on a
samurai 1.3 backend as the one recipe of a plain make 4.4.1, under the hook and one injected FIFO pool, 8 fake tools.

```text
bae00e2a4   escapes 0 []                                                tools at once 6
```

### After

```text
now         escapes 1 [('samu', 'no jobserver client', None, 6)]        tools at once 6
$ python3 -m pytest -n 2 -q <the guard>                                 6 passed in 2.90s
```

A `samu`/`samurai` (by program basename) that is not foreign, under a root with an auth, and ran a child is an escape
row; width its argv `-j` (`jobs_word`), else unknown; `width_used` its observed peak. Every row now carries `reason`:
`own pool` (minted a pool, or a make with its own width) or `no jobserver client`. meson's `samu --version` ran no
child and is no row; a samu under a foreign pool is inside that escape's row.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| B1 | `samu` dropped from `_NO_CLIENT` | the canary, the `samu -C b` fold — 2 failed |
| B2 | the ran-a-child condition dropped | the canary (2 rows), the `samu --version` fold — 2 failed |
| B3 | a foreign samu named too (`continue` dropped) | the samu-inside-`make -j8` fold — 1 failed |

B3 was green at first: the fold's foreign samu ran no child, so B2's condition hid it; it runs a `cc` now.

### Deviation from the Required Fix

The Acceptance Test (a canary peaking at no more than 2) is amended to the classifier route the Required Fix offers:
bga reads a build and never requires an intervention to answer, so the canary asserts the escape is named.
