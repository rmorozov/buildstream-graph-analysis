# UX-2272: a payload charges each compile step's declared virtual seconds, then runs the real tool

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2270 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_the_payload_charges_then_runs_the_real_compiler.py

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
the fake work in front of the real compiler, linker and assembler.

## Decomposition

surfaces: tools/vcpu/payload.c, tools/vcpu/stage.py, tools/toolchain_params.py, tests/unit/test_the_payload_charges_then_runs_the_real_compiler.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2272    a payload charges each compile step's declared virtual seconds, then runs the real tool
Files:     tools/vcpu/payload.c, tools/vcpu/stage.py, tools/toolchain_params.py,
           tests/unit/test_the_payload_charges_then_runs_the_real_compiler.py
Size:      ~620 (payload ~220, stage ~150, toolchain_params ~15, guard ~235)
Route:     v4's, with keys per P4-2: lto1 `ltrans<K>` from an input matching *.ltransK.o, `wpa` for lto1 with
           -fwpa or no -o; any kind's key under /tmp/cc* or a CMakeFiles/ component sent as such (the meter
           classes it probe); stage.py writes the staged toolchain's manifest sha for the topology hash
Guard:     v4's, plus, with the host gcc (skipped without): cmake's compiler identification runs to a GNU
           compiler with depfile flags through the payload (no exit 70); a 4-function LTO link at -O2, each
           function noinline and used, with -flto-partition=max sends lto1 `ltrans0`..`ltrans4` (main the
           fifth), as `ltrans0`..`ltrans4` (from /tmp/cc*.ltransK.ltrans.o, matched before the probe rule) and
           one `wpa`
Mutation:  key LTRANS by its -o (every key a fresh /tmp/cc*.s: the ltrans case reds); drop noinline (one LTRANS:
           reds); also v4's
Class:     product
Invariant: none of its own
Proof:     v4's
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).

## Outcome

**Gap measured.** `ls tools/vcpu` at 77d8d380e: no such directory; no payload, no stager.

**Built.** `tools/vcpu/payload.c` (340 lines): one binary installed as cc1, cc1plus, as, collect2, lto1 (and by
name clang, ld.lld, bga-burn); `charge <kind> <element> <key> <width> <t0_ns>` over `BGA_VCPU_SOCK` or
`dirname(BST_TRACE_LOG)/model/vcpu.sock`, then `execv(REAL_DIR/<name>-real, argv)`; any failure to charge is exit 70.
`tools/vcpu/stage.py` (177): payload build, `-real` relative links, Pre-1 probe, shims, Pre-4 ninja check, manifest.
`tools/toolchain_params.py`: `--extra-prefix` (the payload directory is the shim's first -B). Keys sent:
cc1 = source basename, as = the object's full basename (`u_0003.o`, `u_0003.c.o`), link = `-o` basename, lto1 = `wpa` | `ltrans<K>`, as of
an LTRANS object = `ltrans<K>`; a path under /tmp/cc* (or $TMPDIR/cc*), or with a `CMakeScratch`, `CMakeTmp` or
`CMakeFiles/.../CompilerId*` component, is sent as its absolute path (the meter classes it probe).
Manifest for UX-2274: `<toolchain>/bga-model/toolchain.json` (sorted keys, no timestamps), its sha256 in
`bga-model/toolchain.sha256`.

**Close measured.** `python3 -m pytest -q -n 2 tests/unit/test_the_payload_charges_then_runs_the_real_compiler.py`
-> `56 passed in 2.72s` (host gcc 13.3, cmake 3.28.3; the stub accountant speaks the Decision's protocol).
4-function LTO at -O2 -flto-partition=max: lto1 `wpa`, `ltrans0`..`ltrans4`; as `ltrans0`..`ltrans4`.

**Mutations** (each applied, red, reverted, green):

| Mutation | Reddened |
|---|---|
| M1 key LTRANS by its -o (`0 &&` on the input rule) | 3 failed: LTO link, lto1 rows 15, 16 |
| M2 drop both attributes (guard's LTO_FUNCTIONS = "") | 1 failed: LTO link (one LTRANS) |
| M2b drop noinline, keep used (`"__attribute__((used)) "`) | green (1 passed) on gcc 13.3: `used` alone keeps each function its own partition |
| M3 cc1 key from -dumpbase | 6 failed: cmake-shaped compile, cc1 rows |
| M4 charge lto-wrapper | 2 failed: LTO link, lto-wrapper row |
| M5 skip the Pre-1 probe | 2 failed: helper elsewhere, as folded |
| M6 exit without exec | 33 failed: ELF case and every real-tool run |
| M7 run free when it cannot connect | 1 failed: nothing listening |
| M8 exempt -v | 3 failed: verbose compile, as row, cmake build |
| M9 accept `err` as done | 1 failed: err nokind |
| M10 do not read @files | 3 failed: LTO link, rsp cases |
| M11 /tmp is no probe | 6 failed: one-step link, as rows |
| M12 shims without the payload -B | 1 failed: shim text |
| M13 no ninja check | 1 failed: no-ninja case |
| M14 extra prefix last (toolchain_params) | 5 failed |
| M15 collect2 --help charged | 2 failed |
| M16 as folded never noticed | 1 failed |
| M17 strip `.o` from the as key | 4 failed: cmake-shaped compile, as row, verbose compile, and one more |
| M18 shims written in place (hardlinked `--source` clone) | 1 failed: the source's shim bytes and inodes changed |
| M19 `send` without MSG_NOSIGNAL | 1 failed: peer-closes-first case dies by SIGPIPE (a 300 ms preloaded `connect` delay makes it deterministic) |
| M20 drop SOCK_CLOEXEC | 1 failed: the stub real tool lists a `socket:` fd |
| M22 `cannot exec` returns 0 | 1 failed: missing `-real` must exit 70 |
| M23 (round 226) `push` never grows the array | 6 failed: five trailing-argument rows and the exact-fit row, ASan heap-buffer-overflow |
| M24 (round 226) `push` grows one slot late (no room for the NULL) | 1 failed, 5 passed: the exact-fit row |
| M25 (round 226) the pre-fix `expand` restored | 2 failed (`[0-4]`, `[1-5]`): the breaker's overflow |
| M26 (round 226, 2nd pass) `MAXRSP` back to 64 KiB | the 96000-byte response file case: 1 failed, 7 passed |
| M27 a file past the cap cut silently | the past-the-cap case (exit 70 naming it): 1 failed, 7 passed |

**Breaker pass on round 226's head (e7cefdea7), finding 4.** `expand` pushed plain arguments after an `@file` into an
array of `argc + 1` slots unchecked (ASan WRITE on gcc 13's `collect2 @link.rsp`). Every push now goes through
`push`, which grows before writing and keeps a slot for the NULL; a failed allocation returns the unexpanded argv. The
guard builds the payload with `-fsanitize=address` (skipped with a reason where the compiler cannot run one).
Second pass: an `@file` was cut at 64 KiB (the key fell to `a.out`); `slurp` reads it whole to a 64 MiB cap, past which
the payload exits 70 naming the file, charging nothing.

**Third pass (d0fddad06).** A response file of exactly 64 MiB is read (`slurp` reads one byte past the cap to see EOF); one byte past it still exits 70. Mutated: the EOF probe off, `test_a_response_file_of_exactly_the_hard_cap_is_read_whole` 1 failed.

**Holds.** stage.py writes every file by temp file and `os.replace`, so a `cp -al` clone never rewrites its source; the payload sends with MSG_NOSIGNAL and holds no explicit `close`: SOCK_CLOEXEC ends the connection at exec.

**Element.** Host-side steps carry no `BST_TRACE_ELEMENT`; the payload sends `-` for them (confirmed by the coordinator).

**Attributes.** On gcc 13.3 `used` is the load-bearing attribute (5 LTRANS with `used` alone, measured by guard run and by hand); `noinline` is kept for compilers that inline `used` functions at WPA. No guard can be red on it here.

**Deviation.** (1) Probe keys: the Decision's "a CMakeFiles/ component" would class every cmake unit probe (real
objects sit under `CMakeFiles/<t>.dir/`); the payload sends the path only for scratch, tmp and CompilerId paths.
(2) collect2 with `--help` or `--version` runs uncharged: `gcc -Wl,--help` (cmake's linker probe) arrives with no
`-o` and would charge link's default. (3) lto1 reads its input from an `@file` (measured: gcc passes
`@/tmp/ccXXXX`), so the payload expands response files. (4) Pre-4: no ninja pin exists, so stage.py exits 2 naming
it on a tree without one; the real examples/05 toolchain stays unstageable until a pin lands. (5) Touched beyond
the declared surfaces: `tests/conftest.py` (two skip reasons), `tests/quality_reference.json` (toolchain_params
458 -> 466 lines, new rows), `tests/quality_baseline.json` (7 ruff S findings, authorised by UX-2272).
