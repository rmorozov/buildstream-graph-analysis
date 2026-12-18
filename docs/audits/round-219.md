# Round 219 - lane E of the jobserver batch: the jobserver wrapper's residue

Run on 2026-12-13 on `claude/project-thread-b4dlg8` (head `12aeea926`, base `2b044134f`), in the main checkout.
Lane E of the batch. The closer ran from the session's brief; the session judged, merged and owns the gate.

```text
closed        UX-2059 UX-1927 UX-2012 UX-2013  (4 rows; moved by the tracks, verified by --check)
open          UX-2011, UX-2062 (report-only route), UX-2063 (both Found by cases, open)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The closes

- `UX-2059`: one trust rule in three places (`trust.h` `pair_trusted`: token_check, jsgate's `reopen()` and the UX-2054
  mark check). The gate's constructor also fills each closed stdio fd 0-2 with `/dev/null` (`131689e68`), so make's
  pool never lands there. Gated clean-auth cells: peak 12 -> 4; 4.4.1 tokens 35/3 -> 3/3.
- `UX-1927`: the blank set is built once per process; `bga_fifo_pair` builds nothing before its fifo check;
  `bga_mf_split` is linear (`local LC_ALL=C`). One fork fewer per wrapped make with no auth.
- `UX-2012`: a regular file on the relayed fd, with no `/proc`, no longer mints tokens; the descriptor guard
  `test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py` holds the cells.
- `UX-2013`: a write-only pipe on the relayed fd, with no `/proc`, no longer stops the build; its helper's verdict is
  `UX-2059`'s `pair_trusted`.

## Design breaker passes

Four passes, one `## Attacks` section per row (`dev_breaker_due.py --design`):

- Pass 1: two Highs, both fixed. The rule refused the gate's own `relay --attach`, so every gated make ran on one slot
  (`UX-2059`); `env -u MAKEFLAGS` crashed the wrapper under `set -u` (`UX-1927`).
- Pass 2: a pre-existing High, a stdin-closed 4.3 minting its pool on `0,3`; answered by a guard cell and pass 3's fix.
- Pass 3: a High, fds 0-2 refused and argv kept; fixed by making no fd number special and filling the closed fds.
- Pass 4: a stdout or stderr High under `-Orecurse`, pre-existing: residual, filed as `UX-2063`; a Low (the filler
  keyed on the name `make`), fixed by the image scan.

## Build breaker passes

- Pass 1 (on the round head, 82 tool uses): 1 new High. The fd-0-only fill moved 4.4.1's pool onto fds 1-2, where its
  own stderr went into the pool: 32 minted. Fixed: the filler fills every closed fd 0-2, and `UX-2059` is closed on it.
- Pass 2 (on the fixes): 0 new Highs.
- Push-check lost 1 token in about 150 runs. Traced under a fork storm: the fill left the attach relay's vault on
  fd 1, and `quiet_stdio` overwrote it (8ac247273: 11 of 300 lost). The lane's second High, so it went back to the
  architect (`UX-1905`): no token verb's fd sits on 0-2 (`above_stdio`). Design attack: 0 Highs.
- Pass 7 (on `7938cc2a0`): 0 new Highs, 0 lost in 2,100 storm runs. Two Lows at fd-limit edges, fixed fail-closed
  in `7399da0e6`. A pre-existing Medium filed as `UX-2064`.

## Verifier holds, with their fixes

- Two gate reds on `trust.h`.
- The fd 0 filler spun: 1.5 s CPU. Fixed.
- `names_fd0` was off by one and missed spellings (`5,\ 0`, `5,<tab>0`, `5,4294967296`). Fixed: an auth-like word
  must parse in int range, or its `fifo:` path must resolve, or no fd is filled.
- The no-`/proc` cells skipped as non-root on CI. Fixed.
- `strace` was missing on CI. Fixed.
- The tail split was quadratic. Fixed: `bga_mf_split`.
- Guard bounds were weak. Tightened.

## Owner decisions

- 2026-12-13 08:46Z: "Report it, keep its -jN" (`UX-2012`: below a refused pool, a make's explicit `-jN` is
  kept and reported, never capped).

## Residues left open

- `UX-2011`: a `/proc`-less middle make on a plain line doubles main's overrun. Not started.
- `UX-2062`: a recipe that strips MAKEFLAGS below a pool; report-only route. Its Out of Scope was fixed in `0a51fbd35`.
- `UX-2063`: a gated make with stdout or stderr closed under output sync lets its children mint. Found by (a) a stale
  or unclean auth word ahead of ours, and (b) a `bga-token relay` make with no preload; both pre-existing, both
  reproduced on `12aeea926`.
- `UX-2064`: a gated sub-make's `-j8 forced in submake` warning turns a `/dev/full` stdout into rc 1 where plain
  make ends rc 0. Pre-existing; filed.

## Agents

Each run is a row in `docs/audits/agent-runs.md` (`UX-1908`), priced from its transcript by `dev_track_cost.py --ledger`.
Groups below sum those rows. The session row is the whole live session transcript, not round 219 alone; the closer row
was written before the close commit, so it reads low.

| role | model | runs | tokens (fresh) | cost |
|---|---|---|---|---|
| session | opus-5-5 | 1 | 2237k | $48.26 |
| implementer | opus-5-5 | 1 | 2708k | $23.37 |
| breaker | opus-5-5 | 3 | 1324k | $20.58 |
| architect | opus-5-5 | 1 | 1094k | $19.84 |
| implementer | sonnet-5-5 | 2 | 2356k | $15.02 |
| verifier | opus-5-5 | 1 | 415k | $3.87 |
| verifier | sonnet-5-5 | 1 | 148k | $1.54 |
| verifier | haiku-5-5 | 1 | 1364k | $1.38 |
| guard-auditor | sonnet-5-5 | 1 | 96k | $0.62 |
| integrator | sonnet-5-5 | 1 | 89k | $0.50 |
| triager | sonnet-5-5 | 1 | 68k | $0.24 |
| closer | haiku-5-5 | 1 | 86k | $0.04 |
