# UX-2927: on a phone a real run's header is 110 px and covers the title a link lands on

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_layout_yields_to_what_it_holds.py`

## Motivation

At 390x844 the sticky header is 110 px on F and L and 130 px once a reader is picked; §3i allows 72. Following the
first action, the header ends at 110 px and the element's title starts at 103, so the link lands with its title cut and
half of its fold button covered. S has no capture date, so its header is 90 px and its title is clear. `--head` is
4.5rem below 60rem. The pages the guards build are generated ones like S.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: the header and `--head` in `bga/viewer/style.css`
inputs: a run with a date and without, a reader picked and not, a long run name; 390 and 1440
journey: follow a link from the first screen on a phone
gap: the offset is a constant and the header's height is not

## Required Fix

The compact header stays within its budget with a date and a reader, and an anchor clears it whatever its height.

## Out of Scope

The wide layout, 46 px there.

## Acceptance Test

At 390 on a run with a start time, with and without a reader, the title of a followed link starts below the header and
the header is at most 72 px; removing the date from the fixture must not be what makes it pass.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

```text
header at 390, touch   before              after
F, L                   110 px, 130 picked  70, 70 picked
N, D                   -                   70
S                      90                  70
```

`--head` is the header's own height, read by a ResizeObserver. The reader's question is the picker's title on a phone.

`python -m pytest -q tests/unit/test_the_layout_yields_to_what_it_holds.py` prints `7 passed`; under each mutation:

| mutation | first red |
|---|---|
| a constant offset | `test_the_offset_is_the_headers_own_height` |
| the old stacked header | `test_the_phone_header_keeps_its_budget_and_a_link_lands_clear_of_it` |
| the question back in the header | the same |
| the question dropped from the picker | the same |
