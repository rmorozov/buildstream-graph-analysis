# UX-1512: the wrappers acquire and release in shell, so a signal or a timeout can split the read from its ledger row

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Six wrapper defects shared one cause: `sh` cannot read a token and record it as one step a
signal cannot split. A signal during the EXIT trap paid twice (3 -> 6); `timeout -s KILL`
fired after `dd` read 3 tokens (3 -> 0); a kill mid-acquire lost them; the byte read was not
the byte returned. `_common.sh` is 538 lines and needs `sh`, `dd` and `timeout` inside the
sandbox. Ruslan (2026-12-01) chose a small C helper over the Rust `jobserver` crate, built
the way `hook.c` and `spine.c` already are, to avoid a Rust toolchain.

## Decomposition

surfaces: new `tools/native_trace/token.c`; `tools/native_trace/prebuilt` and its stamp; `_common.sh`'s acquire and release; `setup.py`'s prebuilt wheel
guards: the harness's wrapper seeds (`UX-1510`) replayed against the helper
gap: a static link per arch; the auth styles `fifo:`, `R,W`, `--jobserver-fds`
track: bounded

## Required Fix

`bga-token run -- tool args`: block signals, parse the auth, check that the fd pair is one
FIFO by device and inode, open a fresh description, acquire with a `poll` deadline, fork and
exec the tool, wait, write back the exact bytes read, append the ledger row in one
`O_APPEND` write, then re-raise any held signal. Static link, built through
`prebuilt.compiler()` and stamped beside `hook.c`. The shell wrapper keeps the argv work
and execs the helper.

## Out of Scope

Moving linker argv pinning into C. SIGKILL: the protocol loses tokens there, and the audit stays.

## Acceptance Test

The wrapper race reproductions from #359/#362 pass with the helper and fail with the shell
acquire. Mutations: unblock signals before the ledger append (red), return `+` instead of
the byte read (red), drop the inode check (red).

## Decision

## Outcome
