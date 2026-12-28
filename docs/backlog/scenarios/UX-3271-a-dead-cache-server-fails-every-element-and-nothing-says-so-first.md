# UX-3271: a cache server that is down fails every element, and nothing says so before the build

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_dead_cache_server_is_named_before_the_build.py`

## Motivation

With a `remote-execution` block whose server is down, each element fails after 9 s, `toolchain.bst` too, which imports files and runs no
command ([commands](../../audits/data/round-287-recc/commands.txt) 2):

```text
[00:00:09] FAILURE toolchain.bst: Failed to contact remote cache endpoint at ['http://127.0.0.1:9999']: ... Connection refused
```

## Decomposition

surfaces: `tools/bga_doctor.py`, the preflight of `bga capture run` and `bga snapshot`
inputs: no block; one server down of three; a server that accepts and never answers; TLS and a token; `cache: storage-service` alone
journey: a capture on an agent whose cache server is being restarted
gap: `bga doctor` reads no BuildStream remote
track: judgement

## Decision

`tools/cache_servers.py` reads what `bst` would (`-c`, else `buildstream2.conf`, else `buildstream.conf`, and the project's own block) and asks
each server at once, within 2 s. With no block it opens no socket and says nothing. `bga doctor` fails; a capture prints the same and still
starts the build, since a server can come back. Not asked: a server behind a proxy the environment names, since gRPC would go through it.
It asks whether a server is there and never logs in: BuildStream and Python judge a certificate by different rules. A configuration that is no
plain file, or that names no service, is not parsed.
Files: `tools/cache_servers.py`, `tools/bga_doctor.py`, `tools/bst_native_build_tracer.py`
Class: product

## Required Fix

A check that reads the remotes BuildStream would use, asks each for its capabilities within a deadline of 2 s, and names the one that did
not answer, the block it came from, and that the build runs without that block. bga never edits the user's configuration.

## Out of Scope

A server that dies during the build (`UX-3274`).

## Acceptance Test

Four configurations: no remote, a server that answers, one that refuses, one that hangs. The last two are named within 3 s, and the first
two are not (container).

## Outcome

Closed 2026-12-24, round 293. `bga_doctor.check_cache_servers` on `examples/19-recc-cache-only`, a real bazel-remote 2.6.4, the hang by SIGSTOP:

```text
configuration                          the check                                          whole process
no block                               absent                                                    246 ms
a server that answers                  ok, 1 configured cache server answered                    198 ms
one that refuses                       FAIL, both blocks named, "Connection refused"             193 ms
one that hangs                         FAIL, both blocks named, "no answer in 2 s"             2,207 ms
storage up, action cache down          the action cache alone named                              188 ms
`cache: storage-service` alone, down   FAIL, named                                               185 ms
```

One machine with no server, `bga capture run` of `toolchain.bst` on main `3958633f6` and here: standard output and error are the same once
times, counts and random names are masked. With the server down the capture prints the warning first and its build still ran.

The Motivation is half right: with only the action cache down BuildStream builds `toolchain.bst` well, and `giant.bst` compiled 16 of 257
units in 60 s, each waiting. That case is a warning that says so, not a failure.

Mutations, each red: no return without a block; any answer taken for a server; a project's block ignored; `cache: storage-service` unread;
the password printed, or cut at its first `@`; a proxied server called down; `no_proxy` ignored; a name lookup with no deadline, or one that
holds the exit; a wrapper's `-c` read as bst's; the action cache alone called fatal; the farm alone called fatal to all; a certificate verified; an
ended login called down; a pipe opened; an unreadable block raised; `project.conf`'s name read as text; the capture silent; the capture refusing.
Green, since a wider guard holds the same case: a read deadline inside the connection (removed), a node that is no mapping, a parse with no service.

The verifier held both rows on the first version. With no server, `-c` from a pipe was read before bst could read it, and `!!bool 2` in a
configuration bst accepts stopped the capture. With one, a healthy server read as down for a private certificate, a relative `server-cert` or a
quoted project name, and only the farm down was called fatal to every element. Each has its test.

The breaker then found four Mediums, no High, all with a test now: a Python built without `ssl` could no longer capture at all, `python3
tools/bga_doctor.py` no longer started, an address with no `//` showed its password, and a project found in a parent directory lost its servers.

Deviation: the check opens HTTP/2 and waits for the server's SETTINGS frame; it does not call `GetCapabilities`, which needs grpc in bga. A gRPC
server with no cache behind it reads as well, and so does one that refuses this machine's certificate or password. `bga wrap` prints nothing.
