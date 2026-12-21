# UX-2435: the proxy refund cells assume a 16-page pipe and red on 3.14

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** steward, main push run on 80d0c0ef3 (#440 merged), 2026-12-21: test (3.14) red in three cells of `tests/unit/test_a_proxy_token_is_refunded_once_by_the_fifo_it_left.py`, 3.11-3.13 green in the same run | **Serves:** R5 | **Topic:** capture | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_proxy_token_is_refunded_once_by_the_fifo_it_left.py::test_a_spent_pipe_page_limit_skips_the_16_page_cells`

## Motivation

`take(..., n=9000)` reads `assert 8192 == 9000` (:74): the proxy FIFO holds 8192 bytes, a 2-page pipe, which is what
a new pipe gets once the user's `pipe-user-pages-soft` is spent. The cells hard-code a 65536-byte pipe (`filler =
65536 - ...`, :511) and a 9000-token take; UX-1670's `jobserver_harness.pipe_room` already names this class and
returns the pipe's real size. 3.14 ran last in the matrix, after the other cells had spent the soft pages.

## Decomposition

surfaces: `tests/unit/test_a_proxy_token_is_refunded_once_by_the_fifo_it_left.py` (the rig's pool sizes, `take`,
the filler arithmetic)
input classes: a 16-page pipe; a 2-page pipe (pages spent)
guards: the three cells with the pipe forced to 2 pages (F_SETPIPE_SZ 8192 on the rig's FIFOs)

## Required Fix

Size every take and filler from `pipe_room(fd)` rather than 65536 and 9000, or skip with a declared reason when the
room is below the cell's need; the write-past-PIPE_BUF claim keeps its own bound.

## Out of Scope

The refund logic itself (UX-1834).

## Acceptance Test

The three cells pass with the rig's FIFOs forced to 8192 bytes, and on a 3.14 matrix run.

## Outcome (steward fix on #444, 2026-12-21) — 🟢 Done

**Premise:** held. The three cells' arithmetic is a 65536-byte FIFO (a 9000-token take past PIPE_BUF, a filler to
65536, a total of 65536); a 2-page pipe cannot witness it, so scaling the numbers would test another write path.

### The gap, measured

```text
main 80d0c0ef3 test (3.14); #444 run 50750629298 job 156606651427 test (3.12), make test under xdist:
test_the_unpaid_rest_of_a_partial_refund_stays_the_oldest_hold  :74 assert 8192 == 9000
test_a_partial_refunds_rest_goes_to_the_fifo_its_tokens_left[foreign]  :547
```

### After

The rig records `jobserver_harness.pipe_room` for each FIFO (it asks for 16 pages, and reads the pipe's own size once
the soft pages are spent); the three cells call `rig.need()` and skip with the declared reason
"a 16-page pipe: the user's pipe-user-pages-soft is spent" (KNOWN_SKIP_REASONS, measured 0).

```text
$ python3 -m pytest -q tests/unit/test_a_proxy_token_is_refunded_once_by_the_fifo_it_left.py
42 passed
```

| mutation | guard | result |
|---|---|---|
| `rig.need()` removed from both cells | the spent-limit cell, pipes forced to 8192 (unpaid_rest, foreign, vault) | 3 failed; unpaid_rest reads `assert 8192 == 9000`, CI's own line |
