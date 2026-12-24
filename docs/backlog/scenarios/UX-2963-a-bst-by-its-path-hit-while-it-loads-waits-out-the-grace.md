# UX-2963: a `bst` by its path, hit while it loads, waits out the grace

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 269's breaker, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Medium:** `tools/bst_run_wrapped.py` · signal

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

`bga capture run ... -- a.sh &`, where `a.sh` runs `/path/bst build`: no shim records that `bst`, and it starts with SIGINT ignored until
it sets its own handler. A stop in its first 0.3 s sends a SIGINT nobody hears, and nothing tells it again: 12.3 s of a 12 s grace (real
BuildStream 2.8.2, `&` in the script, 0 to 0.2 s after `bst` appears; main the same). The default grace is 300 s; a second Ctrl-C ends it.
Inside another capture the outer one waits as long (3 of 3 delays); before `UX-2801` it cut that in 2.2 s and left `buildbox-run` at 2 of 3.

A direct `bst` under its keeper (`--jobserver`) is not told again either: 23.2 to 23.6 s of an 8 s grace, in front and behind, main the
same (fake `bst`, real keeper): behind, the keeper ignores SIGINT for good; in front it passes the one it got on at once.

## Decomposition

surfaces: `_Stop.told_late`, `_Stop.tell` in `tools/bst_run_wrapped.py`
inputs: the stop before and after `bst` sets its handler; by its path in front and behind; one `bst` and two
gap: `tell` looks after recorded builds and a direct one; which process of a script is a `bst` is not known

## Decision

```text
Route:     Just before each stage's signal a stop notes who of the script's session that will not reach: one that ignores it, or a
           `bst` in another process group. While it waits, each of these that runs a file named `bst` and has no shim is told once
           it does not ignore the signal and `HEARD_S` more has passed, as a recorded `bst` is.
           Under a keeper: its child with the arguments the keeper was given, when that ignored the signal.
Rejected:  A second signal to the whole group: a `bst` that heard the first loses its summary. Every step that ignored SIGINT: round
           269 dropped it three times for cutting steps main lets finish. A SIGCONT or a shim by exec trace: neither sees a path.
Files:     tools/bst_run_wrapped.py
Size:      45
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  no look; the look finds one that heard the group's signal; the ignored set not kept; any child of the keeper; a wrapper taken for a shim
Class:     product (R4)
Invariant: One counted Ctrl-C is at most one signal of ours to each `bst`, and each that was there gets it once it can hear.
Proof:     "is it a `bst`": an interpreter and the file it runs, in the kernel's `cmdline`. "did it hear": `SigIgn` of that process just before the
           group's signal, or its group. "is it the script's": its session, which only the script's own children are in.
```

## Attacks

Round 285's breaker on the design and its prototype; the answer is in the code.

| input | on the prototype | answer |
|---|---|---|
| the keeper has passed the signal on, and its `bst` then looks unreached | told twice, summary lost | under a keeper only one that ignored the signal counts |
| a script that traps SIGINT and starts its next `bst` after the press | the next step cut | only who was there at the press is looked after |
| a shell script named `bst` under `timeout` | never told: taken for a shim that passes it on | one found by its path is no shim |
| a daemon the keeper adopted, its oldest child | told | the arguments must match |
| pass 2: a deaf shell that `exec`s its `bst` 2 s after the press | that next step told | who was no `bst` then counts only if it is one within 1 s |
| Codex: `trap '' INT; sleep 0.5; exec bst`, a Ctrl-C in the `sleep` | the next step told within that 1 s | who has a child at the press is in a step, and counts only if it is a `bst` then |
| pass 2: `#!/usr/bin/python3 -sP`, as a distribution writes it | not known as a `bst`, the whole grace | one option may stand before the file |
| the verifier: `timeout 60 gzip -k /srv/bst`, `make -C pkg/bst` under a script that traps INT | stopped, for its argument ends in `/bst` | the program must be an interpreter: `python*`, `pypy*`, `*sh` |
| the verifier: a shell script `bst` that leads its own group, the real one in it | two SIGINTs | each is told alone, never its group |
| pass 3: `/path/bst build \| tee f &` under `set -m`; two of them in one group | `tee` ended and real `bst` hung; two SIGINTs | the same |
| pass 3: `#!python3.13t` | no `bst` | any name that starts with `python` |

## Required Fix

A `bst` by its path in a script that ignored the stop's SIGINT, or one under a keeper, is told once it hears it, as a recorded one is.

## Out of Scope

A script's steps that are no `bst` (`UX-2801`); a direct `bst` (told since `UX-2801`).

## Acceptance Test

A background capture of a script, its `bst` by path loading for 1 s, a stop in that second: exit within 5 s and one SIGINT to `bst`. A
mutation that drops the second telling reddens it (container).

## Outcome (round 285, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

Real BuildStream 2.8.2, 4 CPUs, three elements building; the seconds from the signal to the capture's exit:

```text
                                                       main                here
`bga ... &`, SIGTERM as its `/path/bst build` loads    12.2, 12.2, grace 12    2.1, 1.8
`/path/bst build &` in the script, Ctrl-C as it loads  0.4, 0.2            0.2, 0.2
`/path/bst build | cat > f &` after `set -m`           50.0                0.4
the fake `bst` under `timeout`, a grace of 15 s        17.2, by SIGTERM    2.2, one SIGINT
```

The breaker's and the verifier's fake cells on both trees: a step that starts after the press is left alone (`trap 'echo x' INT` and
`trap '' INT` before a next `bst`, by `exec` too), and so is one that is no `bst` and runs already (`gzip -k .../bst`, `make -C .../bst`).

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| no look before the signal; nobody by path; the keeper itself told | `test_a_bst_hit_while_it_loads_is_told_once_it_hears` |
| one that heard the group's signal looked after too; a shell script `bst` taken for a shim | `test_one_ctrl_c_is_one_sigint_to_the_bst_whatever_its_script_ignores` |
| its whole group told | `test_what_reads_a_bst_in_its_group_is_not_told` |
| who ignored the signal forgotten | `test_a_shell_that_ignored_the_signal_and_is_a_bst_by_the_next_look_is_told` |
| a deaf shell's `exec` counted at any time; counted within 1 s though the shell was in a step | `test_a_step_that_takes_the_place_of_its_deaf_shell_is_not_told` |
| the option of a `#!` line not skipped; what follows a `-c` taken for the file; any program for an interpreter | `test_a_bst_is_known_by_the_file_its_interpreter_runs` |
| any child of the keeper told | `test_only_the_keepers_own_command_is_its_bst` |

**Deviation:** none. A `bst` by its path is told alone, not its group: what reads its output is there too. Left as on main: `timeout --foreground` and `exec timeout` pass the signal on beside ours, so that `bst` sees two.
