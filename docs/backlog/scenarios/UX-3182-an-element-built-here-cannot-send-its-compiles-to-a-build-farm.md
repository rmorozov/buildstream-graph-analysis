# UX-3182: an element built here cannot send its compiles to a build farm

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2218`'s reading, round 282, 2026-12-23 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

BuildStream 2.8.2 with an `execution-service` builds every element whole on the farm: `element.py:2900` takes
`SandboxRemote` for each one. Without it, the compiles recc sends to casd's socket run on this host. No setting keeps the
element here and sends its compiles away, which is what widens one large element past one machine.

A stand-in farm, 4 vCPU container, examples/19 (257 units), `--jobserver auto`: a second buildbox-casd on TCP, 64 jobs, 1 s
added to each action, its CPU this host's too; BuildStream called with `allow_remote=False`, the farm's CAS given the
toolchain tree by hand.

```text
recc's slot while it waits    recc in flight  giant.bst s  tokens idle  pool's books
held (recc's default)                      5         99.7         0.91  balanced
returned (RECC_USE_JOBSERVER)             66         43.9         0.09  surplus 1, not balanced
```

Commands: [3](../../audits/data/round-282-recc/commands.txt).

## Decomposition

surfaces: `tools/jobserver/bst_patch.py` or a patch point beside it, `tools/native_trace/bwrap_shim.py` (`UX-3181`'s
variable), the pool's audit
inputs: a farm; a farm that refuses; a remote action cache with local execution; the jobserver off; make 4.2's fd pair
gap: BuildStream routes the whole element or nothing
track: judgement

## Owner's choice

Ruslan, 2026-12-23: the farm runs single compiles sent by recc, not whole elements.

## Decision

Route: under `--bst-patch`, two more hooked objects, both off without an `execution-service`. `Element.__sandbox` is called with
`allow_remote=False`, so the element builds here while its nested instance still reaches the farm. Before
`SandboxBuildBoxRun._execute_action` runs an element with a `remote-apis-socket`, each digest in a `RECC_REMOTE_PLATFORM_*` variable
is walked with `missing_blobs_for_directory(digest, remote=re_remote)`: casd's proxy uploads what it holds and the farm lacks as it
answers. A blob still missing after it fails the element with its name.
Slot: `UX-3181`'s empty `RECC_USE_JOBSERVER` stays in every sandbox. A `recc` found on `PATH` in a sandbox whose nested actions leave
this host is `bga-token lend -- recc ...`. The client gives recc a private FIFO and sets the variable for that child alone. recc's
byte on it says that `Execute()` starts: the client takes a farm token, writes its job's token to the pool it came from, answers recc at
once on the private FIFO, and logs `lent`. When recc has exited it gives the farm token back, takes one from the pool and logs `returned`;
only then does it exit or compile here.
Second pool: the farm's tokens, a FIFO the capture mints beside its own, width `--jobserver-farm N`, no default: without it
nothing is lent and each compile holds its slot. This is `UX-2278`'s pool, governed.
Fallback: `RECC_FALLBACK_TO_LOCAL` is emptied for the child, since recc would compile before the token is back. The client reads recc's
exit 101 or 102 (no compiler ends so: gcc 1 or 4), takes its token back and runs the compiler itself. casd's `--exec-hybrid-queue-limit`
and `--exec-fallback-to-local` stay unset, as BuildStream leaves them.
Rejected: recc on the pool's FIFO (109 in flight, no record of the loan, and a surplus of 1). A pool of farm width for the whole make: a
link or a `-M` would run on a farm slot. A second casd for the farm behind the shim: two daemons on one store, or a second store.
Files: tools/jobserver/bst_patch.py
    tools/jobserver/client/token.c
    tools/jobserver/client/wrappers/recc
    tools/jobserver/broker.py
    tools/jobserver/audit.py
    tools/native_trace/bwrap_shim.py
Guard: `bga-token lend` around a stand-in recc that writes its byte, waits and exits 0, 1, 101 or 102, over a real FIFO; the patch's two
hooks over a stub `re_remote`
Mutation: exit before the token is back; run the fallback before it; lend with no farm token; lend with no farm; the tree not sent
Class: product
Invariant: a compile that runs on this host is held by one token of the pool, and a lent token is out on exactly one `lent` row
until its `returned` row or the audit's
Proof: the prototype in Measured, then the same three arms under `--jobserver auto` with bga's own pool: more reccs in flight than
tokens, no more compilers outside casd than tokens, `jobserver_pool.conservation` balanced, and the farm stopped mid-build

### Measured

A prototype of the route and the slot, make's own pool of 4, 24 farm tokens, an empty farm ([commands](../../audits/data/round-287-recc/commands.txt) 3):

```text
arm                                     s      compiled      reccs   compilers outside casd   lent / returned
no tree sent                            -      none                                           "The tree is not available ..."
tree sent, recc returns the slot     23.9      257 farm        109                       -    no record
tree sent, the client lends it       21.6      257 farm         28                       1    257 / 257
the farm loses its runner 7 s in     14.7      53 + 204 here    28                       4    252 / 252
```

Not covered: a farm whose storage dies too. All its compiles can fall back and the element still fails, when BuildStream uploads its output.

## Required Fix

An architect's Decision, attacked by the breaker before it is built (`UX-1904`). It settles:

1. The route. `allow_remote=False` alone fails: `Execute()` answers "The tree is not available in the local CAS or
   incomplete", since only `SandboxRemote` uploads the toolchain tree the action names as its root.
2. The slot. A recc waiting on a farm returns it, so `UX-3181`'s variable is on for such a sandbox and off for the rest. recc
   writes and reads the FIFO itself, so the books see a surplus; and nothing bounds the reccs in flight but the farm.
3. The fallback. casd's `--exec-hybrid-queue-limit` and `--exec-fallback-to-local` run actions on this host with the slot
   already returned.

## Out of Scope

Whole elements on a farm: BuildStream does that today, and the local pool has no part in it. ThinLTO backends (`UX-3180`).

## Acceptance Test

The table above again without the hand-given tree: more reccs in flight than tokens, no more compilers on this host than
tokens, the books balanced, and a farm that refuses ends in a local build or a named error (container).
