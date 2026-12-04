# UX-1557: the relay prints st_ino as unsigned long, so a 64-bit inode is cut on 32-bit targets

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1543` | **Found by:** the round-184 `UX-1517` breaker fix's `long` sweep of `token.c` | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_held_off_client_reads_back_its_wait.py`

## Motivation

`tools/native_trace/token.c` prints the relay pipe's `st_ino` as `(unsigned long)` (lines 641 and 734 at the
`UX-1517` merge). On i686 and armv7l, prebuilt targets, `unsigned long` is 32 bits, so a 64-bit inode is cut and
the relay's `subpool` `dev:ino` can disagree with the hook's, reading the relay as a pool escape. Read from the
code, not reproduced.

## Decomposition

surfaces: the two `st_ino` prints in `token.c`; the hook's `dev:ino` print
guards: the LONG32 model guard in `tests/unit/test_a_held_off_client_reads_back_its_wait.py`
gap: inode width on 32-bit targets
track: judgement

## Required Fix

Print `dev` and `ino` as 64-bit everywhere they are compared, in `token.c` and `hook.c` alike.

## Out of Scope

Other 32-bit `long` uses outside identity and time.

## Acceptance Test

Under the LONG32 model an inode above 2^32 prints whole and matches the hook's. Mutation: the `unsigned long` cast
(red).

## Decision

The session, lane 4, 2026-12-04.

```text
Route:     token.c's relay `subpool` (~641) and `check`'s `fifo` line (~734), and hook.c's `jsauth` (~668), print
           dev and ino as `(uint64_t)` with `PRIu64`; token.c's serial fallback (~632-638) untouched (lane 5b)
Rejected:  `(unsigned long long)` with `%llu` (the session's first spelling): the LONG32 model's `#define long int`
           makes it `unsigned int int`, "two or more data types in declaration specifiers"; `uint64_t`/`PRIu64`
           is the same width on every target and token.c's existing `int64_t`/`PRId64` idiom
Files:     tools/jobserver/client/token.c, tools/native_trace/hook.c (+ <inttypes.h>),
           tests/unit/test_a_held_off_client_reads_back_its_wait.py
Mutation:  an `(unsigned long)` print restored at any of the three sites
```

## Outcome (round 186, 2026-12-04)

**Premise:** held — under the LONG32 model a relay's `subpool` and the hook's `jsauth` lose the inode's high word.

### The gap, measured

The guard below, with each site's print at `096c0fd03` (`"%lu:%lu", (unsigned long)…`): token.c built
`LONG32 + PRINTF32 + HIGH_INO`, hook.c built with its own headers, `#define long int`, `PRINTF32`, `HIGH_INO`.

```text
relay subpool   (['15:4295668707'], '15:701411')              hook whole, relay cut: no match
check fifo      'fifo\t65024:1033061' where 65024:4296000357 is the inode
hook jsauth     ('fifo:…/vault', '65024:1032661') where 65024:4295999957 is the inode
```

`PRINTF32` is the model's `printf` side: without it a `(unsigned long)` (32-bit under `#define long int`) still
reached x86_64's `%lu` as a whole register, and the hook's and the relay's sites stayed green under the mutation
(the hook printed `65024:4295991347`, whole). It reads `%ld` as an `int` and the 64-bit macros as `ll`, as i686 does.

### After

```text
$ python3 -m pytest -q tests/unit/test_a_held_off_client_reads_back_its_wait.py -k 64_bit_inode
1 passed, 24 deselected in 0.75s
$ python3 -m pytest -n 2 -q tests/unit/test_a_held_off_client_reads_back_its_wait.py \
    tests/unit/test_the_hook_builds_clean_and_sanitized.py
28 passed in 4.98s
$ python3 -m pytest -n 2 -q <dev_touching.py --base 073c2bf82 --list: 63 files>
3486 passed, 30 skipped in 430.62s
```

`check` prints the vault's `dev:ino` with `st_ino` 2**32 up, the hook's fifo `jsauth` the same, and the relayed
`/bin/true`'s `jsauth` equals the relay's `subpool` row with an inode >= 2**32. The other dev/ino prints: none in
either file (token.c:181 compares structs). The Python side (`pool_escapes.split_auth`, `relay_subpools`) parses
both decimals to `int` and compares `(dev, ino)` tuples, so width is not text.

### Verifier hold (opus, haiku), answered

C7, `(unsigned long)st.st_dev` in hook.c's `PRIu64` slot, stayed green: the test's `st_dev` is under 2**32. The
format guard's model (`INT64_LL`) now makes `uint64_t` `unsigned long long` and `PRIu64` `"llu"`, as i686 does,
and checks hook.c beside token.c (`-Werror=format`, each with its own headers first): a mismatched cast is red.

### Mutations verified red and reverted (9; scratchpad `matrix.py`, `-k "int64_is_long_long or 64_bit_inode"`)

| # | mutation | reddened |
|---|---|---|
| C1 | token.c subpool back to `"%lu:%lu", (unsigned long)…` | `64_bit_inode` (relay vs hook), 1 |
| C2 | token.c `check` back to `"fifo\t%lu:%lu…", (unsigned long)…` | `64_bit_inode` (`fifo\t…`), 1 |
| C3 | hook.c `jsauth` back to `"@%lu:%lu", (unsigned long)…` | `64_bit_inode` (fifo `jsauth`), 1 |
| C4 | hook.c `(uint64_t)st.st_ino` → `(unsigned long)` only | `64_bit_inode`, `int64…[hook]`, 2 |
| C5 | token.c subpool `(uint64_t)ps.st_ino` → `(unsigned long)` only | `64_bit_inode`, `int64…[token]`, 2 |
| C6 | token.c `check` `(uint64_t)id.st_ino` → `(unsigned long)` only | `64_bit_inode`, `int64…[token]`, 2 |
| C7 | hook.c `(uint64_t)st.st_dev` → `(unsigned long)` only | `int64…[hook]`, 1 |
| C8 | token.c subpool `(uint64_t)ps.st_dev` → `(unsigned long)` only | `int64…[token]`, 1 |
| C9 | token.c `check` `(uint64_t)id.st_dev` → `(unsigned long)` only | `int64…[token]`, 1 |

Each reverted: 3 passed. Without `PRINTF32`, C4 and C5 stayed green in `64_bit_inode` alone (above).

### Deviation from the Required Fix

`PRIu64`/`uint64_t` in place of the session's `%llu`/`unsigned long long`, for the reason in the Decision.
