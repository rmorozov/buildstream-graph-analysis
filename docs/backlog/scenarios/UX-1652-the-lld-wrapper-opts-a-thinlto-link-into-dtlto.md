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

`git grep -c thinlto-distributor d28523b69 -- tools/jobserver/client/wrappers tools/native_trace`: no match, exit 1.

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
```

Real link (pinned lld/clang 22.1.8, make 4.4.1 `-j4`, two `sleep 3` jobs, 6 modules x 40 functions):

```text
exec line: ... --thinlto-distributor-arg=--slots=2 --thinlto-remote-compiler=<farm>/clang --threads=2 --thinlto-jobs=2
summed peak (2 sleepers + backends) 4, backends peak 2, backends 6
out.so 98c05bcfd2b74267  inproc.so 98c05bcfd2b74267
```

### Mutations

`python3 <scratchpad>/mutate.py` - each applied to `_common.sh`, the guard file run at `-n 2`, reverted from a copy:

| mutation | reddened | count |
|---|---|---|
| M1 drop the version match (`-n "$bga_cv"`) | clang 18.1.3 and 22.1.7 beside lld 22 | 2 failed, 15 passed |
| M2 drop `--slots=<width>` | opt-in line, given-compiler, flavor, non-LTO, real link | 5 failed, 12 passed |
| M3 `--slots=<width + 1>` | the same five; real link alone: 5 running on make's 4 (argv assert removed) | 5 failed, 12 passed |
| M4 a user's distributor ignored | joined, single dash, split, `@rsp` | 4 failed, 13 passed |
| M5-M10 coff kept, no `--help` probe, default `dtlto`, a given compiler ignored, any process not the grant child, `@rsp` unread | one test each | 1 failed, 16 passed (each) |

### Deviation

None from the Decision. Added surfaces: `tools/bst_native_build_tracer.py`, `tools/native_trace/bwrap_shim.py` (the flag
and its sandbox env, as `--jobserver-subpool`), three docs; `shim_policy.py` untouched. A given compiler skips the version check.

### Review answered

Verifier H1-H4 held; each fixed in the second commit, guard now 32 tests (`-n 2`, 3 runs: 32 passed each).

- H1 `@rsp`: no tokenizing; `thinlto-distributor` in any argv word or line of an `@file` reached (64 files, a visited
  set on the resolved path) keeps the pin. Real lld 22: quoted and nested rsp reach the user's `userdist.sh`.
- H2 `lld` opts in under `-flavor gnu` only (real link byte-identical). H3 parser, env, mount: one test. H4
  `--cap=<BST_TRACE_WRAPPER_CAP - (width - 1)>`. Host make 4.3 (`R,W`): summed peak <= 4, width 2, bytes equal.
- Breaker: a scan keeping tokens missed three GNU spellings lld reads, and lld takes the last distributor, ours.
  Now every `"`, `'`, `\` is dropped from a word or line before matching; an `@` reference is read from its first
  word and, on a line that had any, every longer run to the line's end (cwd and the file's dir); none opening keeps
  the pin with `@<ref> cannot be opened`; `thinlto-remote-compiler` anywhere but its `-arg` forms is the user's.
  Base `0d89c23f0`: 11 of 44 red. Real lld 22: `"@sub dir/inner.rsp"`, `--thinlto-distri\butor=`,
  `--thinlto-"distributor"=`, `@we\\ird.rsp` reach `userdist.sh`; a `--thinlto-remote-"compiler"=` in an rsp runs
  both backends, ours appends none, bytes equal in-process. 44 passed x3 (`-n 2`, 9.8 s each). Codex on #376: a
  `\` decodes more ways than one, so a decoy `weird.rsp` beside `@we\\ird.rsp` opted in; an @file line naming an
  `@` beside a `\` now keeps the pin (S5). And `-o thinlto-remote-compiler.so` read as a given compiler: only an
  option word counts now (argv and rsp: 2 failed, 44 passed on the prior wrapper).

| mutation | reddened | count |
|---|---|---|
| N4 own distributor: the exact word only | single dash, split, arg-only, quoted/nested rsp, real x2 | 9 failed, 23 passed |
| N5 no `@`-word followed past argv | nested rsp, nested quoted, cycle, real nested | 4 failed, 28 passed |
| N6 no visited set | the cycle naming none (64-file bound) | 1 failed, 31 passed |
| N8 no flavor in `--help` / N9 any flavor as gnu: 1 / 2 failed of 32. N10 no `--cap` / N11 `--cap` = the whole cap | the cap table, opt-in lines | 6 failed, 26 passed (each) |
| N12 `_policy_env` drops LTO / N13 tracer sets no env / N14 parser defaults `dtlto` | the flag test | 1 failed, 31 passed (each) |
| N20 a quote kept on an `@`-word | nested quoted | 1 failed, 31 passed |
| S1 no stripping | own x5, real x3, hidden remote compiler | 9 failed, 35 passed |
| S2 an unopenable `@` opts in | `@we\\ird.rsp` x2, missing nested, missing argv | 4 failed, 40 passed |
| S3 `-arg` forms count as given | remote-compiler-arg alone | 1 failed, 43 passed |
| S4 only an `@`'s first word | space path (fake; real keeps the pin anyway) | 1 failed, 43 passed |
| S5 a `\` beside an `@` in an @file opts in | escaped path with a decoy, fake and real lld | 2 failed, 42 passed |
