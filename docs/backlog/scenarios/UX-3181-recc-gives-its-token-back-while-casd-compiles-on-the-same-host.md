# UX-3181: recc gives its token back while casd compiles on the same host

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-2218`'s reading, round 282, 2026-12-23 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_recc_keeps_its_token_while_casd_compiles_here.py`

## Motivation

`RECC_USE_JOBSERVER` returns the job's slot while recc waits on `Execute()` (`recc/executioncontext.cpp:947`, buildbox
1.4.7). In a sandbox on this host `Execute()` is buildbox-casd running the compile on this host, so make starts another
job on the returned slot, and so on. 4 vCPU container, examples/19 without `RECC_CACHE_ONLY`, 257 units, `--jobserver auto`:

```text
RECC_USE_JOBSERVER  compilers at once  recc at once  giant.bst s  pool's books
unset                               4             5         41.8  balanced
1                                  13           131         50.5  surplus 1, not balanced
unset, jobserver off                7             5            -  -
```

Compilers and reccs: the most in a 20 Hz read of `/proc`, host-wide.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py` `build_shim_argv`
inputs: the variable set, absent, and set in a recc.conf; a sandbox in the pool, a pinned one
journey: a project that shares its compile cache turns the jobserver on
gap: a second client writes the pool's FIFO for work the host still does
track: judgement

## Decision

`Route:` a sandbox that joins the pool gets `RECC_USE_JOBSERVER` empty. The shim wraps local sandboxes only, and there
`Execute()` is this host's casd.
`Rejected:` `--unsetenv`: a recc.conf in the sandbox still turns it on; the environment is parsed after it, and empty is off.
Counting recc's own writes in the ledger: the books would balance and the host still run 13 compilers on 4 slots.
`Files:` `tools/native_trace/bwrap_shim.py`, `tests/unit/test_recc_keeps_its_token_while_casd_compiles_here.py`,
`docs/guides/jobserver.md`
`Guard:` the shim's argv for a joined and a pinned sandbox, over the variable set and absent
`Mutation:` never set; always set; `"0"` in place of empty; `--unsetenv`
`Class:` product
`Invariant:` a compile that runs on this host is held by one token of the pool, whoever its parent is
`Proof:` a real `bst` build of the table's second row, with the fix: at most the slots' compilers, the books balanced

## Required Fix

The Decision's route.

## Out of Scope

A farm, where returning the slot is right (`UX-3182`). A sandbox outside the pool keeps the project's own setting.

## Acceptance Test

The table's second row reads as its first, and the guard reddens on each mutation.

## Attacks

The breaker read `817db286b` against the invariant: 9,000 argv cases and one real build with `use_jobserver=1` in the
sandbox's recc.conf. No new High. One Low, answered here:

- low · `tools/native_trace/bwrap_shim.py` · identity · a sandbox whose auth was taken away (the override `off`, or a make
  that cannot parse it) lost the project's own `RECC_USE_JOBSERVER`, because a cargo sandbox keeps an `--unsetenv` and
  the condition read any injected word · `BST_TRACE_JOBSERVER_AUTH_MAP=off:core.bst`, kind cargo: 420 of 9,000 cases

Tried and not reproduced: a sandbox with an auth and no injection (0 of 9,000), a recc killed mid-`Execute()`,
`RECC_LINK` with `-flto=auto`. A recipe that sets the variable in its own shell still wins; the shim cannot see it.

The second pass, on `5416af84a`: no new High, the condition holds, and one older Low, filed as `UX-3184`.

## Outcome

**The gap:** the Motivation's table. **The close:** the same container and project, both of the ways a project sets it:

```text
RECC_USE_JOBSERVER                 compilers at once  recc at once  giant.bst s  pool's books
1, before                                         13           131         50.5  surplus 1, not balanced
1, with the fix                                    5             5         47.9  balanced
1 in recc.conf, before (breaker)                  10            93            -  surplus 1
1 in recc.conf, with the fix                       4             5            -  balanced
unset, --bst-patch jobserver                       4             5         45.2  balanced
```

The one reading of 5 compilers is one sample of 1,040; the rest are 4 or fewer. One build each, so the seconds are not a
comparison.

### How it was read

The project edit and the sampler as files: [commands](../../audits/data/round-282-recc/commands.txt) 2.

A copy of `examples/19-recc-cache-only` whose `giant.bst` drops `RECC_CACHE_ONLY` and `RECC_CACHE_UPLOAD_LOCAL_BUILD` and gains
`config: digest-environment: RECC_REMOTE_PLATFORM_chrootRootDigest` on its `toolchain.bst` dependency, so recc calls
`Execute()`; the row's `RECC_USE_JOBSERVER` goes beside `RECC_SERVER`. An empty cache each time; `off` in place of `auto`, or
`--bst-patch jobserver`, for those rows:

```text
$ python3 watch.py watch.txt &
$ bga capture run --jobserver auto --recc-metrics redirect --raw-log x.raw --run-dir run . x.json -- bst --option recc on build all.bst
$ kill %1; python3 -c 'import json; print(json.load(open("x.json"))["jobserver_pool"]["conservation"])'
{'balanced': True, 'unknown': None, 'ceiling': 4, 'pool': 0, 'vault': 0, 'lent': 0, 'debt': 0, 'holders': 0, 'outstanding': 0, 'surplus': 0}
```

`watch.py`, less two columns no table here uses, reads the whole of `/proc` every 50 ms; a compiler is a process whose name in `/proc/PID/stat` starts with `cc1`,
a recc one whose name holds `recc`, and each column is the largest count in one sample:

```text
import os, sys, time
out = open(sys.argv[1], "w")
while True:
    names = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try: stat = open(f"/proc/{pid}/stat").read()
        except OSError: continue
        names.append(stat[stat.index("(") + 1 : stat.rindex(")")])
    print(sum(n.startswith("cc1") for n in names), sum("recc" in n for n in names), file=out, flush=True)
    time.sleep(0.05)
```

**Mutations**, on the guard's 6 cells:

```text
never set                               3 failed
always set                              3 failed
"0" in place of empty                   3 failed
--unsetenv                              3 failed
the condition reads any injected word   1 failed
```

**Deviation:** the condition reads the auth itself and not the injected words, after the breaker's Low. The behaviour change:
a project that set the variable gets the pool's rule in a sandbox that joined it, and its own setting everywhere else.
