# UX-1452: a token-holding wrapper trusts the fd numbers in its auth, so a closed fd fails the build and a reused one is overwritten

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-846 | **Blocks:** — | **Found by:** the jobserver corner-case inventory, 2026-11-30 (Ruslan's thread) | **Serves:** every jobserver capture with a token-holding wrapper | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_wrapper_refuses_an_auth_it_cannot_trust.py`

## Motivation

GNU make marks its jobserver fds close-on-exec for a recipe line
without `+`, and MAKEFLAGS still names them. `bga_hold` opened
`/dev/fd/$r` without asking what it was. Fake `ld.lld`, `-j4`:

```text
--- closed fd
ninja: 163: cannot create /dev/fd/7: Directory nonexistent
rc=2
--- regular file holding "hello world" on fd 7, cap 3
REAL ninja argv: -j 4
file now: + + + l o   w o r l d
```

make itself warns and runs at `-j1` on the first. The second is silent
corruption of whatever file reused that fd number. `abc` as the auth
failed the build the same way, and `fifo:/missing` created a regular
file at that path.

## Decomposition

Input classes: a closed fd pair; a non-numeric, single-number or
negative pair; an fd on a regular file; `fifo:` with a missing path, an
empty path, or a regular file; the `isolate` (ctest) and patched-ninja
openers; a real pipe pair and a real FIFO; two auths, the last a real
one. Journey: `bga capture run --jobserver auto` on a make element whose
recipe runs a wrapped linker on a line without `+`.

## Required Fix

One check, `bga_trusted`, before any opener: a `fifo:` path must be a
FIFO, a pair must be two numbers each naming a FIFO. Untrusted:
`bga_hold` holds nothing, warns on stderr, writes an `unavailable`
ledger row; `isolate` passes the auth through unopened; patched ninja
runs unwrapped.

## Out of Scope

`--jobserver-fds` from make < 4.2 for holders: no fixture carries one.

## Acceptance Test

Every untrusted class runs the tool at width 1 with exit 0 and one
`unavailable` row, creates nothing at the named path and leaves a
regular file byte-identical; a real pipe pair and FIFO still hold and
return their tokens; the last of two auths wins.

## Outcome

## Outcome (round 179, 2026-11-30) — 🟢 Done

**Premise:** held — a closed fd failed the build, a reused one was overwritten.

### The gap, measured

```text
$ git stash -- tools/native_trace/wrappers/_common.sh
$ python3 -m pytest -q tests/unit/test_a_wrapper_refuses_an_auth_it_cannot_trust.py
10 failed, 3 passed
```

Every untrusted class failed: exit 2 on a closed or non-numeric pair, a
regular file rewritten to `+++lo world`, a file created at a missing
`fifo:` path. The three passes are the trusted pipe pair, FIFO and
last-auth-wins cases, which held before.

### After

```text
$ python3 -m pytest -q tests/unit/test_a_wrapper_refuses_an_auth_it_cannot_trust.py
13 passed in 0.54s
$ python3 -m pytest -q <the eleven wrapper guards>
91 passed in 31.68s
```

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | the old `_common.sh` | 10 of 13 (12 of 15 with the mixed pairs) |
| A2 | `bga_trusted`'s pair arm reads `:` | 6 of 15: closed, one-number, regular file, isolate, both mixed pairs |
| A3 | its `fifo:` arm reads `:` | 3: missing, regular file, patched ninja |
| A4 | `isolate` opens the pair unchecked | 1 |
| A5 | patched ninja opens the fifo unchecked | 1 |
| A6 | the pair arm checks only one half, either one (both verifiers' hold) | 1 of 15, after the mixed-pair cases were added; 0 of 13 before |

A digits-only check on the pair was written first and dropped: no case
reddened without it, since `-p /dev/fd/abc` already fails.

**Verifier hold, answered.** Both verifiers found a check of one half of
the pair green: no case had one good half (A3 also read 3, not the 2
first written). Two cases now pair a live pipe end with a closed
fd, each way round; 15 pass.

### Owner review of `0ced0dea` (2026-12-01)

Held: two open but unrelated pipes passed as a pair. Fixed: `[ R -ef W ]` (same device and inode, a shell
builtin), so the same-fd case stays. Mutation: drop `-ef` - 1 of 16 red, `test_a_pair_of_two_unrelated_pipes_is_refused`.

### Deviation from the Required Fix

None.
