# UX-3274: a cache server that hangs stops the build, with every token held

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capture_names_the_cache_it_waits_for.py`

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

## Decision

Two halves. The guide puts HAProxy between the agent's bazel-remote and the shared one: a health check over HTTP, and `on-marked-down
shutdown-sessions` ends the connections that hang, which is how a dead server reads already. bazel-remote has no deadline of its own, and
BuildStream's `request-timeout` fails the element. The capture looks at `/proc` once a second while a server is configured: when no recc has a child
for 5 s it says so once, with the address. A recc without `RECC_CACHE_ONLY` may have its compile on a farm and is not judged.
Files: `docs/guides/shared-recc-cache.md`, `tools/cache_watch.py`, `bga/recc_findings.py`
Mutation: a compiler ignored; a farm's recc judged; the wait counted from the first recc; the warning at every look; the password shown
Class: product
Invariant: with no server in BuildStream's configuration a capture reads, starts and says nothing it did not before

## Required Fix

Two halves. A configuration that bounds the wait, read against the table: deadlines on both sides of the agent's bazel-remote, or another
server there. And the capture says it: reccs in flight, idle cores and no compile finishing is a cache that hangs, named with its address.

## Out of Scope

A server that is down before the build (`UX-3271`). Changing bazel-remote or buildbox.

## Acceptance Test

The server stopped 7 s into `giant.bst`: the guide's configuration ends the build within twice its time without a server, and the
capture's output names the server (container).

## Outcome

Closed 2026-12-24, round 297. `giant.bst`, 257 units of 9,800 lines, 4 vCPUs, whole captures, one run each; the ha- arms run the HAProxy file
out of the guide ([commands](../../audits/data/round-297-recc/commands.txt) 1):

```text
arm                                            capture s   misses   failed   units
no server                                           52.1      257        0     257
shared server stopped at 20%, HAProxy               55.1       51      206     257
stopped before the build, HAProxy                   53.3        0      257     257
stopped at 20%, back after 8 s, HAProxy             56.1      210       47     257
stopped at 20% for 25 s, no HAProxy                 81.7      257        0     257
```

The last one's own output, five seconds into the hang, and the report's `stall_ms` is 24,049:

```text
Warning: nothing compiles: 2 compiles waited 5 s for the cache at http://127.0.0.1:33209, or for a server behind it.
  -> docs/guides/shared-recc-cache.md, "When a server is lost"
```

The first version looked for a compiler under recc alone, and the breaker had it say "nothing compiles" beside a plain `gcc`. Now the whole build must
also use less than a quarter of a core. The same arm read again: warned at 5 s, `stall_ms` 24,034, and no warning in four other builds.
Its second pass froze the build with its capture for 20 s, and starved a compiler of its core: a look that came late now begins the wait again, and
a process that waits for a core or a disk is work.

Mutations, each red: a compiler under a recc ignored; the build's CPU ignored, or bga's own counted in it; a stopped recc judged; a wrapper's
other configuration judged; a farm's recc judged; another program's recc judged; the wait counted from the first recc; the
warning at every look; the password shown; a stall unsaid when recc's metrics are missing; the watch run with no server.

Deviation: the Acceptance Test asks one arm to end in time and to name the server. With HAProxy the hang ends after about three seconds, before the
warning's five, so there the report names it instead: "206 of 257 recc cache lookups failed ... at http://127.0.0.1:32873". The server was
stopped at 20% of the compiles, about 11 s in, not at 7 s. It needs `RECC_CACHE_ONLY` in recc's environment, not in a `recc.conf`. The agent's
bazel-remote does not start while the shared server is down or hangs, which the guide says. A server whose `/status` answers while its
gRPC side hangs is not caught by the health check; the capture still names it.
