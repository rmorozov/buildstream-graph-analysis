# UX-1853: an attached relay feeds a pool it did not make

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py`

## Motivation

A make that mints its own pool (a forced `-jN` from argv, an expanded `MAKEFLAGS`, `--eval`, a Makefile `+=` or
`$(J)`) seeds it with N-1 `+` bytes and runs past the pool's ceiling: 8 at once under a pool of 4 on 4.2.1, 4.3 and
4.4.1 (design §1, `proto/run.sh`). The gate (`UX-1854`) drops the seed and needs a relay that feeds make's pool from
ours: `relay_step` today runs only on a pool it created.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (`relay`), `docs/design/jobserver-protocol.md`
guards: a FIFO pool of 4, a test-made pipe, a reader taking tokens; stop, ctl EOF, SIGKILL of the ctl writer
gap: `relay_step` feeds only a pipe it made
track: judgement (opus, systems) - the design's CLI and stop protocol

## Required Fix

`bga-token relay --attach (R,W|fifo:PATH) --ctl FD [--done FD]` runs `relay_step` on a pool it was given. Its width
is 1 + the ctl bytes read. A stop byte reads the pool back, returns the parent tokens with rows, writes width-1 bytes
into the pool and closes. ctl EOF returns the tokens without the refill. Protocol: an `attach` relay in the actor
table, Version 6.

## Out of Scope

The gate itself (`UX-1854`); which rows a copy pool writes (`UX-1855`).

## Acceptance Test

`tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py`, under a FIFO pool of 4, a test-made pipe and a
reader taking tokens: the reader never holds more than 3 copies; after stop the pipe holds exactly width-1 bytes and
the vault equals the seed; after SIGKILL of the ctl writer the vault equals the seed. Mutations: skip the refill (the
pipe is short: red); give tokens back without `release` rows (books open: red).

## Outcome (round 206, 2026-12-06) — 🟢 Done

**Premise:** held — `relay_step` ran only on a pipe `relay_main` made: `relay --attach` was a usage error.

### The gap, measured

```text
$ python3 -m pytest -n 2 -q tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py   # round-206's token.c
E   AssertionError: width 3 under ceiling held 0
E   AssertionError: width 3 under adaptive held 0
E    +  where 0 = take_until(3)
E   AssertionError: assert 'is the vault' in 'usage: bga-token run --tool T --cap N ...
============================== 4 failed in 26.76s ==============================
```

No attached pool was fed: the reader took 0 copies, and the CLI printed its usage.

### After

```text
$ python3 -m pytest -n 2 -q tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py
============================== 4 passed in 2.77s ===============================
```

Vault FIFO of 4 (`abc`), a test-made pipe attached as `R,W`. Width 3 held 2 (`ceiling`) or 3 (`adaptive`), and
width 8 held 3, never more. After stop the pipe held 7 bytes then EOF, the vault `abc`, and every row closed. After
SIGKILL of the ctl writer: vault `abc`, pipe 0, 3 acquire and 3 release rows. Done reached EOF within 2 s both ways.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | skip the refill (`short_by = 0`) | stop ×2 (`the pipe holds 0 bytes after stop, not width-1 = 7`), 2 failed |
| A2 | tokens home by `give_back` without `release` rows | stop ×2 (`open relay rows after stop`), ctl EOF, 3 failed |
| A3 | the vault accepted as the attached pool | vault refusal (exit not 2), 1 failed |
| A4 | ctl EOF refills too (`stop != 0`) | ctl EOF (`ctl EOF refilled the pool`), 1 failed |
| A5 | `BST_TRACE_JOBSERVER_SUBPOOL=ceiling` read as adaptive | stop[ceiling] (`width 3 under ceiling held 3`), 1 failed |

Each was applied to `token.c`, the suite run (4 tests), and the file restored from a copy. After the revert: 4 passed.

### Verifier holds, answered

The opus verifier passed it with holds: three decisions had no guard, and a `--ctl` on the vault's own fd ate 3
tokens with no row. Now refused, exit 2, as a `--done` on the vault is (J2). Five guards added, 9 pass:

| # | mutation | reddened |
|---|---|---|
| M8 | no vault: a `+` not passed into the pool | no-vault pass-through, 1 failed |
| M9 | a caught signal ignored | signal, 1 failed |
| M10 | a caught signal keeps the tokens | signal, 1 failed |
| M11 | fed at width 1 | none: equivalent, `cap` is 0 until the first `+` widens it |
| M12 | the ctl/done vault check removed | ctl and done, 2 failed |

Open for UX-1854: copies a grandchild holds past make's `close(w)` leave the pipe over its count (J1 by design, J4).

### Deviation from the Required Fix

None. The design left four things open, decided here: a `+` on ctl widens and any other byte stops; nothing is fed
below width 2; idle copies are read back on ctl EOF too (J1); with no trusted vault each `+` passes into the pool.
Added beyond the Fix: an attached pool that is the vault is refused, exit 2, vault untouched (J2; A3 above).

```text
$ python3 -m pytest -n 2 -q $(python3 tools/dev_touching.py --base round-206 --list)   # 64 files
13 failed, 3879 passed, 4 skipped in 537.43s   # 12: tests/ci_reference.json etc. absent; 1: this guard's ctl race
$ python3 tools/dev_records.py fetch; <the 7 failing files again>   # race fixed: ctl written before the spawn
140 passed in 22.85s
$ make lint; python3 tools/dev_sizes.py --check
lint=0
sizes ok: 190 file(s) measured, none above the cell /home/user/t1853/tests/quality_reference.json records
```

