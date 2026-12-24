# UX-2758: a traced sandbox starts with SIGPIPE and SIGXFSZ ignored

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's joint attack on PRs 483 and 485, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools/native_trace | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_traced_sandbox_keeps_the_signals_it_was_started_with.py`,
`tests/unit/test_a_wrapped_make_ends_as_it_does_with_no_pool.py`

**Invariant:** every signal's disposition in the sandboxed command is the one it has with no capture.

## Motivation

`bwrap_shim.py` is Python, which ignores SIGPIPE and SIGXFSZ, and `exec`s the real `bwrap` without restoring them. Every program in
the sandbox inherits both. One recipe with the shim and with `bwrap` alone, on main `5ce8191dc`:

| recipe | with the shim | `bwrap` alone |
|---|---|---|
| `yes \| head -1`, the status of `yes` | 1 | 141 |
| a write past `ulimit -f` | 1 | 153 |

So a step's exit status can differ with and without a capture. Not checked: that an untraced BuildStream starts its sandboxes with both
at their default.

The ignored SIGXFSZ also protects the ptrace spine: at the default, its own log write past the limit ends it, and the step with it.
Restoring the signals in the shim alone would turn a changed status into a lost step.

## Decision

```text
Measured:  BuildStream 2.8.2 with no capture starts its sandboxes with SIGPIPE ignored (`SigIgn` bit 12 set: `buildbox-run`
           ignores it itself) and SIGXFSZ at its default. So only SIGXFSZ is wrong in a real capture; SIGPIPE's default, the
           Motivation's 141, belongs to a harness that starts `bwrap` with it. Both reset would be a new difference.
Route:     The shim reads its parent's `SigIgn` (the parent by `PPid` in `/proc/self/status`, so in /proc's own namespace),
           before any fork, and sets to default just before the exec those of the two that the parent does not ignore. A
           forked child does it, never the parent, whose own writes keep an errno. Unreadable: both stay ignored, as before.
           After its fork the spine ignores both for itself, and puts back what it was started with before its own exec.
Rejected:  Both to default: above. A `/bin/sh` launcher that reads its own mask before Python starts: exact for any parent, but
           it adds `PWD`, and bash `SHLVL` and `_`, to the environment. `buildbox-run` unsets by name what it had (229
           `--unsetenv` in one argv), so what a launcher adds would reach the sandbox. Holding the signals around each write
           of the spine, as the hook does: the spine is a process of its own, and nobody else sees its disposition.
Proof:     `buildbox-run` and the shim it starts read the same `SigIgn` in a real build, 0x1000. Three gaps are accepted: a
           parent that sets the two to default between its fork and its exec (Python's `subprocess`) reads as ignoring
           them, and the sandbox is then as on main; one that starts ignoring them there (`trap '' XFSZ; exec bwrap`) reads
           as not, and they are reset; a parent that dies first is replaced by the reaper, and its build is over.
Files:     `tools/native_trace/bwrap_shim.py`, `tools/native_trace/spine.c`, `tools/jobserver/client/wrappers/_common.sh`,
           `tools/jobserver/client/jsgate.c` (added on review: make's end, and make's line, in make itself)
```

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py`, the spine
input classes: SIGPIPE; SIGXFSZ below and past the limit; spine off, on and `auto`
guards: the two recipes above, with and without the shim

## Required Fix

The sandboxed command starts with the two signals as BuildStream left them, and the spine survives its own refused write.

## Out of Scope

The hook's own writes (`UX-3002`).

## Acceptance Test

Both recipes give the same status with and without the shim, spine off and on, and a spine whose log is past `ulimit -f` still lets
the step end with its own status.

## Attacks

Breaker on the design and the code in one pass, round 281 (opus, 2026-12-23): no High, no Medium.

- Low · failed-write · new · A jobserver wrapper's own line on stderr, refused past the step's `ulimit -f`, now ended the wrapper by
  SIGXFSZ and the step's make with it (0 with no capture and on main). Fixed: `bga_say` ignores both signals for that line.
- Low · failed-write · new · The same by SIGPIPE, under a parent that leaves it at its default. Fixed with it.
- Low · failed-write · new · GNU make's own warning under our auth ("-j4 forced in submake"), refused the same way, ends make. First
  accepted, then fixed: the steward's attack showed it on nearly every `-jN` make whose log is past the limit (0 with no capture).
- Medium · token-loss · new · The steward: a plain make that SIGXFSZ now ends keeps its pool tokens for the rest of the capture (on
  main it ended with 1 and gave them back). Fixed in `jsgate.c`, for every signal make catches.
- Low · identity · new · A child that starts ignoring what its parent does not is reset. Accepted, and said in the Decision, which
  named one direction only.
- Low · failed-write · new · `say` in `jsgate.c` writes to stderr the same way, for a gate that could not start. Reproduced on
  review and fixed: it holds back and takes the signal of its own refused write.
- Four older Lows, the same on main, are three lines in the round document.

Two more passes, on the answer to the steward (`jsgate.c`):

- High · signal · older · A second TERM while make's handler waits for its jobs ended it with its tokens; a TERM to a nested make's
  group is enough (9 of 12 on 4.4.1). Fixed: our handler stands where make puts the default.
- High · unrun-mode · new · Five names of the C library outside the list that keeps the musl tag. Added, each read off musl.
- Medium · unrun-mode · new · Neither answer reached `BST_TRACE_JOBSERVER_SUBPOOL=off`. Fixed.
- Medium · ordering · new · A second signal between a token's byte and its count sent it home twice (forced). Fixed: held.
- Low · ordering · older · The same between make's read and its count loses one, unforced too (the steward: 2 of 2,374 runs). Left in `UX-3066`: a 4.2 make can block there.
- Low · ordering · new · Two different signals, each sent twice, ended make by the other one. Fixed: ours holds the rest.
- Suspect · A make that speaks another language prints its width line in it, and it is not left out. No catalogue here to try.

## Outcome (round 281, 2026-12-23) — 🟢 Done

**Premise:** half held. SIGXFSZ was ignored under a capture and at its default without one. SIGPIPE is ignored in both: `buildbox-run`
ignores it, so `yes | head -1` ends `yes` with 1 with and without a capture.

### The gap and the close, measured

One element in BuildStream 2.8.2, `--trace-spine` off, on and auto (the three agree), read from the element's own log:

```text
                                       no capture      main            here
SigIgn in /proc/self/status            0x1000          0x1001000       0x1000
a write past `ulimit -f`, its exit     153             1               153
`yes | head -1`, the status of `yes`   1               1               1
```

The fixture is a project of two elements. `base.bst` is a `kind: import` of a directory `files` with static busybox (1.36.1)
copied to `bin/{sh,cat,grep,yes,head,echo,mkdir}`; bubblewrap is 0.9.0. `t.bst` is:

```text
kind: manual
build-depends: [base.bst]
config:
  build-commands:
  - grep SigIgn /proc/self/status
  - |
    { yes || echo "yes=$?" >&2; } | head -1 >/dev/null
  - |
    sh -c "ulimit -f 1; cat /dev/zero > /tmp/f" || echo "xfsz=$?"
```

Built with an empty `XDG_CACHE_HOME` each time, `S` one of off, on and auto, then its log read:

```text
$ bst --no-interactive --no-colors build t.bst                                                              # no capture
$ python3 -m tools.bst_native_build_tracer run --trace-spine=$S . out.json -- bst --no-interactive --no-colors build t.bst
$ grep -hE "^ *(SigIgn|yes=[0-9]|xfsz=[0-9])" "$XDG_CACHE_HOME"/buildstream/logs/sig/t/*-build.*.log
no capture           SigIgn: 0000000000001000 yes=1 xfsz=153
main, off/on/auto    SigIgn: 0000000001001000 yes=1 xfsz=1       (2595b00fd, three runs alike)
here, off/on/auto    SigIgn: 0000000000001000 yes=1 xfsz=153     (three runs alike)
```

The guard files, 51 and 54 cells, 82 files that name the wrappers, 3,558 cells, and 33 that name `jsgate`, 2,200, pass. Both recipes, spine off and on, give the same status with the shim and without it under each of four parents: neither signal
ignored, either one, both. A step under a spine whose log is past the limit ends with its own 7, traced and untraceable.

A make on the pool, in the same BuildStream (GNU make 4.4.1, pool of 4, `--jobserver auto --jobserver-auth fifo`), two elements:

```text
                                                          no capture   main     7ffbe9ca4   here
(ulimit -f 1; exec make -j4 all >/dev/null), three times  0            0        153         0
(ulimit -f 1; exec make -f big.mk chat > mlog)            153          1        153         153
timeout 1 make -f big.mk chat; the vault at the end      -            0 of 3   0 of 3      3 of 3
the next element's `make chat`, 16 jobs of 0.6 s          -            10.3 s   10.3 s      3.1 s
```

### Mutations verified red and reverted (30)

| mutation | reddened |
|---|---|
| nothing restored; both to default; the mask read one bit off | 24 cells each of the first two tests |
| the parent read in the forked child; the tee's exec bare | the three `tee` cells, each |
| the fall-through's exec bare | the three `no-capture` cells |
| left at default after a failed exec | `test_a_bwrap_that_cannot_run_is_said_on_a_closed_stderr_without_a_signal` |
| the spine without its guard; with it before the fork; kept over its own exec | 6, 11 and 3 cells of the spine's tests |
| the re-raise without the default | `test_a_step_ended_by_the_signal_is_reported_ended_by_it` |
| `bga_say` ignoring neither; SIGXFSZ alone; no `\|\| :`; the signals not put back | 8, 4, 16 and 12 wrapper cells |
| `jsgate.c`: fifteen, one per count, give-back, filter, policy and held signal | 1 to 27 cells of the second guard file each |

**Deviation:** `UX-3066` is done here but for signals make does not catch and one short window. The wrappers are a third surface, found by the breaker. Two guards that read the shim's source name the new
function: the exec's, and the list of files the shim opens. `UX-3160`, `UX-3161` and `UX-3162` filed.
