# UX-3270: no example or guide shares a recc cache between two machines

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R4, R5 | **Topic:** docs | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_shared_cache_example_keeps_one_machine_whole.py`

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

## Decision

Ruslan, 2026-12-24: bazel-remote, one shared and one on each agent, main-branch CI writes; and a build on one large machine must keep working.
So the server is something a `buildstream.conf` adds, never the project: the example's project is unchanged, and its first arm is one machine
with no server. Writers are told apart by a password on the shared server (`--htpasswd_file`, `--allow_unauthenticated_reads`), which
the agent's bazel-remote carries in `--grpc_proxy.url`: BuildStream itself cannot log in to it.
Files: `examples/19-recc-cache-only/shared_cache.py`, `tools/bazel_remote.py`, `docs/guides/shared-recc-cache.md`
Class: product

## Required Fix

An example that builds twice, from two empty BuildStream caches, against one shared bazel-remote through one on the agent; and a guide with
the two `buildstream.conf` blocks, who may write, the round-trip rule (a hit is about three of them), and what losing the server does.

## Out of Scope

Running or hosting a server for anybody. A farm (`UX-3182`).

## Acceptance Test

The example's second build reads 257 hits and 0 misses from the server, a reader's upload is refused, and with the shared server
killed mid-build the build ends well (container).

## Outcome

Closed 2026-12-24, round 293. `python3 shared_cache.py OUT` in `examples/19-recc-cache-only`, BuildStream 2.8.2, recc 1.4.7, bazel-remote
2.6.4 from its release, 4-core container, one run, 1 min 56 s:

```text
ok   alone        hits=0 misses=257 units=257 rc=0 seconds=23.0
ok   alone again  hits=257 misses=0 units=257 rc=0 seconds=8.0
ok   ci           hits=0 misses=257 units=257 rc=0 seconds=18.4
ok   reader       hits=257 misses=0 units=257 rc=0 seconds=8.6
ok   refused      put=200 reader=200 shared=404
ok   lost         hits=1 misses=50 units=257 rc=0 seconds=50.6 killed=True
```

`alone` runs with the example's own configuration and no server. `refused` is a write through a reader's bazel-remote: it stays there, and that
one's log reads `GRPC PROXY WRITE CAS ...: code = Unauthenticated`. `lost` compiles 9,800-line files while the shared server is killed.

Mutations, each red: the machine alone given a block, in `run` or by default; the caller's configuration used; a wrong figure unrecorded; a failed arm that exits 0; an unpinned file written; a stranger's file kept.

Deviation: not run in CI, like the rest of example 19: it needs a BuildStream host and 2 minutes. The guard holds the first arm's configuration,
the exit status and the pin.
