# UX-3185: the DTLTO width test assumes its sleepers are still running when the link asks for tokens

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 282's push-check, 2026-12-24 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_lld_wrapper_opts_a_thinlto_link_into_dtlto_when_it_can.py`

**Flake:** tests/unit/test_the_lld_wrapper_opts_a_thinlto_link_into_dtlto_when_it_can.py

## Motivation

`test_a_real_thinlto_link_keeps_the_summed_width_at_four_and_matches_in_process` starts two `sleep 3` jobs beside the link under
`make -j4` and asserts the link got `--slots=2`. On a loaded host the link's wrapper asks after a sleeper ended, or before one
began, and gets another number. 4 vCPU container:

```text
make push-check, once                                 1 failed ([pinned make 4.4 fifo]), 7,996 passed
the file alone, and twice with -n 4                   46 passed, each time
the test's two arms beside 12 `while True: pass`      2 failed
```

## Required Fix

The sleepers end when the link has its tokens (a file the farm's `ld.lld` writes), not after a fixed 3 s, and the link starts
once both run.

## Out of Scope

The wrapper's own width rule.

## Acceptance Test

The two arms pass 10 times beside 12 busy processes, and a wrapper that takes 3 slots for 2 still reddens them.
