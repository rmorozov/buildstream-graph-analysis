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

Host: `nproc` = 4; `lscpu | grep 'Model name'` = `Intel(R) Xeon(R) Processor @ 2.30GHz` (a shared container: cores busy
topped out near 2.6 of 4 on the unpinned arm, against 3.6 in the prototype's session on the same fixture).
Toolchain: pinned clang/lld 22.1.8 and GNU make 4.4.1 via `jobserver_peak.client()`, `CLANG_SPAWN_CC1=0`;
`ld.lld` wrapper at `tools/jobserver/client/wrappers/`, `$BGA_TOKEN` from `token_fault.build_helper()`.

Command: `python3 tests/dtlto_arms.py` (12 modules x 400 functions, `-O2 -ffreestanding -flto=thin`, link
`-shared`, `make -j4 --jobserver-style=fifo`, burners hold 6 s, 3 reps, median [min-max]; sampler = runnable
threads of the make session every 10 ms). `held` = peak of burners + DTLTO backends from timestamped logs.

```text
burners arm    peak       p95        held cores busy        link s             backends s         wall s
      2 off    6 [6-7]    6 [6-6]    2    2.60 [2.52-2.83]  17.1 [15.4-17.5]   -                  17.1 [15.4-17.5]
      2 pin    4 [4-6]    4 [4-4]    2    2.13 [2.10-2.14]  21.9 [20.8-23.4]   -                  22.0 [20.9-23.4]
      2 dtlto  5 [5-6]    5 [4-5]    4    1.75 [1.49-3.03]  29.1 [17.0-33.0]   29.0 [17.0-32.9]   29.4 [17.1-33.3]
      0 off    4 [4-4]    4 [4-4]    0    1.83 [1.73-1.84]  24.4 [22.0-25.1]   -                  24.4 [22.0-25.1]
      0 pin    5 [4-5]    4 [4-4]    0    1.58 [1.52-1.84]  26.1 [21.9-26.9]   -                  26.2 [22.0-27.0]
      0 dtlto  6 [6-6]    5 [5-5]    4    1.21 [1.04-1.35]  36.0 [34.3-45.6]   35.9 [34.1-45.4]   36.2 [34.5-45.8]
output sha256 prefix, all 18 runs: b96833d79f050aae
```

Reading:

- Asserted and held: DTLTO's held-token peak is 4 <= -j4 beside the burners and alone; one output sha across arms.
- DTLTO grew to 4 slots (held 4) on both conditions; the pin held 2 beside the burners. That is the mechanism.
- It did not read as better here: DTLTO's cores busy (1.75 beside, 1.21 alone) is below the pin's (2.13, 1.58) and
  its link span is longer (29 s vs 22 s beside, 36 s vs 26 s alone). The prototype's 3.66 vs 3.22 did not reproduce.
- Sampler peak is above 4 for DTLTO (5-6, p95 4-5): runnable threads include make, sh and the backends' loader
  startup, a proxy for tokens held; the `held` column is the token reading.
- Spread is wide (DTLTO beside: link 17.0-33.0 s) on a shared 4-vCPU host; one arm's median cannot rank the arms
  here. Wall is a column, not the verdict (Out of Scope).
- The difference from the prototype is the distributor (`bga-token dtlto`, UX-1651, against the prototype's
  `bga_dtlto.py`) and the host's load; which of the two is not separated by this run.

### What remains

- bst capture arm: a ThinLTO element in `bst-examples` whose final link runs lld >= 21, captured three times
  (`BST_TRACE_JOBSERVER_LTO` unset, `pin`, `dtlto`) and the `jobserver_decisions` rows read; needs bst and bwrap,
  absent from this container. Check fdsdk's LLVM version first.
- Owner's 16-core LLVM arm (LLVM built `-DLLVM_ENABLE_LTO=Thin`, lld >= 21), Ruslan runs:
  `python3 tests/dtlto_arms.py --jobs 16 --burn-s 60 --modules 64 --funcs 400` (burners are fixed at two;
  point the link at LLVM's own objects by replacing the generated fixture if a real link is wanted), and pastes the table.
