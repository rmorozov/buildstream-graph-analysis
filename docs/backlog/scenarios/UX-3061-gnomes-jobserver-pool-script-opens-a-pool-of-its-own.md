# UX-3061: `jobserver_pool.py` opens a pool of its own inside every GNOME sandbox

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-3060 | **Found by:** the build-system review, round 275, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_ninja_pool_script_joins_our_pool.py`

## Motivation

gnome-build-meta (1645d61) runs 203 meson and 23 cmake elements through ninja's `misc/jobserver_pool.py`, which makes a
FIFO and replaces `MAKEFLAGS` with its own auth. Measured on 4 cores with a pool of 2 (`make -j2`), 12 jobs:

```text
jobserver_pool.py -j4 ninja     peak 4      its own pool of 4, ours unread
jobserver_pool.py ninja         peak 4      cmake's form once `-j4` is emptied: as many slots as cores
jobserver_pool.py -j0 ninja     peak 2      0 turns its pool off, and ours passes through
```

## Decomposition

surfaces: `tools/jobserver/client/wrappers/`, the two registries that name a wrapper, `docs/guides/wrapper-contract.md`
inputs: `-jN`, `-j N`, `--jobs[=]N`, `--fifo[=]P`, `--pipe`, `--no-check`; `-j0`, `-j1`, `--help*`, no command, an unknown
option; a fifo auth, an fd pair, a dead auth, none
journey: turn the jobserver on for a GNOME build
gap: a second pool per sandbox
track: judgement

## Decision

`Route:` a wrapper named `jobserver_pool.py`. Under an auth `bga_trusted` accepts it reads the script's options up to the
command and execs the command, `MAKEFLAGS` untouched: no pool is made, so none is checked. Anything else (`-j0`, `-j1`, a
count below the element's `JOBS`, a help word, no command, an option it does not know, an auth it cannot trust, none) execs the real script with every
argument as given. It holds no token: the command below is a client, or a wrapped tool.
`Rejected:` passing `-j0` to the script: python and a process stay for nothing, and `subprocess.run` closes an fd pair, so
only a `fifo:` auth would survive. Rewriting the project's variables: they enter the cache key.
`Files:` `tools/jobserver/client/wrappers/jobserver_pool.py`, `_common.sh`, `bga/disclosure.py`,
`docs/guides/wrapper-contract.md`, `tests/unit/test_the_ninja_pool_script_joins_our_pool.py`
`Guard:` the peak of twelve jobs under the script, with a pool of 2; the argv the command and the real script receive, per input
`Mutation:` exec the real script always; take `-j1` as a width; drop the trust check
`Class:` product
`Invariant:` tokens in the pool after the command equal tokens before; the command's argv (a `make` gains its `-jN`), stdin and exit code are what the
script would have given it
`Proof:` the BuildStream build of UX-3060 reads one pool: peak within it, no `own pool` escape for the element.

## Attacks

- High: a recipe's own cap (`-j2` for memory) was widened to the pool: 2 became 8. Fixed where the element composes `JOBS`: a
  count below it runs the script. With no `JOBS` a count is read as a width, as the ninja wrapper reads `ninja -j2`.
- High (code): cmake's `JOBS: -j8` arrives emptied and read as no width, so `-j2` widened to 8. Fixed: set but empty, any
  count is a cap. A `JOBS` with a blank or a newline around it is read as its number.
- Medium (code): `command -v jobserver_pool.py` finds the wrapper where no script exists, then rc 127. Fixed under an auth we
  trust: the command needs no script. Without one it is `mold`'s case too, and stays.
- Medium (joint, steward): a make under the script that a signal ends kept our tokens, 0 of 3 left, where the script had lost its
  own. Fixed: `make` gets the call's count, or `JOBS`, as its `-jN`, so its wrapper relays. With neither it is a plain `make`,
  which loses them on main too: `UX-3066`.
- Low (code): `--pipe --fifo=x`, which the script refuses, runs the command. Accepted.
- Medium: the script under itself in one pid read as a re-entry, rc 127. Fixed: the marker goes before the command.
- Medium: under an fd pair, a command that closes fds, or an absolute ninja 1.13, loses the pool the script's FIFO gave it.
  Accepted: `auto` hands a pair only to a sandbox make below 4.4 with no ninja; the rest is a forced `fd`.
- Low: a command killed by a signal, or missing, ends with the shell's status and not python's. The invariant says exit code.
- Low: a live auth before a dead one, and a recipe line without `+` under make 4.3's pair, run the script. Accepted.

## Required Fix

The Decision's route.

## Out of Scope

`python3 path/to/jobserver_pool.py`, a call no `PATH` wrapper sees. A literal width with
no `JOBS` composed is widened to the pool.

## Acceptance Test

With a pool of 2, `jobserver_pool.py -j4 <client>` peaks at 2 and returns every token; without an auth the real script runs
with its own arguments. Each mutation reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held: the script peaked at 4 on a pool of 2 (Motivation).

### After

Under the wrapper, `jobserver_pool.py -j8 ninja` on a pool of 2 peaks at 2 and returns every token
(`test_one_pool_holds_and_every_token_returns`). In the BuildStream build of `UX-3060` the five elements share one pool: 7 cc1
at once against 16 with the jobserver off, rc 0.

### Mutations verified red and reverted (9)

| # | mutation | reddened |
|---|---|---|
| M1 | always run the script | `test_the_command_runs_in_the_scripts_place` |
| M2 | take `-j1` as a width | `test_the_script_itself_runs` |
| M3 | drop the trust check | `test_without_a_pool_to_join_the_script_makes_its_own` |
| M4 | drop the count against `JOBS` | `test_a_count_below_the_elements_jobs_is_the_recipes_cap` |
| M5 | keep the marker over the command | `test_the_script_under_itself_is_no_reentry` |
| M6 | an emptied `JOBS` read as no width | `test_a_count_below_the_elements_jobs_is_the_recipes_cap` |
| M7 | a blank beside `JOBS` not read past | `test_a_count_below_the_elements_jobs_is_the_recipes_cap` |
| M8 | a missing script is always 127 | `test_a_sandbox_without_the_script_runs_the_command` |
| M9 | `make` gets no width | `test_an_interrupted_make_leaves_the_pool_whole` |

### Deviation from the Required Fix

A count where `JOBS` arrives empty runs the script, which keeps the recipe's cap and opens the script's own pool, as before.
