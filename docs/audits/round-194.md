# Round 194 - jobserver follow-up, lane "make wrapper follow-ups": UX-1631, UX-1632, UX-1635 closed; UX-1630 open; UX-1710, UX-1711 filed

Run on 2026-12-04 on `claude/project-thread-k2txc3` (base main `02686548`). The gate (`make push-check`) and the push are
the session's; this document is written before them.

```text
closed        UX-1631 (479c3614), UX-1632 (fea2c836, answered in a7db1578 and c6b747ae), UX-1635 (d17bcc13, answered in a7db1578)
                                  (three rows, moved by their commits in closed/0012.md, not moved again)
open          UX-1630 (89f0366f records the measurements; the linear route is a fork per long input, asked, not taken)
filed         UX-1710 (a command-line GNUMAKEFLAGS, or a shell-assigned or conditional MAKEFLAGS, carries a width)
              UX-1711 (a MAKEFLAGS value that make expands hides a width the wrapper cannot read)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

No row was moved by this close: step 1 of fixing guide §7a had nothing to move.

## What closed

Figures are each task's Outcome, measured on make 4.4.1 unless the row says otherwise.

- `UX-1631`: bash 5.2.21's top-level `.` is quadratic in the wrapper's argv count. Make wrapper at 8000 -> 32000 arguments,
  CPU, `make -j1` under bash: 0.075 -> 0.949 s (12.7x) before; the make wrapper's start 0.028 -> 0.079 s (2.8x) after. Every wrapper sources
  `_common.sh` through `_bga_source` under one positional parameter. Guard: `test_a_wrapper_starts_in_linear_time_in_its_argument_count.py`,
  12 passed. Deviation: none.
- `UX-1632`: a command-line `MAKEFLAGS=-j8` (and `+=`, `:=`, `::=`, `:::=`) sets make's width; the wrapper's scan did not read
  it. Before: `MAKEFLAGS=-j8` peak 8 and `MAKEFLAGS+=-j8` peak 11 under a FIFO pool of 4. After: peak at most 4, the relay
  at width 8, 21 spellings agreeing across dash, bash and `jobs_word`. Deviations: `MAKEFLAGS=` keeps its operator, so make's
  children see the rewritten literal value and lose the relay's auth, as they lose the parent's under bare make; `GNUMAKEFLAGS=`,
  `?=` and `!=` are not read (`UX-1710`); a value make expands (`$(N)`, `\8`) is not read (`UX-1711`).
- `UX-1635`: the ninja auth append was bounded per string (MAX_STRLEN), not against ARG_MAX on argv and environment together.
  Padding 2076696 (1000 bytes under bare ninja's largest): wrapped ninja exited 126 before, 0 after, with MAKEFLAGS as given and
  said on stderr. Padding 1977696 (100000 under): auth appended, rc 0. A size probe execs `/bin/sh` once where an auth is
  appended, with 256 bytes added for a `#!` interpreter. Deviation: the Acceptance Test's run is 1000 bytes under bare ninja's
  limit, not at it, because the wrapper's own exec and its three `BGA_*` variables take room.

## Mutations, summarised

Each row's table was run red and reverted.

| row | mutations | reddened, in brief |
|---|---|---|
| UX-1631 | 1 (the `make` wrapper's top-level `.` restored) | 1 (0.079 s at 8000 -> 1.459 s at 32000) |
| UX-1632 | 2 (assignment branch dropped in `bga_make_mf`; `jobs_word` reads no assignment) | 28; 26 failed |
| UX-1635 | 2 (probe skipped; probe always failing) | 1; 2 failed |

Breaker and verifier mutations, as answered: the dry-run promotion (`-` lead dropped, 2 failed); the `eval` restored past
`--` (0.98 -> 11.68 s at 32000 words, red); the bare `-j` and `--` reset lines (2 failed); the probe's `BASH` and `BASH_ENV`
(1 failed).

## Filed

- `UX-1710`: `GNUMAKEFLAGS=` (a width make 4.4.1 reads and the wrapper does not); `?=` (named by the verifier). No guard yet.
- `UX-1711`: a MAKEFLAGS value make expands (`$(N)`, `\8`) hides a width the wrapper cannot read. Found by the breaker.

## Verifiers and breaker

| role | model | effort | verdict |
|---|---|---|---|
| verifier | sonnet | high | HOLD `UX-1632`; PASS `UX-1631`; PASS `UX-1635` with a guard-sensitivity gap |
| breaker | opus | high | six findings reproduced; all fixed in `a7db1578` except the expansion class, filed as `UX-1711` |

The verifier's `UX-1632` holds (`MAKEFLAGS+=j8` alone, bare `-j` then `-j0`, `--` then `+=`, `?=` unfiled, bash scale past
`--`) were answered in `a7db1578` and `c6b747ae`. The `UX-1635` gap: the guard is blind to the probe's argv and filename
terms (a `/bin/true "$@"` probe stays green), so its run decides on the environment term alone. Not filed here.

## Deviations

- `UX-1630` stays open. The linear route is a fork per long input (or a subshell streaming `printf` over IFS splits, which
  maps one character to one character and changes tab and newline); the owner is asked whether that price is worth paying.
- `UX-1635`'s guard gap above: the Acceptance Test does not reach the probe's argv and filename terms.
- `tests/quality_reference.json` adopted `tools/native_trace/pool_escapes.py` file_lines 959 -> 986 (`UX-1632`,
  `dev_sizes.py --adopt --force`).
- `dev_round_register.py --check` and two `test_a_run_is_priced.py` cases named round 192 before this close: it has a
  ledger row (`researcher`, architecture review 44) and no `round-192.md`. This round does not write that document.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, four rows for round 194, written with `dev_track_cost.py`'s row writer
(`append_row`). No transcript was found under the harness root (`dev_track_cost.py --list` named none), so the breaker and
verifier figures are the brief's, not measured here; cost cells read `unknown`, as rounds 186-188 did.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| session | opus | — | `UX-1631`, `UX-1632`, `UX-1635` (judgement shape, the session's own) | rows moved by their commits; holds answered | — |
| verifier | sonnet | high | `UX-1632`, `UX-1631`, `UX-1635` | HOLD 1632; PASS 1631, 1635 | unknown |
| breaker | opus | high | `UX-1632`, `UX-1631`, `UX-1635` | six findings; fixed except UX-1711 | unknown |
| closer | haiku | medium | round 194 close | rows, ledger, this document, register, history | unknown |
