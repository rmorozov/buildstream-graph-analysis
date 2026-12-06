# UX-1862: under the default `fd` auth a wrapped link in a non-`+` recipe runs on the implicit token

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 204 (`UX-1653` bst arm), 2026-12-05 | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_a_wrapped_link_without_plus_gets_the_pool_under_default_auth.py

## Motivation

`--jobserver auto` resolves to `fd` auth. GNU make 4.4 closes the pipe for a recipe line without `+` and hands it
`--jobserver-auth=-2,-2`, so the `ld.lld` wrapper (`UX-1512`) reads no pool and pins lld to one thread, and
`--jobserver-lto dtlto` gives the distributor one slot. Measured on the scratch bst project of `UX-1653`
(`thin.bst`, `kind: make`, recipe `ld.lld -shared -o $@ $(OBJS)`, 4 vCPU, BuildStream 2.8.2):

```text
arm                              stderr                                                        link s  busy-in-link
pin   (--jobserver auto)         bga: ld.lld: jobserver unavailable (-2,-2): running on the implicit token  36.1  1.39
dtlto (--jobserver auto --jobserver-lto dtlto)  bga: dtlto: ... running on 1 slot(s)            37.3   1.59
pin   (--jobserver-auth fifo)    -                                                             37.6   2.42
dtlto (--jobserver-auth fifo)    -                                                             15.0   3.16
```

Every ordinary `make` element's final link is a non-`+` recipe, so the default reads DTLTO as no better than the pin.

## Decomposition

surfaces: `bga capture`'s auth resolution (`tools/jobserver/`), the wrapper's `-2,-2` branch in `token.c`
guards: a non-`+` link recipe under make 4.4 with default auth; make 4.2 (fd only); a `+` recipe
track: judgement — prefer `fifo` where the element's make is >= 4.4, or the wrapper reaches the pool another way

## Required Fix

A wrapped link in a non-`+` recipe of a make >= 4.4 element gets the pool under the default auth.

## Out of Scope

make 4.2, which has no fifo (`UX-915`); the wrapper's behaviour when no pool exists.

## Acceptance Test

The scratch project's `dtlto` arm with default auth: no `running on 1 slot(s)` line and the backends' width > 1.
Mutation: force `fd` (red).

## Outcome (round 206, 2026-12-06) — 🟢 Done

**Premise:** held — make 4.4.1, as a client of an fd pair, hands a line without `+` `--jobserver-auth=-2,-2` and the
wrapped `ld.lld` runs at width 1; read at the make + wrapper + auth level, not on a bst project (no `bst` here).

### The gap, measured

A bga-style FIFO pool of 4 (three bytes, one implicit slot), its fd opened `O_RDWR` and inherited as the shim does;
the pinned make runs `ld.lld -o out a.o` behind `tools/jobserver/client/wrappers/ld.lld` and this tree's
`bga-token`, the real tool a fake logging its width (scratch `repro.py`, `repro2.py`):

```text
make 4.4.1 auth=fd   recipe=plain: rc=0 widths=[1] MF= --jobserver-auth=3,3 --jobserver-auth=-2,-2  bga: ld.lld: jobserver unavailable (-2,-2): running on the implicit token
make 4.4.1 auth=fd   recipe=+:     rc=0 widths=[4] MF= --jobserver-auth=3,3
make 4.4.1 auth=fifo recipe=plain: rc=0 widths=[4] MF= --jobserver-auth=fifo:/tmp/tmpxzu510n2/pool
make 4.4.1 auth=fifo recipe=+:     rc=0 widths=[4]
make 4.3   auth=fd   recipe=plain: rc=0 widths=[1] bga: ld.lld: jobserver unavailable (3,3): running on the implicit token
make 4.3   auth=fifo recipe=plain: rc=2 make: *** internal error: invalid --jobserver-auth string 'fifo:...'.  Stop.
make 4.2.1 auth=fd   recipe=plain: rc=0 widths=[1] bga: ld.lld: jobserver unavailable (3,3): running on the implicit token
make 4.2.1 auth=fd   recipe=+:     rc=0 widths=[4]
make 4.2.1 auth=fifo recipe=plain: rc=2 make: *** internal error: invalid --jobserver-auth string 'fifo:...'.  Stop.
```

`fifo:` survives a plain line on 4.4.1 alone; 4.3 and 4.2.1 close the pair for it too (a different refusal,
`closed fd`) and stop on `fifo:`, so the route is `fifo` where the element's make is >= 4.4. Route chosen over
the wrapper reaching the pool another way: a relayed make (its own `-jN`, `UX-1543`) hands its plain lines
`-2,-2` of the relay's pipe, and a wrapper falling back to the global FIFO there would escape the relay's ceiling.

### After

`tools/bst_native_build_tracer.py` exports `BST_TRACE_JOBSERVER_AUTH_REQUESTED`; under `auto`, the shim's
`_compiler_safe_makeflags` hands a `make` policy (make/autotools kinds) `shim_policy.make_fifo_auth`: the FIFO's
sandbox path when the element's probed `make --version` is >= 4.4, the pair otherwise. The pool stays `fd`, so
make 4.2/4.3 elements and an explicit `fd` are byte-identical. The guard, end to end from `tracer.main`:

```text
$ python3 -m pytest -v tests/unit/test_a_wrapped_link_without_plus_gets_the_pool_under_default_auth.py
test_the_default_request_reaches_the_shim_as_auto PASSED
test_make_4_4_hands_a_plain_link_the_pool_under_default_auth PASSED      MAKEFLAGS fifo:, widths == [4]
test_make_4_2_keeps_the_fd_pair PASSED                                   the pair, rc 0, widths == [1]
test_a_plus_link_holds_the_pool_either_way[auto] PASSED                  widths == [4]
test_a_plus_link_holds_the_pool_either_way[fd] PASSED                    widths == [4]
test_an_explicit_fd_keeps_the_pair_and_its_implicit_token PASSED         the pair, `(-2,-2)` line, widths == [1]
6 passed in 1.50s
```

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| A1 | force `fd`: the tracer exports `"fd"` whatever the request | `default_request_reaches_the_shim_as_auto`, `make_4_4_hands_a_plain_link...`; 2 failed, 4 passed |
| A2 | force `fd` at the shim: its gate reads `== "never"` | `make_4_4_hands_a_plain_link...` (`--jobserver-auth=11,11`); 1 failed, 5 passed |
| A3 | `make_fifo_auth` drops its >= 4.4 gate | `make_4_2_keeps_the_fd_pair` (make 4.2.1: `invalid --jobserver-auth string`); 1 failed, 5 passed |
| A4 | the rewrite names `<fifo>.x`, not the pool | `make_4_4_hands_a_plain_link...`, `a_plus_link...[auto]`; 2 failed, 4 passed |

Each reverted from the copy taken before it; 6 passed after each. The `+` guard has no mutation of its own: it
claims nothing changed, and A4 reddens it only beside the plain-line guard.

### Deviation from the Required Fix

Read at the make + wrapper + auth level, not the Acceptance Test's scratch bst project: BuildStream is not installed here
(`bst: command not found`), so the `dtlto` arm's `running on 1 slot(s)` line and its backends' width are unread.
Found, not fixed: a make with its own `-jN` relays through `bga-token relay`, whose child gets a pipe pair, so its
plain lines read `-2,-2` under `fifo` too (`repro2.py`: `make 4.4.1 -j4 (relay) auth=fifo: widths=[1]`): `UX-1797`.
Verifier hold, kept by the steward pending Ruslan's fd-or-fifo call: the probe reads the PATH make once per element,
so a recipe running an older make by absolute path, or an lto-wrapper whose PATH make is older, stops on `fifo:` (rc 2,
`invalid --jobserver-auth string`); `--jobserver-auth fd` or an `fd:` override restores it (`UX-876`'s reason).

```text
$ python3 tools/dev_touching.py --base round-206 --list   # 277 files; python3 -m pytest -n 2 on them
3 failed, 6809 passed, 66 skipped in 569.84s   # the env-name inventory, a skip reason, `capture run --help` 74 > 72
$ python3 -m pytest -q <those three, the guard, after the env row, no skipif, a one-line help>
131 passed in 13.15s
$ make lint        # rc=0: ruff "All checks passed!", 1273 files formatted, pymarkdown clean
$ python3 tools/dev_sizes.py --check   # rc=0; grew ledger.py 1197->1199, shim_policy.py 354->368, bwrap_shim.py 2002->2007
```
