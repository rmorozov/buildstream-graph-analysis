# UX-4421: the port of a test's dead server is given to its live one

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `bst-tests (ubuntu-24.04)` on main, job 163358817056, 2026-12-30: `down` came back empty | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Flake:** `tests/unit/test_a_dead_cache_server_is_named_before_the_build.py`

**Guard:** `tests/unit/test_a_dead_cache_server_is_named_before_the_build.py`

## Motivation

The `refused` fixture takes a free port, closes it and calls it a dead server. `server()` then asks for a free port and can be given the same one: 28 times of 200,000 in one container. The dead server then answers, and the test that expects it to be named reads nothing.

## Decomposition

surfaces: the `refused` fixture
inputs: the live server takes the dead one's port
track: bounded

## Required Fix

Nobody can take the dead server's port while the test runs, and a connection to it is still refused.

## Out of Scope

`tools/cache_servers.py`, which read the servers right.

## Acceptance Test

A listener asked for on the dead server's own port is refused by the kernel, and a connection there too.

## Outcome (round 358, 2026-12-30) — 🟢 Done

The fixture keeps its socket bound and not listening until the test ends.

| `python3 -m pytest -q tests/unit/test_a_dead_cache_server_is_named_before_the_build.py -k dead_servers_port` | reads |
|---|---|
| mutation: the port closed before the test, as it was | 1 failed: `DID NOT RAISE OSError` |
| the socket kept bound | 1 passed |

**Deviation from the Required Fix:** none.
