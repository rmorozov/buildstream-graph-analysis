# UX-3185: the DTLTO width test assumes its sleepers are still running when the link asks for tokens

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 282's push-check, 2026-12-24 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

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

## Outcome

Closed 2026-12-24, round 296. The link's recipe waits until both sleepers have logged their start, and a sleeper ends when the link has; each
wait gives up after 60 s. 4 vCPU container, `pytest -n 2 -k summed_width` beside 12 `while True: pass`:

```text
main's test                                   2 failed (another --slots than 2)
this test, 10 times                          20 passed, 9.1-15.9 s a pair
this test, a wrapper that asks for width+1    2 failed
```

Deviation: the sleepers end when the link ends, not when it has its tokens. A sleeper's token goes back to the pool, and lld's distributor may
borrow from the pool while it runs, so ending them earlier would move the race into the count of two backends at once.
