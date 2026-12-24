# UX-3273: a hit from the shared cache and one from this machine read the same

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capture_names_the_cache_it_waits_for.py`

## Motivation

The shared server earns its cost only on hits this machine did not already have. recc asks casd, casd asks the server when it has no result, and
recc counts one hit either way. casd's own counters tell them apart and BuildStream starts it without them. What is left on disk does
([commands](../../audits/data/round-287-recc/commands.txt) 1), the files under `actioncache/objects`:

```text
build                         files before   after   hits   misses   new files less misses
first, any server                        0     257      0      257                       0
second machine                           0     257    257        0                     257
same machine again                     257     257    257        0                       0
```

## Decomposition

surfaces: the capture's own before-and-after readings, its host network counters, the report
inputs: an expired entry; two builds on one cache; a build that is not through recc; a read-only cache; a server on this host
journey: is the server worth its disk and its egress
gap: no figure says where a hit came from
track: judgement

## Decision

By name, not by count: the action results in casd's store after the build and not before, less those recc made here. Those are its uploads and
its remote runs, not its misses: a unit whose lookup failed is compiled and stored too, 206 of 257 with the server killed. `tools/cache_watch.py`
runs only when BuildStream's configuration names a server. Unread, with its reason: another casd on this cache during the build, a
result gone, recc's metrics not whole, a count that does not fit recc's hits. The bytes are the host's, outside loopback, and say so.
Files: `tools/cache_watch.py`, `tools/native_trace/recc_worth.py`, `bga/recc_findings.py`
Mutation: misses in place of uploads; a count in place of names; each reason ignored; the watch run with no server
Class: product
Invariant: with no server in BuildStream's configuration a capture reads, starts and says nothing it did not before

## Required Fix

Per build: shared hits as new action-cache files less misses, and the bytes the host received and sent outside loopback, with the reason
when either cannot be read (a second build on the same cache, an expiry during the build). Say that bytes are the host's, not recc's.

## Out of Scope

Per element: nothing recc 1.4.7 or casd leaves behind says it.

## Acceptance Test

The three rows above read as 0, 257 and 0 shared hits; a second `bst` on the same cache during the build makes the figure unread, with its
reason (container).

## Outcome

Closed 2026-12-24, round 297. The Acceptance Test's three rows, and a second `bst` on the same cache
([commands](../../audits/data/round-297-recc/commands.txt) 1), from `recc_server`:

```text
build                          new results   recc's hits   shared hits
first, one server                      257             0             0
second machine                         257           257           257
same machine again                       0           257             0
`bst show` on the same cache           257             0        unread: another build used this BuildStream cache at the same time
server killed mid-build                257             0             0     206 lookups failed, then compiled and stored here
```

Mutations, each red: misses in place of uploads; another build, an expiry, a count that does not fit or unread metrics ignored; a count in place of
names; casd of another cache counted, ours counted, one counted twice; `cachedir` with an unset `XDG_CACHE_HOME` left as text; a cache that was
never there read as empty; an interface that left; the watch run with no server; the server's row taken from a sandbox's.

The breaker found four of these on the first version, each a wrong number with no reason: 0 shared hits where all 257 were, for a `cachedir` written as
BuildStream's own default; another cache read under a wrapper that gives bst its own `-c`; and 181 for 217 when two elements compiled 36 units
at once, two uploads under one name. The last cannot be told, so with several uploads the figure is `at_least`, unless it is every hit (one sandbox does it too: Codex on PR 525).
Its second pass gave bst another cache by `-c<file>` and by `XDG_*`: both now read as `elsewhere`, from the bst's own environment.

Deviation: new files less uploads and remote runs, not less misses. With the server killed that formula would have read 206 hits from
a dead server. A second build shorter than a second can be missed, and its
results then count as this one's. So do the results of any other client of casd's socket (100 of 257, reproduced): the line says "if only recc
writes results to it". "Server" is the one BuildStream asks: a hit from the agent's own bazel-remote counts. The bytes leave loopback out.
