# UX-3426: a START line printed on BuildStream's tick loses or misnames its sandbox

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `bst-tests` on PR 531, 2026-12-24 | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_overlapping_sandboxes_resolve_by_their_commands.py`

## Motivation

`test_readme_sequence_joins_by_uid_when_build_root_is_overridden` failed on both CI images, `certain` 0 for 1, on a branch
that does not touch the capture. `bst` 2.8.2 prints its messages on a one-second tick (`Scheduler._tick`), so an element's START
line trails its sandbox by up to a second, plus the wrapper's own lag (0.46 s, UX-64). `correlate_invocations` allowed 1.0 s.

## Decomposition

surfaces: `correlate_invocations` in `tools/bst_native_build_tracer.py`
inputs: a digest of one element; a digest of several; neighbours a second apart; a lag of a tick and a read
journey: the README's capture and correlate on a project that sets its own `build-root`
gap: UX-1399's guard tried the read lag (0.46 s) and no tick

## Required Fix

The allowance before a span's start is the tick plus the read lag. The allowance after its end stays 1.0 s.

## Out of Scope

Reading the start from the element's own log, which has whole seconds only.

## Acceptance Test

A sandbox 1.46 s before its START line resolves by its commands; over seeded schedules printed on the tick, none is named after
an element that did not run it. An allowance of 1.0 s reddens both.

## Outcome (session, 2026-12-24)

**Premise:** held. The CI log cuts the correlation short, so the lag on those runners was not read; the mechanism was reproduced.

### Before

11 captures of the fixture started their sandbox 0.69 to 0.90 s before its START line. With `bst`'s tick slowed to 1.3 s the lag is
1.09 to 1.10 s, and main `e727d6603` and this branch without the fix fail alike: every count 0, the sandbox in `ambiguous`.
`docs/audits/data/round-298/start_line_allowance.py`, 1,500 schedules of 12 sandboxes, reads up to 0.46 s late:

```text
allowance   distinct commands: named rightly   shared commands: rightly   wrongly
1.0 s       17,001 of 18,000                   8,753                      309
1.5 s       18,000                             8,423                      0
2.0 s       18,000                             7,690                      0
```

### After

1.5 s, the tick plus the read lag. The slowed build passes. The breaker found no High: with ends logged and lags to 1.46 s, no
new wrong name over eight mixes of 75,000 sandboxes, and up to 3.3% of right names become ambiguous where commands are shared.
Its older findings are UX-3427, UX-3428 and a Low in round 298's document; UX-3427's window is 0.5 s wider now.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| M1 | the allowance is 1.0 s | three tests of the guard |
| M2 | the allowance is 2.0 s | `test_the_tolerance_admits_the_measured_lead_and_no_more` |

### Deviation from the Required Fix

None. The failing test now prints the whole correlation and the build's log.
