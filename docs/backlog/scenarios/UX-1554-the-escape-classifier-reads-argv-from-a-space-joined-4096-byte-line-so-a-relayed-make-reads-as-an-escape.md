# UX-1554: the escape classifier reads argv from a space-joined 4096-byte line, so a relayed make reads as an escape

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1542`, `UX-1543` | **Found by:** the round-184 breaker pass 3 (F1, F2) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_relayed_make_is_no_escape_whatever_its_argv_holds.py`, `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`

## Motivation

The hook joins argv with spaces into a 4096-byte buffer (`hook.c:691-703`); `program_argv` splits it on whitespace.
The wrapper reads the real argv, so the two disagree (round-184 scratchpad, `breaker3-184.md`, `rec3.py`):

```text
make NINJAFLAGS='-v -j8' -f Inner.mk (no -j, in the relay)   escape, width 8, width_used 8; 4 tools at once
$(MAKE) V0=<60 x> .. V69=<60 x> -j4 (relayed)                 escape, width None; foreign auth = the relay's pipe
```

Both are false escapes. Older than round 184's scanner port.

## Decomposition

surfaces: `tools/native_trace/hook.c` START line; `program_argv` in `tools/native_trace/pool_escapes.py`
guards: neither case is named an escape
gap: argv framing and length in the START line
track: judgement, systems

## Required Fix

Frame argv so a word keeps its spaces, and mark a truncated line; a truncated make argv reads its width as unknown,
and a process on the relay's own pipe is never an escape.

## Out of Scope

Forms set only through `MAKEFLAGS` (`UX-1542` reports them).

## Acceptance Test

Both inputs above: no escape, peak <= min(N, P). Mutations: split on whitespace (red); drop the truncation mark (red).

## Outcome (round 185, 2026-12-03) — 🟢 Done

**Premise:** held — both breaker inputs read as escapes at `012d45b36`.

### The gap, measured

`python3 tests/argv_measure.py repro FLAGS` (`BGA_TREE=<012d45b36 export>`): fd pool of 3 tokens (P = 4), make 4.4.1
behind the wrapper and relay, `make -j8` whose recipe runs `$(MAKE) FLAGS -f Inner.mk` over 12 one-slot tools.

```text
NINJAFLAGS='-v -j8'        ESCAPE 'make NINJAFLAGS=-v -j8 -f Inner.mk' width 8 source argv   tools at once 4
V0..V69=<60 x> -j4 (4 KB)  ESCAPE '/bin/sh .../wrappers/make V0..' width None foreign ['7,8']   tools at once 3
V0..V139 -j2 (9 KB)        ESCAPE '/bin/sh .../wrappers/make V0..' width None foreign ['7,8']   tools at once 2
```

### The close, measured

The hook streams `/proc/self/cmdline` through 256 bytes into its one 8 KB line: words joined by one space, a byte
that is whitespace, a control or `\` written `\xHH`, `argv=whole|cut|unread` before `cmd=`. A cut never splits an
escape; an open that fails says `unread`. Both tracer parsers read `argv=` (the record's `cmd` decoded, the page
unchanged); `pool_escapes` reads framed words and names the reading in each escape row (`argv`, and the finding
line); a cut or unread argv's width is unknown, a cut wrapper with a new pipe below it is a relay, a make on a
relay's pipe no escape by its words; the anonymizer classifies a framed word's pieces as an unframed line's.

```text
same three inputs                   escapes 0   tools at once 4, 4, 2  (<= min(N, 4))
argv_measure.py stack               smallest thread stack 25344 (012d45b36), 31488 (d7a2c4107), 21504 now
ulimit -n 32, descriptors full      END argv=whole cmd= (d7a2c4107)  ->  argv=unread cmd=
$ python3 -m pytest -n 1 -q <the two guard files>     111 passed in 422.78s
$ python3 -m pytest -n 1 -q <dev_touching.py --base 012d45b36: 341 files, 12 chunks, less the two>
7523 passed, 108 skipped, 0 failed
```

### Mutations verified red and reverted (11; `python3 tests/argv_measure.py mutate`, the guard at `-n 1`)

```text
hook-joins-on-space (3 failed)   reader-splits-on-whitespace (3 failed)   no-cut-mark (3 failed)
escape-split-at-cut (2 failed)   unread-is-whole (1 failed)   stack-buffer-back (1 failed)   cut-width-read (1 failed)
relay-pipe-argv-escapes (2 failed)   cut-wrapper-not-a-relay (1 failed)   anonymizer-ignores-framing (1 failed)
relay-widens (4 failed: the 9 KB case's `tools <= min(2, 4)` alone, 4; the fd cases on make's `write jobserver`)
```

`hook-joins-on-space` leaves the spaced relayed case green (`relay-pipe-argv-escapes`' rule covers it): the `off`
case, no relay, holds it. `escape-split-at-cut` was green on one 3000-space argv (its escapes fell on the cut);
four alignments of space and `\` hold it.

### Codex on #365 (UX-1543's Outcome is at its 80 lines)

A zero-padded or signed width left the pool; one past `bga-token relay`'s 999999 failed the build. `bga_make_scan`
and `jobs_word` drop a sign and leading zeros (`-j04`, `-j 04`, `--jobs=04`, `-kj04`, `-j+4` read 4; `-j00` stays
make's, exit 2); past 999999 the wrapper leaves `-jN` to make (4.4.1 wraps it mod 2^32) and says so.

```text
python3 tests/argv_measure.py pad SPELLING (FIFO pool of 4, 8 tools, adaptive)
012d45b36  -j8 peak 4 relay rows 6 | -j08 peak 8 rows 0 reset
d7a2c4107  -j+8 peak 8 rows 0 reset | -j4294967297 rc 2 (relay: usage)
now        -j8 -j08 -j+8 peak 4 rows 6 | -j4294967297 rc 0 peak 1 rows 0 reset, "past the relay's 999999"
```

Guard, `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`: `zero_padded` (5),
`zero_width_is_left_to_make`, `width_past_the_relay`, 14 spellings in the parity sweep. Mutations: the wrapper's
zeros (11 failed of 29) and the port's (7 of 24) at `bde2cad0a`, the wrapper's sign (4 of 37), the port's sign (3 of 30), a
relay past 999999 (1 of 1).

### Breaker on the Codex answers

A 8176-8190 B head wrote `argv=whole cmd=` over unwritten stack (`frame_argv` gets the room left, `cut` at none):
breaker `long.py`, `'e'*8100`: START 8190 B with a NUL, now 8189 B `argv=cut`. `-j8<NL>` (make: rc 2) read as 8 (`\Z`).
The wrapper's zero strip and first letter were quadratic: `-j<131000 0s>8` in dash 54.0 s, now 0.022 s (bash 0.133).
Mutations red: `head + 16` (1 of 1), `$` (6 of 6), per-zero loop (4 of 4, 60.6 s), `%` letter (3 of 4), no `shift` (4 of 4).

### Deviation from the Required Fix

Beyond the Decomposition: the tracer's two parsers (`argv=`, one branch less in the fast one, its stale C901
baseline row dropped), `bga/findings.py` (the reading in the finding line), `bga/anonymize.py` (framed argv),
the `make` wrapper and `jobs_word` (Codex's `-j04`, folded here), `tests/argv_measure.py`, and the CHANGELOG,
protocol and CLI pages (older `bga` reads a framed line's `cmd` as empty). The spine's `cmd=` stays space-joined
(read `unframed`; the classifier reads hook records only); a head past 8 KB still writes no `cmd=`, as before.
