# UX-1453: a jobserver wider than its FIFO's buffer hangs the capture before the build starts

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-841 | **Blocks:** — | **Found by:** the jobserver corner-case inventory, 2026-11-30 (Ruslan's thread) | **Serves:** `--jobserver N` on a wide host, and a host short of pipe pages | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_pool_wider_than_its_pipe_is_refused_not_hung.py`

## Motivation

`open_jobserver` writes `ceiling - 1` tokens, blocking, into a FIFO no
client reads yet. The default buffer is 64 KiB:

```text
$ python3 p1.py 65536
ok 65535
$ timeout 5 python3 p1.py 65538
Alarm clock    rc=142
```

A host past `pipe-user-pages-soft` gives new pipes one page, which
moves the cliff to about 4,097.

## Decomposition

Input classes: width 1, 2, 65,536, 65,537, 300,000; past
`pipe-max-size`; a kernel that refuses `F_SETPIPE_SZ`. Journey: `bga
capture run --jobserver 70000`.

## Required Fix

Grow the FIFO with `F_SETPIPE_SZ` when the seed does not fit; if it
still does not, remove it and raise a `ValueError` naming both limits.

## Out of Scope

Proxy FIFOs: a proxy never holds more than its element's grant.

## Acceptance Test

Every width the kernel allows is seeded in full and read back; a width
it refuses raises naming `pipe-max-size` and leaves no FIFO; nothing
blocks past a 10 s timeout.

## Outcome

## Outcome (round 179, 2026-11-30) — 🟢 Done

**Premise:** held — width 65,538 blocked forever.

### The gap, measured

```text
$ git stash -- tools/jobserver/pool.py
$ python3 -m pytest -q tests/unit/test_a_pool_wider_than_its_pipe_is_refused_not_hung.py
4 failed, 4 passed in 40.29s
```

Widths 65,537, 65,538 and 300,000 and the no-grow kernel each hit the
10 s timeout inside the seed write; widths up to 65,536 passed.

### After

```text
$ python3 -m pytest -q tests/unit/test_a_pool_wider_than_its_pipe_is_refused_not_hung.py tests/unit/test_the_jobserver_fifo_has_a_lifecycle.py
16 passed in 0.47s
```

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | the old `open_jobserver` | 4 of 8 (timeouts) |
| A2 | no `F_SETPIPE_SZ` | 2 (65,537 and 65,538 refused where the kernel allows them) |
| A3 | no refusal when the pipe will not grow | 2 (timeouts) |

`pipe-max-size` is 1,048,576 here and root may pass it with
CAP_SYS_RESOURCE, so that case accepts either a full seed or a refusal
naming the limit - never a hang.

### Owner review of `0ced0dea` (2026-12-01)

Held twice. (1) The pipe was fitted to the seed: `open_jobserver(65538, seed=65536)` left the controller's first
add blocking. It now fits `n - 1`. (2) A proxy is a default 64 KiB pipe: a grant of 65,537 landed 65,536 and
was booked whole. `Broker.tick` now books what `_write_tokens` reports landed; the rest goes home.

| mutation | reddened |
|---|---|
| `_fit_pipe(fd, tokens)` | `test_a_small_seed_still_fits_the_pool_its_controller_may_grow_to` |
| grant booked as asked | `test_a_grant_past_a_proxys_pipe_counts_only_what_landed` |

### Deviation from the Required Fix

None.
