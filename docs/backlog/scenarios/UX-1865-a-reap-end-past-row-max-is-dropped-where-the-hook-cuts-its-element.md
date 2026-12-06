# UX-1865: a reap END past `ROW_MAX` is dropped where the hook cuts its element

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker on #393 (`fb13c96b`, F3), 2026-12-05; round 204's own breaker (F6) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_a_reap_end_past_row_max_keeps_its_key.py, test_an_end_closes_only_the_process_it_names.py

## Motivation

`trace_reap` gives up when its line reaches 8192 bytes (element of ~8150 bytes) while the hook cuts the element
(`UX-1564`) and still writes its START, so an `_exit`ed child stays open. Not a regression: main has no reap END.

## Decomposition

surfaces: `trace_reap` in `tools/jobserver/client/token.c`
guards: an element at 8000, 8150 and 9000 bytes
track: judgement — cut to the hook's rule (`UX-1564`) or share one helper

## Required Fix

`trace_reap` cuts the element and invocation as the hook does, so its key matches the START's.

## Out of Scope

Element names of that length in practice.

## Acceptance Test

An 8150-byte element: the child closed by reap. Mutation: the cut removed (open).

## Decision

Architect, round 208 (2026-12-06), one identity for UX-1860/1861/1864/1865; revised the same day to absorb the breaker's `## Attacks` (rejections in Rejected).

```text
Route:     `trace_end` (the reap END and the self END) cuts the way the hook's UX-1564 head does once a line passes ROW_MAX. It always keeps the fixed head, the words (`src= exit= start=`) and ` argv=unread cmd=\n`, then the invocation up to the room left, then the element up to what remains. It never refuses a line.
Rejected:  a header shared by hook.c and token.c: each binary is built from one source and the prebuilt stamp hashes only that source (prebuilt.py SOURCES), so a header edit would ship stale binaries; a constant cut (element <= K in every writer): it changes UX-1564's hook rule and its guard for names no build has, on a Low row; refuse and count: it loses the close; a leading `\n` frame: UX-1610's (see UX-1864); an 8.1 kB inv kept whole on both sides: it needs that same constant cut, so it is named as the residual instead.
Files:     tools/jobserver/client/token.c tests/unit/test_a_reap_end_past_row_max_keeps_its_key.py tests/unit/test_an_end_closes_only_the_process_it_names.py
Size:      ~25 (plus ~40 of test)
Guard:     A hooked `sh -c 'kill -9 $$'` under `bga-token run`, inv `s`, element 8000, 8150 and 9000 bytes: each is closed by reap with signal:9, and every line is <= 8192 bytes and ends in a newline. The child is killed rather than `_exit`ed because, after UX-1860, `_exit` writes its own END.
Mutation:  remove the cut so `n >= ROW_MAX` returns again (8150 and 9000 stay open: red).
Class:     product
Invariant: A key the START kept whole is the key every END for that pid writes. Residual, named, not fixed: the START's and the END's words differ in length (jsauth against rusage against `src= exit= start=`, ` argv=unread cmd=\n` 18 bytes against `cut`'s 15, ts widths), so a key past ~7.5 kB is cut to different lengths: an element with no inv (in the hook today), or an inv of ~8.1 kB. inv is a sandbox id of a few bytes. The walk adds a cut element with inv.
Proof:     No new question. The cut reads only the token's own environ, which only it can change, and its own stack buffer; the identity is UX-1864's start=.
Split:     After UX-1864. Parallel with UX-1860. Before UX-1861 on token.c, so the self END inherits the cut.
Question:  none
```

## Attacks

Breaker design pass, 2026-12-06 (probes in /tmp/claude-0/ux1904-design/; R = reproduced, r = reasoned).

- **Low, r** — START and END words differ in length (` argv=unread cmd=\n` 18 bytes vs `cut` 15, `src= exit=` vs jsauth, ts widths), so an `inv` of ~8.1 kB is kept whole by the START and cut by the END. Guard: an 8100-byte inv stays closed, or the residual names inv too.
- **Low, R** (from UX-1860) — frame each line with a leading `\n` after a short write.

## Outcome

Gap measured — the guard against the base's token.c (`5da887cea`), `pytest -n 2 tests/unit/test_a_reap_end_past_row_max_keeps_its_key.py`:

```text
FAILED ...test_a_killed_child_of_a_long_element_is_closed_by_reap[8150]
FAILED ...test_a_killed_child_of_a_long_element_is_closed_by_reap[9000]
2 failed, 1 passed
```

Close measured — `trace_end` cuts inv to the room left, then the element; same command: `3 passed`.
`test_an_end_closes_only_the_process_it_names.py`: `327 passed, 2 skipped`.

| mutation | reddened | count |
|---|---|---|
| refuse again: `if (need + strlen(element) + strlen(inv) >= sizeof line) return;` | `[8150]`, `[9000]` | 2 failed, 1 passed |
| `tail[]` without its `\n` | every line must end in `\n` | 3 failed |
| walk: tracer `_pair_key` keyed on element, with `_CUT` (8080 / 8060) | seeded walk | 300 failed |
| same tracer mutation, `_CUT = ("e.bst", "e.bst")` | none: the cut is what discriminates | 300 passed |

