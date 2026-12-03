# UX-1554: the escape classifier reads argv from a space-joined 4096-byte line, so a relayed make reads as an escape

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1542`, `UX-1543` | **Found by:** the round-184 breaker pass 3 (F1, F2) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_relayed_make_is_no_escape_whatever_its_argv_holds.py`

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

`python3 rec3.py <dir> "nested:<flags>"` (the breaker's, repointed at this tree): make 4.4.1 behind the wrapper and
relay, fd pool of 3 tokens (P = 4), `make -j8` whose recipe runs `$(MAKE) <flags> -f Inner.mk` over 12 tools.

```text
nested:'NINJAFLAGS=-v -j8'    ESCAPE cmd 'make NINJAFLAGS=-v -j8 -f Inner.mk' width 8 width_used 8 source argv
nested:V0=<60 x>..V69 -j4     ESCAPE cmd '/bin/sh .../wrappers/make V0=... V4=xxx' (cut at 4095) width None
```

### The close, measured

The hook writes `argv=whole|cut` before `cmd=`; `frame_argv` joins words with one space and writes a byte that
is whitespace, a control or `\` as `\xHH`. `/proc/self/cmdline` past 4096 bytes, or a head too long for the 8 KB
line, says `cut` (never mid-escape). Both tracer parsers read `argv=`; the record's `cmd` is shown decoded, so the
page reads as before. `pool_escapes` splits a framed `cmd=` on ' ', an unframed one on whitespace, and names the
reading in each escape row (`argv`: `whole`/`cut`/`unframed`, and the finding line). A cut argv's width is
unknown; a cut wrapper with a new pipe below it is a relay; a make on a relay's pipe is no escape by its words.

```text
nested:'NINJAFLAGS=-v -j8'    escapes {}   tools at once 4 <= min(8, 4)
nested:V0=<60 x>..V69 -j4     escapes {}   tools at once 4 <= min(4, 4)
$ python3 -m pytest -n 1 -q tests/unit/test_a_relayed_make_is_no_escape_whatever_its_argv_holds.py
8 passed in 33.08s
$ python3 -m pytest -n 1 -q <tools/dev_touching.py --base 012d45b36 --list: 248 of 981 files, 11 chunks>
6317 passed, 106 skipped, 0 failed   # the UX-1543 file's 90 alone (361 s)
```

### Mutations verified red and reverted (6; each from a copy, the guard file at `-n 1`)

| # | mutation | reddened |
|---|---|---|
| A1 | the hook joins on space (space not escaped) | the round trip, the no-relay `off` make: 2 failed, 6 passed |
| A2 | the reader splits a framed `cmd=` on whitespace, undecoded | the same two: 2 failed, 6 passed |
| A3 | drop the truncation mark (`whole` always) | both cut round trips, the 4 KB relay: 3 failed, 5 passed |
| A4 | a cut argv's width read | the cut make: 1 failed, 7 passed |
| A5 | a make on a relay's pipe named by its words | the unframed relayed make, the synthetic: 2 failed, 6 passed |
| A6 | a cut wrapper argv is no relay | the 4 KB relay: 1 failed, 7 passed |

A1 alone leaves the spaced relayed case green: A5's rule covers it, so the `off` case (no relay) holds A1.

### Codex on #365 (UX-1543's Outcome is at its 80 lines)

`-j04` matched `0*` and left the pool. `bga_make_scan` and `jobs_word` now drop a decimal width's leading zeros
(`-j04`, `-j 04`, `--jobs=04`, `-kj04` read 4; `-j00` reads 0 and stays make's, exit 2); `bde2cad0a`.

```text
python3 repA.py (pool of 4, 8 tools, adaptive and ceiling alike)
before  -j8 peak 4 relay rows 6 | -j08, -j 08, --jobs=08, -kj08  peak 8 relay rows 0, "resetting jobserver mode"
after   all five                 peak 4 relay rows 6
```

Guard: `test_a_zero_padded_width_is_relayed_like_its_number` (4), `test_a_zero_width_is_left_to_make`, 8 spellings
in the parity sweep of `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` (90 passed, 361 s).
Mutations: drop the wrapper's normalization (`-k 'zero or spelling'`: 11 failed, 18 passed); drop `jobs_word`'s
(`-k spelling`: 7 failed, 17 passed).

### Deviation from the Required Fix

None. The spine's `cmd=` stays space-joined (read `unframed`; the escape classifier reads hook records only).
