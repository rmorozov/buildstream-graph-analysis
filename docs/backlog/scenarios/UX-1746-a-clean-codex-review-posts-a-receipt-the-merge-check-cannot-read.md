# UX-1746: a clean Codex review posts a receipt the merge check cannot read

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge steward on #384 and #380, 2026-12-05 | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_codex_review_is_read_from_github.py::test_a_receipt_on_the_head_is_a_review`

## Motivation

`dev_codex_status.py` counts a review only from a submitted review or a +1 reaction. A clean review on #384
(`a2aa448533`), #380 and #366 posted neither: Codex wrote a `codex-review-receipt:v1` issue comment
("Didn't find any major issues", **Reviewed commit:** `a2aa448533`). The tool read FAIL, so the `UX-1490` hook
blocked a merge Codex had cleared.

## Decomposition

surfaces: `reviewed_shas` in `tools/dev_codex_status.py`; `docs/contributing/codex-reviews.md`
guards: a bot receipt on the head, someone else's receipt, an old receipt with code after it, time order
gap: the clean-review channel is unread
track: bounded

## Required Fix

A bot receipt counts as a review on the commit it names; its short sha is widened to the head when it is the
head's prefix, and reviews and receipts are ordered by time so the last one decides.

## Out of Scope

Trusting the summary marker; findings, which stay read from inline comments.

## Acceptance Test

#384 reads exit 0 at `a2aa448533`; a receipt by another author, or on an older sha with code after it, does not.

## Outcome (steward, 2026-12-05) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
$ python3 tools/dev_codex_status.py 384     # main 02686548
#384 head a2aa448533; marker says {"code_review": {"commit_sha": "a2aa4485...", "status": "completed"}, ...}
  FAIL: code changed after the reviewed ff102fdd07: tests/conftest.py, ...
```

### After

```text
$ python3 tools/dev_codex_status.py 384; python3 tools/dev_codex_status.py 380; python3 tools/dev_codex_status.py 366
rc=0 (head a2aa448533)   rc=0 (head 3f7d8dcafb)   rc=0 (head 8f7b3ccdd4)
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_codex_review_is_read_from_github.py tests/unit/test_a_merge_waits_for_codex.py
33 passed
```

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | a receipt from any author counts | 1 of 11 |
| M2 | every receipt counts for the head | 1 of 11 |
| M3 | reviews and receipts unsorted | 1 of 11 |
| M4 | receipts ignored | 3 of 11 |

### Deviation from the Required Fix

None. The module docstring's middle paragraph is reflowed so the file stays at its 190-line size cell.
