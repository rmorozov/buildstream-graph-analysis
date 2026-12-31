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

`docs/audits/data/round-369/layout_under_load.py` takes the probe out of main's test and out of this one, and runs both in one browser on `macro_micro`. `load` is a busy wait of 17 ms inside each of the first 25 timed reflows; `removed` is the page without the declaration. Each line is ms without it, ms with it, and the saving:

```text
$ python3 docs/audits/data/round-369/layout_under_load.py bbe9cab21
shipped idle bbe9cab21: 34.4 - 15.9 = 18.5
shipped load bbe9cab21: 33.3 - 32.6 = 0.7
shipped idle this tree: 34.6 - 10.0 = 24.6
shipped load this tree: 33.0 - 9.6 = 23.4
removed idle bbe9cab21: 34.6 - 34.8 = -0.2
removed load bbe9cab21: 38.5 - 52.5 = -14.0
removed idle this tree: 34.8 - 34.7 = 0.1
removed load this tree: 35.0 - 34.7 = 0.3
```

Under that load main's probe is red on a good page, at 0.7 against the floor of 4.5. The new one is green on the good page and red on the other, with it and without.

The mutations are `docs/audits/data/round-369/mutations.sh`, which makes each in a worktree of `HEAD` and runs its test.

```text
$ bash docs/audits/data/round-369/mutations.sh
== content-visibility gone
E   AssertionError: content-visibility bought 0.4 ms, under the 4.5 ms floor: 32.2 ms with it against 32.6 ms without, on a 6255-element page
1 failed
```

**Not known:** what the load on CI's runner was. Its shape, one half slow and the other not, is what the script replays.

**Outside review** of `32e806908`, one finding, fixed: these readings named no command. The scripts are kept now, and the figures are their runs, on 4 processors.
