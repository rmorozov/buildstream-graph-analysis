# UX-1653: DTLTO is read against the static pin and no jobserver on a real ThinLTO element

**Priority:** Medium | **Status:** 🟡 In Progress — container and bst capture arms done; owner 16-core LLVM arm open | **Depends on:** `UX-1652` | **Found by:** Ruslan's DTLTO thread, 2026-12-04 (prototype and readings: /mnt/project-files/dtlto-2026-12-04/) | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:a 16-core host with LLVM >= 21

**Guard:** none — a reading row (`tests/dtlto_arms.py` asserts its own two claims when run)

## Motivation

The prototype's 12-module fixture shows the mechanism, not the saving. The pin is static: beside two
burners it stayed at width 2 after they finished, where DTLTO grew to 4 (cores busy 3.22 vs 3.66).
Whether that matters depends on how long a real link's backends overlap other jobs.

## Decomposition

surfaces: `tools/check_jobserver_width.py`'s arms, a ThinLTO fixture element in `bst-examples`
guards: none — the inputs are three arms (off, pin, DTLTO) on two hosts (container, owner 16-core)
track: judgement — which real element's final link is long enough for the arms to differ

## Required Fix

Three arms in one capture each, off / pin / DTLTO, on an element whose final link is ThinLTO with lld >= 21:
the container fixture first, then LLVM built `-DLLVM_ENABLE_LTO=Thin` on the owner's host. Read peak width,
cores busy and the link's backend span; check fdsdk's LLVM version before using it.

## Out of Scope

Wall time as the verdict: the peak and cores busy are the signal.

## Acceptance Test

The three-arm table pasted with commands and hosts; DTLTO's peak <= -jN on every arm that runs it.

## Outcome

### Container arm (this row's first half)

Host: `nproc` = 4, `Intel(R) Xeon(R) Processor @ 2.30GHz`, load average 0.87 at the start (no other agent running).
Toolchain: pinned clang/lld 22.1.8 and GNU make 4.4.1 via `jobserver_peak.client()`, `CLANG_SPAWN_CC1=0`;
`ld.lld` wrapper at `tools/jobserver/client/wrappers/`, `$BGA_TOKEN` from `token_fault.build_helper()`.

Command: `python3 tests/dtlto_arms.py --reps 3` (12 modules x 400 functions, `-O2 -ffreestanding -flto=thin`, link
`-shared`, `make -j4 --jobserver-style=fifo`, burners hold 6 s, median [min-max]; sampler = runnable threads of the
make session every 10 ms). `held` = peak of burners + DTLTO backends from timestamped logs.

```text
burners arm    peak         p95          held  cores busy         link s               backends s           wall s
      2 off    6 [6-6]      6 [6-6]      2     3.54 [3.51-3.58]   12.4 [11.7-12.7]     -                    12.4 [11.7-12.8]
      2 pin    4 [4-4]      4 [4-4]      2     2.47 [2.38-2.51]   20.2 [19.8-21.4]     -                    20.2 [19.8-21.4]
      2 dtlto  4 [4-6]      4 [4-4]      4     3.61 [3.49-3.68]   13.6 [13.5-13.8]     13.6 [13.4-13.7]     13.7 [13.6-13.9]
      0 off    4 [4-4]      4 [4-4]      0     3.52 [3.47-3.62]   9.8 [9.5-9.8]        -                    9.8 [9.5-9.8]
      0 pin    4 [4-4]      4 [4-4]      0     3.59 [3.51-3.69]   9.9 [9.7-10.0]       -                    9.9 [9.7-10.0]
      0 dtlto  5 [4-5]      4 [4-4]      4     3.56 [3.55-3.59]   9.8 [9.3-10.1]       9.8 [9.2-10.0]       9.9 [9.4-10.2]
output sha256 prefix, all 18 runs: b96833d79f050aae
```

- Beside two token holders: unwrapped lld runs 6 on 4 tokens; the pin keeps 4 but idles (2.47 cores busy); DTLTO
  keeps p95 4 and fills the box (3.61), because its width grows when the holders finish and the pin's cannot.
- Alone, the three arms read the same (3.52-3.59 cores busy): DTLTO costs nothing on an idle pool.
- A first run of this script while three other agents ran suites on the same 4 vCPUs read DTLTO below the pin
  (1.75 vs 2.13 cores busy beside, link 17-33 s): a loaded host reads as noise, not as the distributor.
- DTLTO's sampled peak touches 5-6 once (p95 4): make, sh and the backends' loader start count as runnable; the
  `held` column is the token reading.

### bst capture arm (round 204)

Host as above, quiet (no other agent). BuildStream 2.8.2 (venv, bundled buildbox), bwrap; a scratch project:
`thin.bst` (`kind: make`, 12 modules x 100 functions, `ld.lld -shared` link, pinned clang/lld 22.1.8 and make 4.4.1
in the sysroot) beside `burn-a.bst`/`burn-b.bst` (two `make -j2` targets spinning 20 s); `max-jobs: 4`,
`builders: 3`. Command per arm: `bga capture run --host-samples ... --raw-log ... --run-dir ... <arm flags> .
plane2.json -- bst --no-interactive build all.bst`, arms `--jobserver off`, `--jobserver auto
--jobserver-auth fifo`, the same plus `--jobserver-lto dtlto`; three reps, read from Plane 2 and the host samples.

```text
arm    rep   thin peak  link s  link closed by  cores busy in link  backends (width)  thin build s  wall s
off    1-3   -          11.6 / 11.4 / 11.0  make   3.98 / 3.97 / 3.99   -          19.1           22.7-22.8
pin    1-3   1          37.6 / 39.4 / 36.2  reap   2.42 / 2.38 / 2.36   -          53.2 / 56.6 / 51.6  57.1-61.9
dtlto  1-3   3          15.0 / 17.9 / 17.6  reap   3.16 / 3.29 / 3.22   12 (3)     31.8 / 31.9 / 30.9  35.8-37.5
jobserver_decisions: thin.bst, burn-a.bst, burn-b.bst 'joined' on every pin and dtlto rep
```

- DTLTO's backend width (3) and work-in-link peak (4) stay <= -j4; the pin holds lld at 1 for the whole link.
- `off` is fastest here because it oversubscribes: lld takes every thread beside the burners (busy 3.98).
  The burners are static busybox loops the hook cannot see, so the busy column is the only reading of them.
- Default auth (`--jobserver auto`, which resolves to `fd`) reads differently: make 4.4 hands the link recipe
  `-2,-2`, the wrapper runs on the implicit token, DTLTO gets 1 slot (link 37.3 s, busy 1.59). Filed `UX-1862`.
- fdsdk's `components/llvm.bst` (master, read 2026-12-05) tracks `llvmorg-22.1.8`, so its lld can distribute,
  but it is `kind: cmake` with no `-DLLVM_ENABLE_LTO`: it is no ThinLTO link until a variant sets it.

### Owner's 16-core LLVM arm (prepared, not run)

Needs a quiet 16-core host, lld and clang >= 21, and an LLVM tree configured `-DLLVM_ENABLE_LTO=Thin
-DLLVM_USE_LINKER=lld` and built up to its last link (`ninja bin/clang` then `rm bin/clang`). Take the link line,
`ninja -t commands bin/clang | tail -1 > link.sh`, and replace its `-fuse-ld=lld` with `--ld-path={LD}`. Then:

```bash
python3 tests/dtlto_arms.py --link link.sh --link-dir <llvm build> --link-out bin/clang \
    --lld <ld.lld >= 21> --clang <clang> --jobs 16 --burn-s 60 --reps 3
```

`--link` runs that line in place of the generated fixture, `{LD}` the arm's wrapper (pin, dtlto) or bare lld
(off). Paste the table here; the acceptance is DTLTO's held peak <= 16. Smoke-tested in this container on a
12-module `-shared` link through the clang driver: off peak 6 busy 3.63 link 10.7 s; pin peak 4 busy 2.37
link 17.8 s; dtlto p95 4 held 4 busy 3.28 link 13.8 s; one output sha `75c71634aa8e4a2a`.
