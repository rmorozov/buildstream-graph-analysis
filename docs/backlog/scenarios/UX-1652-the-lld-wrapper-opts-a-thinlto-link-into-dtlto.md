# UX-1652: the lld wrapper opts a ThinLTO link into DTLTO when lld can and a matching clang is known

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1651` | **Found by:** Ruslan's DTLTO thread, 2026-12-04 (prototype and readings: /mnt/project-files/dtlto-2026-12-04/) | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

DTLTO needs lld >= 21 (`lld/ELF/Options.td`: release/20.x 0 hits, 21.x 6) and a remote compiler of lld's own
version. A clang-driven link with `-fthinlto-distributor=` passes clang's own path; a plain clang-driven
link, a direct `ld.lld` and a gcc-driven `-fuse-ld=lld` link pass none, and lld then writes
`common.args[0] = ""` (measured, `dump.py`). The wrapper is where every one of them passes.

## Decomposition

surfaces: `tools/jobserver/client/wrappers/ld.lld`, `_common.sh`'s lld branch, `shim_policy.py`
guards: lld 20 (no flag: keep the pin); lld 22 with no matching clang (keep the pin); a user's own
`--thinlto-distributor=` (step aside); `--thinlto-remote-compiler=` given; a non-LTO link (unchanged)
track: judgement — the remote-compiler search order, and lld's own `--threads` while the distributor holds tokens

## Decision

The session's, 2026-12-04.

- **Opt-in.** `capture --jobserver-lto=pin|dtlto`, default `pin`, reaching the sandbox as
  `BST_TRACE_JOBSERVER_LTO` the way `--jobserver-subpool` reaches it as `BST_TRACE_JOBSERVER_SUBPOOL`.
- **No double count, no idle tokens.** The wrapper keeps the `run` path: tokens taken, width granted, lld pinned
  at that width for its own phases. At `bga_launch` it adds `--thinlto-distributor=$BGA_TOKEN
  --thinlto-distributor-arg=dtlto --thinlto-distributor-arg=--slots=<width>`: while lld waits on the distributor,
  its granted tokens are the distributor's first slots, and the distributor takes more only beyond them. A non-LTO
  link ignores the flags and keeps today's pin.
- **When.** ELF flavor only (`ld.lld`, `lld -flavor gnu`); not `lld-link`. Only when the real lld's `--help`
  names `--thinlto-distributor=` (probed like the jobserver probe), the argv carries no `--thinlto-distributor=`
  of its own (a user's distributor wins, the wrapper steps aside to today's pin), and a remote compiler is known.
- **Remote compiler.** The argv's own `--thinlto-remote-compiler=` (clang put it there); else `clang` in the real
  `ld.lld`'s directory whose version (`clang version X.Y.Z`) equals lld's (`LLD X.Y.Z`); passed as
  `--thinlto-remote-compiler=`. None found: today's pin, and an `unavailable`-style stderr line naming why.

## Required Fix

Under the jobserver's auto arm only, on a ThinLTO link: a given remote compiler, else `clang` beside the real
`ld.lld` whose `--version` matches lld's; with one, exec lld on its implicit token with
`--thinlto-distributor=$BGA_TOKEN --thinlto-distributor-arg=dtlto`, holding no extra tokens, so the wrapper
and the distributor never count the same token twice. Without one, the pin stays and the ledger says why.

## Out of Scope

The distributor itself (`UX-1651`). Making DTLTO a default: the jobserver stays off by default.

## Acceptance Test

Each guard class above, with the exec line pasted; the 6-on-4 peak of the in-process arm reads <= 4 under the
wrapper. Mutation: drop the version match (an lld 22 link with clang 18 beside it opts in, red).

## Outcome
