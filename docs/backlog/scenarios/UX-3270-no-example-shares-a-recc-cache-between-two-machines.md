# UX-3270: no example or guide shares a recc cache between two machines

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R4, R5 | **Topic:** docs | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A shared cache works today by configuration alone, and nothing in the repository says so: `examples/19-recc-cache-only` has a cache on
one machine. Two bazel-remotes, `examples/19` (257 units), 4 vCPU container ([commands](../../audits/data/round-287-recc/commands.txt) 1):

```text
                                      giant.bst s   hits
no server                       10.6  10.5  10.6       0
second machine                   5.7   5.8   5.7     257
second machine, read only              5.6           257
second machine, 40 ms round trip      13.9  13.7     257
```

## Decomposition

surfaces: `examples/19-recc-cache-only`, a pin for the server beside `tools/nix_buildbox.py`'s, a page in `docs/guides/`
inputs: a writer and a reader; the server down before the build; an agent with no server at all
journey: a team turns recc on for its review builds
gap: the design is argued in [recc-cache-and-farm.md](../../design/recc-cache-and-farm.md), and no reader can run it
track: judgement

## Required Fix

An example that builds twice, from two empty BuildStream caches, against one shared bazel-remote through one on the agent; and a guide with
the two `buildstream.conf` blocks, who may write, the round-trip rule (a hit is about three of them), and what losing the server does.

## Out of Scope

Running or hosting a server for anybody. A farm (`UX-3182`).

## Acceptance Test

The example's second build reads 257 hits and 0 misses from the server, a reader's upload is refused, and with the shared server
killed mid-build the build ends well (container).
