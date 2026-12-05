# UX-1712: bash 5.2 reads past an invalid UTF-8 string in a wrapper's pattern match

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** UX-1630's differential run, round 198 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Under bash 5.2.21 in a UTF-8 locale, `${x%%pattern*}` on a string holding an invalid UTF-8 byte returns heap bytes
that are not in the string; in the C locale it returns the right prefix. The wrappers (`_common.sh`) run such
matches on the environment (`bga_json` on `BST_TRACE_ELEMENT`) and on @file lines, so the ledger row or a token can
carry memory that is not the input.

```text
bash -c 'x=$1; y=${x%%\\*}; printf %s "$y"' z $'\xc3\\\r', five runs each
LC_ALL=C.UTF-8   b'\x91\x8fuW\x05'  b'\t\xe5\xc4c\x05'  ... five different    LC_ALL=C   b'\xc3' five times
```

## Decomposition

surfaces: every `${x%%...}` and `${x#...}` in `tools/jobserver/client/wrappers/_common.sh` under bash
guards: none yet
gap: no test feeds a wrapper invalid UTF-8 under a UTF-8 locale
track: judgement — the wrapper's own scans under `LC_ALL=C`, restored before it execs the tool

## Required Fix

A wrapper's scans read bytes, whatever the locale, and the tool it execs keeps the locale it was given.

## Out of Scope

dash, which reads bytes.

## Acceptance Test

`bga_json` and `bga_rsp` on `\xc3\\\r` under bash with `LC_ALL=C.UTF-8`, ten runs: one output, the C locale's.
Mutation: the `LC_ALL=C` dropped (red).

## Outcome

## Outcome (round 203, 2026-12-05) — 🟢 Done

**Premise:** held - bash 5.2.21 under `LC_ALL=C.UTF-8` returns heap bytes from `bga_json` on `\xc3\\\r`.

### The gap, measured

```text
LC_ALL=C.UTF-8 bash j.sh <main's _common.sh> $'\xc3\\\r'   (bga_json, then printf %s "$bga_s" | od), four runs
 b0 6d ea 46 3f 56 | 3f 20 3f 70 da 55 | 28 20 3b f0 a8 55 | 59 f2 3f 94 28 56
```

Four runs, four different outputs, none of them the input escaped.

### After

```text
the same, this tree: c3 5c 5c 3f four times (the C locale's)
test_a_wrappers_scans_read_bytes_whatever_the_locale.py: 13 passed (json and rsp, 10 runs each, dash and bash;
make and ld.lld wrappers exec a tool that prints LC_ALL: C.UTF-8 when given, unset when not)
```

`_common.sh` sets `LC_ALL=C` when sourced, keeping whether and how it was set; `bga_exec` restores it (or unsets
it) and execs. Every `exec` of a tool became `bga_exec`; the guard reads the file for any other.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | `LC_ALL=C` at source time dropped | 2 (json and rsp under bash; dash reads bytes) |
| A2 | `bga_exec`'s restore dropped | 2 (`set` under make and ld.lld) |
| A3 | `bga_launch`'s `bga_exec` back to a bare `exec` | 1 (`test_every_exec_of_a_tool_gives_the_locale_back`) |

### The steward's breaker on the catch-up (7e737b80)

bash as `sh` with an uninstalled `LC_ALL` warned a second time at `bga_exec`'s restore (2 lines; 1 before): the
restore is `{ LC_ALL=$bga_lc; } 2>/dev/null`. `test_an_uninstalled_locale_is_given_back_with_no_second_warning`
reddens with it undone.

### Deviation from the Required Fix

None.

```text
make test-touching (63 files, the four rows' tree): 3861 passed, 8 failed, 4 skipped in 366.50s - the 8 were
test_a_linkers_width_is_its_last_word.py reading `bga_t_N` (UX-1713), 143 passed once it reads the store
```
