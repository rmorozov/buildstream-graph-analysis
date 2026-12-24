# UX-3271: a cache server that is down fails every element, and nothing says so before the build

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

## Required Fix

A check that reads the remotes BuildStream would use, asks each for its capabilities within a deadline of 2 s, and names the one that did
not answer, the block it came from, and that the build runs without that block. bga never edits the user's configuration.

## Out of Scope

A server that dies during the build (`UX-3274`).

## Acceptance Test

Four configurations: no remote, a server that answers, one that refuses, one that hangs. The last two are named within 3 s, and the first
two are not (container).
