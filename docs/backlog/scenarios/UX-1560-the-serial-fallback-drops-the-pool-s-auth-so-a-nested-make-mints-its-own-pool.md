# UX-1560: the serial fallback drops the pool's auth, so a nested make mints its own pool

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1543` | **Found by:** breaker on #365 Codex answers, 2026-12-03 (F5) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_fallback_that_cannot_relay_keeps_make_inside_the_pool.py`

## Motivation

With no token helper the wrapper runs `exec "$real" -j1 "$@"` (`tools/jobserver/client/wrappers/_common.sh:820`),
and the relay's "jobserver unavailable (...): running serial" path (`tools/jobserver/client/token.c:637`) does the
same: `-j1` drops the inherited auth for the whole subtree, so a nested `$(MAKE) -j8` under it mints its own pool.
`bga_trusted`'s `/dev/fd` test (`_common.sh:167-168`) also fails with `/proc` unmounted, leaving `make -j8`
unrelayed. Pre-existing.

```text
brk185c/notoken.py        (BGA_TOKEN unset, FIFO P=4)          peak 8; escape ('make -j8 -f Inner.mk', 8) reported
brk185c/unread_fifo.py    (/proc unmounted, FIFO)              relay unavailable -> serial; peak 8
brk185c/flat_real.py      (/proc unmounted, fd pool)           bga_trusted fails -> make -j8 unrelayed, peak 8
```

## Decomposition

surfaces: the serial fallback in `bga_run_make`; `token.c`'s unavailable path; `bga_trusted`
guards: `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`
gap: a subtree outside the pool after a fallback
track: judgement (serial while keeping the auth, or a pin the nested make cannot lift)

## Required Fix

A fallback that runs serial keeps the subtree inside the pool: a nested `$(MAKE) -jN` under it never runs wider
than the pool; a pool whose fds cannot be checked through `/dev/fd` is decided another way or said.

## Out of Scope

A pool the build never had; the relay's width arithmetic.

## Acceptance Test

`notoken.py`, `unread_fifo.py` and `flat_real.py` shapes: peak ≤ 4 under a pool of 4. Mutation: the fallback's
`-j1` back (red).

## Outcome (round 185, 2026-12-04) — 🟢 Done

**Premise:** held — each of the three shapes ran 8 wide under a pool of 4, on make 4.4.1 and 4.2.1 alike.

### The gap, measured

`shapes.py` (the brk185c scripts rebuilt against this tree, scratchpad): pool of 4, `make -j8`, 12 jobs of 0.6 s;
`notoken` and `unread_fifo` over `+$(MAKE) -j8 -f Inner.mk`; the fd pool both ends with the write end writable
(the fixture's `R,R` read-only end gives make `write jobserver: Bad file descriptor` once it joins directly).

```text
$ python3 shapes.py . <scratch> notoken,unread_fifo,flat_real,flat_real_notoken 4.4.1   # and 4.2.1, at 096c0fd03
notoken            4.4.1 rc 0 peak 8 jobs 12      notoken            4.2.1 rc 0 peak 8 jobs 12
unread_fifo        4.4.1 rc 0 peak 8 jobs 12      unread_fifo        4.2.1 rc 0 peak 8 jobs 12
flat_real          4.4.1 rc 0 peak 8 jobs 12      flat_real          4.2.1 rc 0 peak 8 jobs 12
flat_real_notoken  4.4.1 rc 0 peak 8 jobs 12      flat_real_notoken  4.2.1 rc 0 peak 8 jobs 12
$ python3 -m pytest -n 2 -q tests/unit/test_a_fallback_that_cannot_relay_keeps_make_inside_the_pool.py   # at 096c0fd03
9 failed in 13.14s     # 7 of them `8 at once under a pool of 4`; 2 the unsaid unchecked pool
```

`-j1` is "forced in submake": make drops the auth for the subtree and the inner `$(MAKE) -j8` mints a pool of 8.
With /proc unmounted `[ -p /dev/fd/N ]` fails, so `bga_trusted` refused a real pipe and `make -j8` ran unrelayed.

### The close, measured

```text
$ python3 shapes.py ... 4.4.1 ; ... 4.2.1          # after the review fixes; host 4.3 from the verifier's argv0_sys.py
notoken      4.4.1 peak 4   4.2.1 peak 8 (FIFO, no helper: serial, said)   4.3 fifo 8 (same) / fd 4; with helper 4 / 4
unread_fifo  4.4.1 peak 4   4.2.1 peak 4
flat_real    4.4.1 peak 4   4.2.1 peak 4
$ python3 -m pytest -n 2 -q tests/unit/test_a_fallback_that_cannot_relay_keeps_make_inside_the_pool.py
27 passed in 23.76s           # at 76afd32fd: 14 failed, 13 passed
$ python3 -m pytest -n 2 -q <69 files naming the wrappers, token.c or build_helper>
1693 passed, 1 skipped in 476.92s
```

Both fallbacks exec make without its `-jN`, MAKEFLAGS' auth kept: make joins the pool uncapped, and stderr says
`-jN not applied, joining the pool uncapped`. 4.4.1, 4.2.1 and 4.3 join an fd pool so; 4.4.1 a FIFO. Without the
helper there is no `as`: argv[0] is the real make's path and `$(MAKE)` skipped the wrapper (verifier: real 4.3,
peak 8), so the wrapper exports `MAKE=${MAKE:-make}` (environment beats make's default: 4.4.1, 4.2.1 and 4.3 print
`origin=environment`). The relay hands a make before 4.4 a FIFO as a pair: the checked vault, made blocking and
inherited (no second open). With no helper such a make runs `-j1` and says so: sh has no open of the FIFO that
neither creates (`<>`) nor blocks (`<`), and the verifier's `exec 9<>` clobbered fd 9 and grew MAKEFLAGS to rc 126
at 131050. `bga_trusted` without `/dev/fd` asks `$BGA_TOKEN check` and matches its verdict line whole (`trusted`,
or `reopen failed`: one pipe, not reopenable without /proc); `20,22verdict-trusted` is refused. With neither it says
`/dev/fd unusable and no token helper`. Every note is `|| :`: a full stderr no longer kills the `set -eu` wrapper.

### Mutations verified red and reverted (9)

| # | mutation | reddened |
|---|---|---|
| M1 | the no-helper fallback's `-j1` back | `no_token_helper` 8 (`8 at once`) |
| M2 | the relay's `-j1` back | `relay_with_no_proc` 12 of 12 |
| M3 | `reopen failed` read as untrusted | `relay_with_no_proc` 12 (the FIFO cases' nested make gets a pair) + `verdict_line` |
| M4 | the relay's FIFO not handed down as a pair | `relay_with_no_proc[4.2.1/host-fifo-*]` 4 (rc 2) |
| M6 | the unchecked pool not said | `neither_dev_fd...is_said` 1 |
| N1 | `MAKE` not exported | `no_token_helper` 8 (`8 at once`) |
| N2 | the verdict matched anywhere | `only_the_helpers_verdict_line_trusts_a_pair` 1 |
| N3 | the note fatal on a full stderr | `note_to_a_full_stderr` 1 (rc 1) |
| N4 | the relay's pair written after `--` | `relay_with_no_proc[*-fifo-vars]` 3 |

The first round's table said M3 reddened 2; it was 4 then (verifier), 13 now. The first guard hid N1: its shim
fixed argv[0] to `make`. The no-helper test now runs each make with argv[0] its own path (the pinned shim, or the
host's binary), the relay test as the relay's `--argv0` gives it; MAKEFLAGS with and without `--`. The relay's
`same_fifo` re-check is gone with the second open. M5 (the shell's pair) went with the shell's pair. The /proc
tests skip 14 on a host where `unshare -m` and `-r -m` both fail (declared).

### Deviation from the Required Fix

The relay's FIFO-as-pair and `reopen failed` read as trusted, each measured above. A make before 4.4 under a FIFO
pool with no helper keeps the old `-j1` (a pool the build never had: the capture narrows FIFO to fd for it,
`UX-874`); a pool with neither /dev/fd nor a helper is said, not decided. `MAKE` exported reaches makes run by
absolute path below, whose `$(MAKE)` then names the wrapper too.

```text
make lint   clean
```
