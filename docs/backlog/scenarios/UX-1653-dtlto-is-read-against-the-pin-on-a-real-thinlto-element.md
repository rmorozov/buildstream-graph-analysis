# UX-1653: DTLTO is read against the static pin and no jobserver on a real ThinLTO element

**Priority:** Medium | **Status:** 🟡 In Progress — container arm done; bst capture arm and owner 16-core LLVM arm open | **Depends on:** `UX-1652` | **Found by:** Ruslan's DTLTO thread, 2026-12-04 (prototype and readings: /mnt/project-files/dtlto-2026-12-04/) | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:a 16-core host with LLVM >= 21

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

### What remains

- bst capture arm: a ThinLTO element in `bst-examples` whose final link runs lld >= 21, captured three times
  (`BST_TRACE_JOBSERVER_LTO` unset, `pin`, `dtlto`) and the `jobserver_decisions` rows read; needs bst and bwrap,
  absent from this container. Check fdsdk's LLVM version first.
- Owner's 16-core LLVM arm (LLVM built `-DLLVM_ENABLE_LTO=Thin`, lld >= 21), Ruslan runs:
  `python3 tests/dtlto_arms.py --jobs 16 --burn-s 60 --modules 64 --funcs 400` (burners are fixed at two;
  point the link at LLVM's own objects by replacing the generated fixture if a real link is wanted), and pastes the table.
