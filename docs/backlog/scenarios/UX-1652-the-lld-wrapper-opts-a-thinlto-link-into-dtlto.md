# UX-1652: the lld wrapper opts a ThinLTO link into DTLTO when lld can and a matching clang is known

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1651` | **Found by:** Ruslan's DTLTO thread, 2026-12-04 (prototype and readings: /mnt/project-files/dtlto-2026-12-04/) | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_lld_wrapper_opts_a_thinlto_link_into_dtlto_when_it_can.py`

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

### The gap, measured

```text
$ git grep -c "thinlto-distributor" HEAD -- tools/jobserver/client/wrappers tools/bst_native_build_tracer.py tools/native_trace   (HEAD = d28523b69)
(no match, exit 1: the wrapper passed lld no distributor; a link through it ran lld's own pool at the held width)
```

### The close, measured

`_link` of the guard (fake logging lld, pool of 3 tokens at cap 3 = width 4), the exec line lld received, `$BGA_TOKEN`
the helper's path and `<farm>` the directory holding lld and clang:

```text
dtlto, clang 22.1.8 beside -> -shared -o out.so a.o --thinlto-distributor=$BGA_TOKEN --thinlto-distributor-arg=dtlto --thinlto-distributor-arg=--slots=4 --thinlto-remote-compiler=<farm>/clang --threads=4 --thinlto-jobs=4
pin (default, or bogus)    -> -shared -o out.so a.o --threads=4 --thinlto-jobs=4
lld 20, no flag            -> -shared -o out.so a.o --threads=4 --thinlto-jobs=4
    stderr: bga: ld.lld: DTLTO not used: <farm>/ld.lld --help names no --thinlto-distributor=: the pin stays
lld 22 + clang 18.1.3      -> -shared -o out.so a.o --threads=4 --thinlto-jobs=4
    stderr: bga: ld.lld: DTLTO not used: no clang 22.1.8 beside <farm>/ld.lld: the pin stays
user's distributor         -> -shared -o out.so a.o --thinlto-distributor=/x/d --threads=4 --thinlto-jobs=4
remote-compiler given      -> -shared -o out.so a.o --thinlto-remote-compiler=/x/clang --thinlto-distributor=$BGA_TOKEN --thinlto-distributor-arg=dtlto --thinlto-distributor-arg=--slots=4 --threads=4 --thinlto-jobs=4
lld -flavor link / lld-link -> ... /threads:4 /opt:lldltojobs=4   (no distributor)
serial make (no auth)       -> -shared -o out.so a.o --threads=1 --thinlto-jobs=1
```

Real link: pinned lld/clang 22.1.8, make 4.4.1 `-j4` beside two `sleep 3` jobs, 6 modules x 40 functions, the
`clang` beside lld logging each backend (`test_a_real_thinlto_link_keeps_the_summed_width_at_four_and_matches_in_process`):

```text
exec line: ... --thinlto-distributor-arg=--slots=2 --thinlto-remote-compiler=<farm>/clang --threads=2 --thinlto-jobs=2
summed peak (2 sleepers + backends) 4, backends peak 2, backends 6
out.so 98c05bcfd2b74267  inproc.so 98c05bcfd2b74267
$ python3 -m pytest -n 2 -q tests/unit/test_the_lld_wrapper_opts_a_thinlto_link_into_dtlto_when_it_can.py
17 passed in 5.26s
```

A non-LTO link under `dtlto` and under `pin` gives the same bytes, both with `--threads=4 --thinlto-jobs=4`.

### Mutations

`python3 <scratchpad>/mutate.py` - each applied to `_common.sh`, the guard file run at `-n 2`, reverted from a copy:

| mutation | reddened | count |
|---|---|---|
| M1 drop the version match (`-n "$bga_cv"`) | clang 18.1.3 and 22.1.7 beside lld 22 | 2 failed, 15 passed |
| M2 drop `--slots=<width>` | opt-in line, given-compiler, flavor, non-LTO, real link | 5 failed, 12 passed |
| M3 `--slots=<width + 1>` | the same five; real link alone: 5 running on make's 4 (argv assert removed) | 5 failed, 12 passed |
| M4 a user's distributor ignored | joined, single dash, split, `@rsp` | 4 failed, 13 passed |
| M5 coff not excluded | flavor | 1 failed, 16 passed |
| M6 no `--help` probe | lld 20 | 1 failed, 16 passed |
| M7 default `dtlto` | pin default | 1 failed, 16 passed |
| M8 remote compiler on the line ignored | remote given | 1 failed, 16 passed |
| M9 not only the grant child | serial make | 1 failed, 16 passed |
| M10 `@rsp` not read | `@rsp` distributor | 1 failed, 16 passed |

### Deviation

None from the Decision. Added surfaces not in the Decomposition: `tools/bst_native_build_tracer.py` and
`tools/native_trace/bwrap_shim.py` (the flag and its sandbox env, as `--jobserver-subpool`), three docs. `shim_policy.py`
carries no env allowlist for the subpool, so it is untouched. A given remote compiler skips the version check.
