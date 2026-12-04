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
$ python3 shapes.py ... 4.4.1 ; ... 4.2.1
notoken            4.4.1 rc 0 peak 4 jobs 12      notoken            4.2.1 rc 0 peak 4 jobs 12
unread_fifo        4.4.1 rc 0 peak 4 jobs 12      unread_fifo        4.2.1 rc 0 peak 4 jobs 12
flat_real          4.4.1 rc 0 peak 4 jobs 12      flat_real          4.2.1 rc 0 peak 4 jobs 12
flat_real_notoken  4.4.1 rc 0 peak 8 jobs 12      flat_real_notoken  4.2.1 rc 0 peak 8 jobs 12   # said, below
$ python3 -m pytest -n 2 -q tests/unit/test_a_fallback_that_cannot_relay_keeps_make_inside_the_pool.py
9 passed in 10.49s
$ python3 -m pytest -n 2 -q <dev_touching.py --base 096c0fd03 --list: 60 files>
13 failed, 3428 passed, 4 skipped in 507.70s   # 12 records unfetched (fixed: dev_records.py fetch, 136 passed), 1 skip reason undeclared (declared)
$ python3 -m pytest -n 2 -q <45 more files naming the wrappers, token.c or build_helper>
836 passed, 1 skipped in 209.06s
```

Both fallbacks (`bga_run_make` with no `$BGA_TOKEN`; the relay's "jobserver unavailable") exec make without its
`-jN` and with MAKEFLAGS' auth, so make joins the parent pool uncapped; stderr says `-jN not applied, joining the
pool uncapped`. Measured first: 4.4.1 and 4.2.1 both join that way on an fd pool; 4.4.1 on a FIFO. make 4.2.1 on a
FIFO stops (`internal error: invalid --jobserver-auth string 'fifo:...'`, rc 2, where `-j1` had run), so a FIFO
goes down to a make before 4.4 as a pair onto the same FIFO, as the relay's own child gets one: in the shell when
`make --help` names no `--jobserver-style` (`exec 9<>FIFO`, `--jobserver-auth=9,9` last before `--`), in the relay
always (an `O_RDWR` reopen checked `same_fifo`). `bga_trusted` with `/dev/fd` unusable asks `$BGA_TOKEN check`
(it fstats the fds): verdict `trusted`, or `reopen failed` (one pipe it cannot reopen without /proc), trusts. With
neither, stderr says `/dev/fd unusable and no token helper: the pool R,W is unchecked, not relayed`.

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| M1 | the no-helper fallback's `-j1` back | `no_token_helper` 4 of 4 (`8 at once`) |
| M2 | the relay's unavailable path's `-j1` back (`relay_serial`'s argv) | `relay_with_no_proc` 4 of 4 (`8 at once`) |
| M3 | `bga_trusted` reads `reopen failed` as untrusted | `relay_with_no_proc[*-fd]` 2 of 2 (`8 at once`) |
| M4 | the relay's FIFO not handed down as a pair | `relay_with_no_proc[4.2.1-fifo]` 1 (rc 2, `invalid --jobserver-auth`) |
| M5 | the shell's FIFO not handed down as a pair | `no_token_helper[4.2.1-fifo]` 1 (rc 2) |
| M6 | the unchecked pool not said | `neither_dev_fd...is_said` 1 |

M2 first left the `fd` case green: that shape was flat (`flat_real`), where `-j1` peaks at 1; both styles now nest.
The /proc tests need `unshare -m` (or `-r -m`); a host refusing both skips 5 (declared in `KNOWN_SKIP_REASONS`).

### Deviation from the Required Fix

Two additions to the session's decision, each measured above: the FIFO-as-pair for make 4.2.1 (without it the
fallback exits 2 where `-j1` ran), and `reopen failed` read as trusted (`check` reopens through /proc, so with
/proc gone a real pool never reads `trusted`). A pool with neither /dev/fd nor a helper is said, not decided.

```text
make lint   clean: 628 finding(s) match tests/quality_baseline.json
```
