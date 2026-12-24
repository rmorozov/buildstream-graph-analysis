# UX-3274: a cache server that hangs stops the build, with every token held

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A server that accepts and never answers is worse than a dead one, and the bazel-remote on the agent that answers for a dead one does not
help ([commands](../../audits/data/round-287-recc/commands.txt) 2, 257 units, the server stopped with SIGSTOP):

```text
                                       units compiled
BuildStream's defaults                    89 in 200 s
retry-limit 1, request-timeout 2         217 in  50 s, stopped there
a bazel-remote on the agent                4 in  60 s
no server at all                         257 in  28 s
```

Every waiting recc is a make's job, so it holds its token: the pool reads busy and the host is idle.

## Decomposition

surfaces: the guide's configuration (`UX-3270`), the capture's live line, a finding
inputs: a hang from the start, one mid-build, one that ends; a slow server; a build without the jobserver
journey: a build that normally takes 10 minutes is still going after an hour
gap: neither the wait nor its cause is named while it happens
track: judgement

## Required Fix

Two halves. A configuration that bounds the wait, read against the table: deadlines on both sides of the agent's bazel-remote, or another
server there. And the capture says it: reccs in flight, idle cores and no compile finishing is a cache that hangs, named with its address.

## Out of Scope

A server that is down before the build (`UX-3271`). Changing bazel-remote or buildbox.

## Acceptance Test

The server stopped 7 s into `giant.bst`: the guide's configuration ends the build within twice its time without a server, and the
capture's output names the server (container).
