# UX-4602: the layout saving times its two states apart

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** run 52850520397 of PR 614, job 163606889360, 2026-12-30 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_browser_is_the_library.py`

## Motivation

The test times 25 reflows with `content-visibility` and then 25 without, and asks the medians to differ by 4.5 ms:

```text
content-visibility bought -1.5 ms, under the 4.5 ms floor: 23.1 ms with it against 21.6 ms without, on a 6251-element page
```

`UX-422` chose the difference because a term added to both cancels. The two states are timed one after the other, so a load that comes for the first half is in one of them only.

## Decomposition

surfaces: `tests/unit/test_the_browser_is_the_library.py`
inputs: the page as shipped, and without the declaration; no load, a load through the probe, and one on its first half
gap: the two readings compared do not share a moment
track: bounded

## Required Fix

The two states are timed in turn, 25 times each, and the fastest of each is compared. The 4.5 ms stay.

## Out of Scope

The floor, and what the page's layout costs.

## Acceptance Test

The shipped page passes and the page without the declaration fails, with and without 17 ms added to the first 25 timed reflows.

## Outcome

`macro_micro`, ms saved. Both probes read the same page in the same browser, and the 17 ms are a busy wait inside the timed reflow:

```text
                               main's probe   the new one
shipped, idle                       18.7          24.3
shipped, 17 ms on the first 25      -6.1          26.1
removed, idle                       -0.6           0.1
removed, 17 ms on the first 25     -18.0           0.7
```

Four runs each with 0, 8 and 24 busy loops that come and go every 0.4 s: the new probe saves 22.8 to 24.5 ms on the shipped page and -0.1 to 0.8 ms without the declaration. Main's saves 17.8 to 24.9 ms.

The style that turns the optimisation off is switched between two reflows of one script. The switch holds without a frame between: 52 sections are skipped in one state and none in the other.

| mutation | reddened |
|---|---|
| `content-visibility: visible` in `style.css` | the test, -0.7 ms |

**Not known:** what the load on CI's runner was. The shape, one half slow and the other not, is what the test replays.
