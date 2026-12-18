# UX-1465: `--jobserver 0` and `-1` are run, and a bad `BST_TRACE_WRAPPER_CAP` makes a wrapper hold nothing

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-851 | **Blocks:** — | **Found by:** the jobserver scenario doc, round two, 2026-12-01 | **Serves:** `bga capture run --jobserver`, `bga snapshot --jobserver`, the token-holding wrappers | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_width_the_pool_cannot_honour_is_refused.py`

## Motivation

```text
$ bga capture run --jobserver=0  . out.json -- bst build x.bst   -> rc=1  (reached the bwrap lookup)
$ bga capture run --jobserver=-1 . out.json -- bst build x.bst   -> rc=1  (same)
$ bga capture run --jobserver=abc . out.json -- bst build x.bst  -> rc=2  (argparse)
```

`0` was resolved to `off` by `resolve_jobserver_ceiling` (UX-851's
merge fix), `-1` passed the tracer's `type=int`. In
`_common.sh`, `dd bs="$cap"` with `abc`, `0` or `-1` fails, and the
`|| :` swallows it: the wrapper holds no token at all. So does a cap too wide
for `dd` (`99999999999999999999`: "Value too large"), found by the blind verifier.

## Decomposition

Input classes: `0`, `-1`, `abc`, `2.5`, empty; `off`, `auto`, 1, N.
Caps: `abc`, `0`, `000`, `-1`, `2.5`, `1e3`, empty, `99999999999999999999`,
`9223372036854775808`, `1000000`, 2. Shells: dash, bash.

## Required Fix

`tools/bst_native_build_tracer.py`: `--jobserver`'s `type` is
`_jobserver_width`, a positive integer or an `ArgumentTypeError`.
`bga/cli.py`: `resolve_jobserver_ceiling('0')` no longer says `off`; it
passes through to the tracer's parser. `tools/bga_snapshot.py`:
`_jobserver_value` refuses `0` as it did a negative. `_common.sh`: the
cap is used only when it is a non-zero run of at most 6 numerals, else `nproc`.

## Out of Scope

A cap above the pool (it simply reads fewer); the rest of `_common.sh`.

## Acceptance Test

`0`, `-1`, `-3`, `2.5` and empty exit 2 naming `argument --jobserver`;
`off`, `auto`, 1 and 4 translate to the tracer's own vocabulary, parse
to a positive width and raise no usage error; the snapshot parser refuses `0`; ten bad
caps take `nproc` tokens under dash and bash, `2` takes 2.

## Outcome

## Outcome (round 180, 2026-12-01) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
$ python3 -m pytest -q tests/unit/test_a_width_the_pool_cannot_honour_is_refused.py   # sources stashed
16 failed, 11 passed
```

`0`, `-1`, `-3` ran on; the snapshot parser took `0`; every bad cap but
the empty one took 0 tokens in both shells.

### After

```text
$ python3 -m pytest -q tests/unit/test_a_width_the_pool_cannot_honour_is_refused.py tests/unit/test_the_snapshot_records_the_jobserver.py
51 passed, 2 skipped
```

### Mutations verified red and reverted (8)

| # | mutation | reddened |
|---|---|---|
| A1 | tracer type accepts 0 | 1 |
| A2 | tracer type accepts negatives | 3 |
| A3 | `resolve_jobserver_ceiling('0')` is `off` again | 1 |
| A4 | snapshot parser accepts 0 | 1 |
| A5 | cap's digits-only clause dropped | 8 |
| A6 | a zero cap kept | 4 |
| A7 | the tracer's type rejects widths under 5 (the accepted-width cases) | 5 |
| A8 | the cap's length bound dropped (`99999999999999999999`, `9223372036854775808`, `1000000` reach `dd`, which refuses them) | 6 (3 caps, 2 shells) |

### Deviation from the Required Fix

`--jobserver 0` meant `off` since UX-851's merge fix, and
`test_the_snapshot_records_the_jobserver.py` asserted it; the brief says
exit 2, so that assertion now reads `(None, None, None)`. `off` is the
spelling for no pool.
