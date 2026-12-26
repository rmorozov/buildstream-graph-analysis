# UX-1594: `tools-native_trace.md` and `architecture.md` say the tracer is the jobserver package's only caller and list the pool alone, and `UX-1519` put the client and the shim's policy in it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-1495 | **Found by:** architecture review 43, 2026-12-04 | **Serves:** a session reading the area page before touching `tools/jobserver/` | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

Review 31's shape again, after `UX-1519`: a later row's change that the sentence under an earlier
row (`UX-901`) does not restate. `UX-1495` is open on the paragraph's import sentence; these two
are different sentences in it.

```text
$ sed -n 43,44p docs/design/areas/tools-native_trace.md
`jobserver_auth_style`), and `tools/bst_native_build_tracer.py` is its
only caller. `report_block()` is the one function that crosses back:
$ sed -n 273p tools/native_trace/bwrap_shim.py
from ..jobserver.shim_policy import (
$ sed -n '17p;19p' tests/unit/test_only_the_tracer_reaches_the_jobserver.py
#: UX-1519: the shim reaches its own jobserver policy, and nothing else of the package - spliced in when written.
SHIM_REACHES = {(SHIM, "submodule", "tools.jobserver.shim_policy")}
$ ls tools/jobserver/*.py | wc -l; ls tools/jobserver/client
14
token.c  wrappers
```

`tools-native_trace.md:38-52` lists the package's contents as the pool (`open_jobserver`,
`PoolController`, `Broker`, the readers) and the ledger. After `UX-1519` it also holds `Pool`,
`AdmissionBroker`, `PoolShutdown`, the shim's policy (`shim_policy.py`, spliced into the written
shim) and the client that runs inside the sandbox (`client/token.c`, `client/wrappers/`). The
guard that holds the boundary names the shim's import as a second legitimate one;
`architecture.md:98` ("the tracer is its only caller") and `tools/jobserver/__init__.py:6`
carry the same sentence.

## Decomposition

surfaces: `docs/design/areas/tools-native_trace.md:38-52`; `docs/design/architecture.md:98`
guards: `tests/unit/test_only_the_tracer_reaches_the_jobserver.py`'s allow-list, `SHIM_REACHES`
gap: none
track: bounded

## Required Fix

The paragraph says what the package holds now (`ls tools/jobserver`, `client/`), that the tracer
imports its declared names and the shim reaches `shim_policy` and nothing else, and why the
client sits inside the boundary. `architecture.md:98` and the `__init__` docstring follow.

## Out of Scope

Re-opening `UX-1519`'s boundary decision; the import sentence `UX-1495` owns.

## Acceptance Test

A guard reads the area page's "only caller" sentence against the guard's own `SHIM_REACHES`
and the package's `ls`; a second reacher or a new submodule not named reddens it.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands-read): grep of the area page, architecture.md:102 and tools/jobserver/__init__.py; the shim still imports shim_policy.

```text
tools-native_trace.md:45  only caller. `report_block()` is the one function that crosses back:
architecture.md:102      ... behind an import boundary — the tracer is its only caller
__init__.py              `tools/bst_native_build_tracer.py` is its only caller
bwrap_shim.py:282        from ..jobserver.shim_policy import (
```
