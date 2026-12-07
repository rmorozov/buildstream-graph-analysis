# UX-1551: the ninja auth append in common.sh pushes MAKEFLAGS past the exec limit, so wrapped ninja exits 126 where bare ninja runs

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1513` | **Found by:** the round-184 `UX-1513` track (sonnet verifier, PASS, with this note) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_wrapped_ninja_runs_where_bare_ninja_runs_at_the_exec_limit.py`

## Motivation

`UX-1513`'s ninja append puts the auth last in `MAKEFLAGS`, so a long `MAKEFLAGS` runs past the exec limit. The repro
(`big.py` in the round-184 scratchpad, run from the repository root) varies the length and runs bare and wrapped ninja:

```text
130790 chars   bare 0      wrapped 0
131001 chars   bare 0      wrapped 126   exec: ninja: Argument list too long
```

Wrapped ninja exits 126 where bare ninja runs.

## Decomposition

surfaces: the ninja auth append in `_common.sh`
guards: a wrapped ninja at 131,001 characters of `MAKEFLAGS` exits 0
gap: the append has no length bound
track: judgement

## Required Fix

Bound the appended auth so `MAKEFLAGS` stays under the exec limit, or pass ninja's auth another way than `MAKEFLAGS`.

## Out of Scope

Ninja's own argument parsing; make, which reads the auth from `MAKEFLAGS` before the append.

## Acceptance Test

`big.py` at 131,001 characters exits 0 wrapped, as bare does. Mutation: restore the unbounded append, and wrapped exits 126
(red).

## Outcome (round 190, 2026-12-04) — 🟢 Done

**Premise:** held — at 131,001 characters bare ninja ran and wrapped ninja exited 126.

### The gap, measured

`big.py` rebuilt (scratchpad): a FIFO pool, `MAKEFLAGS='-j4 --jobserver-auth=fifo:F -- V=xxx…'` padded to N
bytes (`fake`: the variable holds `x\ --jobserver-auth=fifo:/gone`), the pinned ninja 1.13 bare and through the
wrappers (`jobserver_peak.client("ninja")`, as `test_ninja_1_13_joins_the_pool_on_both_auth_styles.py` finds it).

```text
$ python3 big.py . <scratch> 130790,131001,131061 plain ; ... 131001 fake      # at 38b6851fb
plain 130790 chars   bare 0    wrapped 0
plain 131001 chars   bare 0    wrapped 126 <tree>/tools/jobserver/client/wrappers/ninja: 582: exec: <tmp>/real
plain 131061 chars   bare 0    wrapped 126
fake 131001 chars    bare 0    wrapped 126
$ python3 -m pytest -n 2 -q tests/unit/test_a_wrapped_ninja_runs_where_bare_ninja_runs_at_the_exec_limit.py
4 failed in 1.76s
```

131061 is the largest value bare ninja can take: execve's MAX_ARG_STRLEN is 131072 bytes, `MAKEFLAGS=` and the NUL
included. The append adds ` --jobserver-auth=fifo:<path>` past it.

### The close, measured

```text
$ python3 big.py ... 130790,131001,131061 plain ; ... 131001,131061 fake ; ... 131061 fds
plain 130790 / 131001 / 131061 chars   bare 0   wrapped 0
fake  131001 / 131061 chars            bare 0   wrapped 0
fds   131061 chars   bare 0   wrapped 0 bga: ninja: MAKEFLAGS and our auth pass execve's 131072-byte string limit: ...
$ python3 -m pytest -n 2 -q tests/unit/test_a_wrapped_ninja_runs_where_bare_ninja_runs_at_the_exec_limit.py
4 passed in 3.62s
```

`bga_ninja_auth` counts bytes (`LC_ALL=C` in a subshell: bash in a UTF-8 locale counts characters). Under the limit
the append is as before. Past it: when no word after `--` holds an auth, MAKEFLAGS goes as given (ninja's last auth
is already the trusted one); when one does, the auth words before `--` are dropped and ours appended (same length
for an `auth` spelling); still past it (an `fds` spelling is a byte shorter than ours), MAKEFLAGS as given and a
line on stderr. Bare ninja with the variable's auth last peaks at 6 on 4 cores; wrapped at 131,001 peaks at 4.

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| U1 | the unbounded append back | all 4 (exit 126) |
| U2 | no drop: the earlier auth words kept | `variables_auth_word_drops...` 1 (MAKEFLAGS seen) |
| U3 | the drop taken with no auth word in a variable | `runs_at_131001_characters` 1 (MAKEFLAGS seen) |
| U4 | the as-given line not said | `past_the_limit_after_the_drop` 1 |
| U5 | characters counted, not bytes | `bash_in_a_utf8_locale_counts_bytes` 1 (exit 126) |
| U6 | the note fatal on a full stderr (review) | `note_to_a_full_stderr_is_not_fatal` 1 (exit 1) |

U2 reddens on the MAKEFLAGS the edge saw before the peak clause; that clause discriminates on its own (bare with
the variable's auth last: peak 6, `barepeak.py`).

Review (verifier PASS, two residuals): the past-limit note on a full stderr killed the `set -eu` wrapper (bare 0,
wrapped 1); it is `|| :` now, 5 passed. ARG_MAX on argv and environment together leaves a 197-byte window where
wrapped exits 126 (pre-existing): filed `UX-1635`, Low.

### Deviation from the Required Fix

One step before the session's drop: with no auth word after `--` MAKEFLAGS goes as given, since a make under ninja
reads only the words before `--` and, the auth dropped, mints a pool of its own (`dropmake.py`, make 4.4.1):

```text
as given 0 ['-j4', '--jobserver-auth=fifo:<tmp>/f', ...]
dropped  0 ['-j4', '--jobserver-auth=fifo:/tmp/GMfifo11553', ...]
```

So the drop still costs that make its pool when a variable holds an auth word; ninja's own width is held.

```text
make lint   clean
dev_touching.py --base 096c0fd03: 987 files (the whole suite, tests/conftest.py touched), -n 2: 0 F/E at 96%, then
stopped at the 30-minute background limit; the remaining 4% not read
```
