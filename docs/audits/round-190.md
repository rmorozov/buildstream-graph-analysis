# Round 190 - jobserver lane 5b: the make wrapper scan, UX-1551, 1559, 1560, 1562, 1563 closed; UX-1630..UX-1635 filed

Run on 2026-12-04 on `claude/project-thread-2j8251` (head `1a101a449`, main merged at `997f28a13`), lane 5b of the
parallel jobserver robustness round (lanes 1-5b are rounds 185-190; round 191 is lane 6). The gate (`make push-check`)
and the push are the session's; this document is written before them.

```text
closed        UX-1551 UX-1559 UX-1560 UX-1562 UX-1563 (five rows; moved by their tracks in closed/0012.md, not moved again)
filed         UX-1630 (bga_json and bga_chunk, the residual copy)  UX-1631 (wrapper sourcing under tool argv)
              UX-1632 (command-line MAKEFLAGS=-j8 width)           UX-1635 (ARG_MAX on the whole environment)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

Figures are each task's Outcome, measured on make 4.4.1 unless the row says otherwise.

- `UX-1562` (track A): `bga_make_scan` was quadratic in a word's length and in the argument count. Cluster at
  N=30000 letters: dash 6.227 s to 0.007 s, bash 68.740 s to 0.018 s. Args at N=32000: dash 19.801 s to 0.262 s, bash
  122.721 s to 2.693 s. `bga_json` at 30000 characters: dash 39.98 s to 0.344 s, bash 243.5 s to 3.858 s. Deviation:
  `bga_make_refs` takes the args, not a count; `bga_json` and `bga_chunk` keep a per-special copy and are `UX-1630`.
- `UX-1559` (track A): a `-j` width with leading whitespace was read by make but neither relayed by the wrapper nor
  read by `jobs_word`. Before: `-j\t4` and `--jobs= +08` read as unlimited or unrelayed; with the skip dropped, 8 parity
  rows and the ceiling test peak 8 under a pool of 4. After: 12 parity rows agree with make; 32000 args, best of 3,
  `-j8` dash 0.28 s, bash 2.56 s; `-j\v8` dash 0.54 s, bash 4.09 s. Deviation: none.
- `UX-1563` (track A): negative, abbreviated and empty `-j` spellings disagreed with make. `-j-4294967288` was read as
  `-4294967288` (now 8); `--what -j8` was read as a width (now kept as an option); `-j ''` read as unlimited (now refused
  as make refuses it, rc 2). Parity over 1712 spellings: 0 disagreements where the wrapper acts. Deviation: none.
- `UX-1560` (track B): the serial fallbacks dropped the pool's auth, so a nested `make -j8` under a pool of 4 peaked 8
  (`notoken` and `unread_fifo` shapes, make 4.4.1 and 4.2.1). After: 4.4.1 peak 4 on all three shapes; 9 failing tests
  became 27 passed. Deviation (the residual): a make before 4.4 under a FIFO pool with no token helper keeps `-j1` and
  says so. `sh` has no open of the FIFO that neither creates (`<>`) nor blocks (`<`); the verifier's `exec 9<>` clobbered
  fd 9 and grew MAKEFLAGS to rc 126 at 131050 characters. A pool with neither `/dev/fd` nor a helper is said, not decided.
- `UX-1551` (track B): the ninja auth append in `common.sh` passed execve's 131072-byte per-string limit, so wrapped
  ninja exited 126 where bare ninja ran. Plain 131001 characters: bare 0, wrapped 126 before; 0 after (130790, 131001,
  131061 all run). Past the limit the earlier auth words are dropped and ours appended; the drop is one step before the
  session's own: with no auth word after `--`, MAKEFLAGS goes as given (a make under ninja reads only the words before
  `--`). Residual: a 197-byte window where ARG_MAX on argv and environment together still gives 126: `UX-1635`.

## Mutation tables, summarised

Each row's table was run red and reverted. Counts are the mutations and the failing tests each one reddened.

| row | mutations | reddened, in brief |
|---|---|---|
| UX-1562 | 2 (per-letter walk; growing drops string) | 4 failed; 2 failed |
| UX-1559 | 3 (whitespace skip; per-word `printf` IFS; `bga_ifs_back` as bare assignment) | 10; 4; 2 |
| UX-1563 | 6 (negative wrap; long prefix; empty word; positive wrap; `-ge` bound; octal guard) | 8; 9; 7; 9; 1; 2 |
| UX-1560 | 9 (no-helper `-j1`; relay `-j1`; `reopen failed` trusted; FIFO not handed down; unchecked pool silent; `MAKE` not exported; verdict matched anywhere; note fatal on full stderr; pair written after `--`) | 8; 12; 13; 4; 1; 8; 1; 1; 3 |
| UX-1551 | 6 (unbounded append; no drop; drop with no auth word; as-given line silent; characters not bytes; note fatal on full stderr) | 4; 1; 1; 1; 1; 1 |

Total: 26 mutations, all red. Two verifier holds were answered by a mutation the verifier made, not by a re-read: the
`UX-1559` per-whitespace `IFS=$(printf ...)` fork (32.1 s at `-j\v8` x 8000 in bash) and the `UX-1563` positive
width past 2^32 that escaped the wrap.

## Filed

- `UX-1630`: `bga_json` and `bga_chunk` still copy the rest once per special character (residual at 30000 characters:
  dash 0.29-0.44 s, bash 1.66-3.86 s, from 243.5 s).
- `UX-1631`: a wrapper sources `_common.sh` under its tool's argv, and bash 5.2's `.` is quadratic in that count
  (1.0 s of bash's 2.69 s at 32000 args).
- `UX-1632`: a command-line `MAKEFLAGS=-j8` assignment carries a width make reads and the wrapper's scan does not (pre-existing).
- `UX-1635`: the ninja auth append bounds by MAX_STRLEN, not ARG_MAX; a 197-byte window remains (Low).

## Verifiers and breaker

| row | verdict |
|---|---|
| track B, opus verifier | HOLD `UX-1560`, PASS `UX-1551` |
| track B, blind haiku verifier | HOLD `UX-1560`, PASS `UX-1551` |
| track A, opus verifier | PASS `UX-1562`, HOLD `UX-1559`, `UX-1563` |
| track A, blind haiku verifier | HOLD `UX-1562` (json loop, sizes), PASS `UX-1559`, `UX-1563` |
| integrator (opus) | merged; fixed a `closed/0011` overflow |
| breaker (sonnet, one scoped pass) | no failures reproduced |

## Deviations

- `UX-1560`: the residual above, `make` before 4.4 under a FIFO pool with no helper runs `-j1` and says so. This is the
  Required Fix's FIFO route left open; the capture narrows FIFO to fd for such a make (`UX-874`).
- `UX-1562`: `bga_json` and `bga_chunk` stay `UX-1630`'s; POSIX sh has one linear prefix removal (a one-character IFS
  split), and their delimiters include tab and newline, which collapse under one.
- `UX-1551`: the drop is one step before the session's own rule (see above); the 197-byte window is `UX-1635`.
- `UX-1551`'s Outcome records a `dev_touching.py --base 096c0fd03` sweep (987 files) stopped at the 30-minute background
  limit with 4% unread. It is not a gate of this round; the session's gate is step 7.
- The five Outcome headers read "round 185", and the three filed rows' datelines the same. This document takes lane 5b
  as round 190, as the brief and round 191's lane list give it. The Outcomes were not edited: a task file is the record.
- Cost: the ledger's cost cell prints `—` for the implementers and for the verifier `UX-1562 1559 1563` (opus), and a
  dollar figure for the other rows. `dev_track_cost.py` priced them differently; the cells are as the tool printed them.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, nine rows for round 190 (round 190's `dev_track_cost.py --ledger` over the
subagent transcripts, appended). The two implementers each keep their review-fix sitting in the same transcript (one
transcript per agent; track B shows four rebuilds). Friction cells read `—` where the run's closing friction line was
not read by the closer.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| implementer | opus | high | `UX-1562`, `UX-1559`, `UX-1563` (track A, both sittings) | complete; holds answered; merged | — |
| implementer | opus | high | `UX-1560`, `UX-1551` (track B, both sittings) | complete; holds answered; merged | — |
| verifier | opus | high | track B: `UX-1560`, `UX-1551` | HOLD 1560, PASS 1551 | $4.44 |
| verifier | haiku | high, blind | track B: `UX-1560`, `UX-1551` | HOLD 1560, PASS 1551 | $0.54 |
| verifier | opus | high | track A: `UX-1562`, `UX-1559`, `UX-1563` | PASS 1562, HOLD 1559 1563 | — |
| verifier | haiku | high, blind | track A: `UX-1562`, `UX-1559`, `UX-1563` | HOLD 1562, PASS 1559 1563 | $0.68 |
| integrator | opus | high | all five | merged; closed/0011 overflow fixed | $2.93 |
| breaker | sonnet | medium | all five, one scoped pass | no failures reproduced | $0.36 |
| closer | haiku | medium | round 190 close | rows, ledger, this document | see its ledger row |
