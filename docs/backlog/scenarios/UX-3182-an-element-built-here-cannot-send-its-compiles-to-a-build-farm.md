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

Route: under `--bst-patch` with `--jobserver-farm N` and an `execution-service`, `Element.__sandbox` is called with `allow_remote=False` for
every element this host can build (the local sandbox's own check of os, arch and ISA), with recc or without: the owner's choice is that the farm runs
single compiles. The element builds here and its nested instance still reaches the farm. One this host cannot build goes whole, as today,
and the capture names it. Before an element with a `remote-apis-socket` runs, each digest in a `RECC_REMOTE_PLATFORM_*` or `RECC_COMPILE_REMOTE_PLATFORM_*` variable is
walked with `missing_blobs_for_directory(digest, remote=re_remote)`: casd uploads what the farm lacks as it answers. A blob still missing fails
the element with its name. A digest that only the build's own script exports is not seen; the count of fallbacks shows it.
Loan: owned by the capture, never by the process that waits. A lender in bga listens on a unix socket beside the pool's FIFO, which a
sandbox reaches without a network. `bga-token lend -- recc ...` holds one connection for one compile. When it asks, the lender takes a farm
token, writes its `lent` row, then puts one token in the pool. When it hands back, the lender takes the next token from the pool, writes `returned`,
and answers; only then does the client exit or compile here. A connection that closes with its loan out is `owed`: the lender takes a token for
it after those who wait. A signalled client exits at once, and recc dies with its client (`PR_SET_PDEATHSIG`).
A make that dies: its tokens, lent ones too, come home by the audit's refund when its sandbox ends, as today. As a backstop, when a hand-back
waits and nothing has moved for a second, the lender counts the living: vault, holders' rows, and one token a child of each living make past its
first. What is short of pool + loans is refilled as one `refilled` row; with one make or holder unread it refills nothing.
The lender's end: an error on one connection ends that connection. If the lender itself fails, it lends no more, the final row names the loans
out and the books read unread, never balanced. A client that reads end of file goes on without waiting. At shutdown it stops after bst's tree and
before the final row.
Limits: `fdlimit.py`'s room bounds N, and a start asking for more is refused; a refused connection means no loan. The socket is bound through
`/proc/self/fd/<dir>`, since a unix path stops at 107 bytes and the project's path is in it.
Slot: `UX-3181`'s empty `RECC_USE_JOBSERVER` stays. The client sets it for its child alone, on a private FIFO, and recc's byte there says that
`Execute()` starts. The client answers at once and reads without blocking, since recc may take its own byte back first. It lends nothing under
`RECC_CACHE_ONLY` or `RECC_RUNNER_COMMAND` (in the environment or a `recc.conf`), nor without a jobserver in `MAKEFLAGS`, nor under a make
that minted its own pool (`-jN`): there a token in bga's pool is one that make cannot take.
Second pool: the lender's count of farm tokens, `--jobserver-farm N`, no default: without it nothing is lent and the route is unchanged.
This is `UX-2278`'s pool, governed. A compile that finds no farm token keeps its slot and waits, so at most N plus the pool are in flight.
Books: vault + held = pool + loans out. The controller's surplus is counted past the loans, under one lock with the lender's moves.
A lent token is anybody's: a link or bst's next element may hold it for long, and the finished compile then waits, since every token is
at work on this host. The `returned` row carries that wait, so the report can show it.
Fallback: only where the project sets `RECC_FALLBACK_TO_LOCAL`. It is emptied for the child, since recc would compile before the token is
back; on recc's exit 101 or 102 the client hands back, waits for the answer and compiles here. A cancelled call is 130 and fails, as under recc alone.
Rejected: a client that moves the tokens itself, the first design here (`## Attacks` 1 to 4). Debts ahead of the living, and a start of builds held back by the loan count, the second design (16, 18). recc on the pool's FIFO (109 in flight, no record). A
pool of farm width for the whole make: a link or a `-M` would run on a farm slot. A second casd for the farm behind the shim.
Files: tools/jobserver/bst_patch.py
    tools/jobserver/lender.py (new)
    tools/jobserver/lifecycle.py
    tools/jobserver/controller.py
    tools/jobserver/ledger.py
    tools/jobserver/audit.py
    tools/jobserver/shutdown.py
    tools/jobserver/fdlimit.py
    tools/jobserver/client/token.c
    tools/jobserver/client/wrappers/recc
    tools/native_trace/bwrap_shim.py
Guard: `bga-token lend` around a stand-in recc over a real FIFO and socket: exits 0, 1, 101, 102 and 130; KILL and TERM of the client, of its make and of the lender at each step; a stand-in
that takes its byte back at once; the patch's hooks over a stub `re_remote`; one line of `## Attacks` is one input
Mutation: the row after the byte; no debt on a closed connection; an answer before the token; a debt before the living; a refill with a make unread;
a loan left out of the surplus; every element local
Class: product
Invariant: with no `--jobserver-farm` or no `execution-service` nothing here acts, so a build on one machine is what it is today;
vault + held = pool + loans out; a loan is out from its `lent` row to its `returned` row, and only the lender writes either
Proof: the arms in Measured under `--jobserver auto` with bga's own pool, the controller, the relay and bst's scheduler, one client and one
make killed and the farm stopped mid-build: conservation balanced, no more compilers here than tokens, more reccs in flight than tokens

### Measured

The route and the slot with a client that moves the tokens (`slot.c`), make's own pool of 4, 24 farm tokens, an empty farm
([commands](../../audits/data/round-287-recc/commands.txt) 3):

```text
arm                                     s      compiled      reccs   compilers outside casd   lent / returned
no tree sent                            -      none                                           "The tree is not available ..."
tree sent, recc returns the slot     23.9      257 farm        109                       -    no record
tree sent, the client lends it       21.6      257 farm         28                       1    257 / 257
the farm loses its runner 7 s in     14.7      53 + 204 here    28                       4    252 / 252
```

The lender (`lender.py`, commands 4), 60 stand-in compiles, 0.5 s on the farm and 0.1 s here, make 4.3 on a pool of 3 it did not mint,
three runs an arm:

```text
arm                                         s   waiting   local   pool after   owed
24 farm tokens                        2.5-5.6        28       4       3 of 3      0
8 farm tokens                         4.8-5.3        12       4       3 of 3      0
24, each client in its own network
  namespace (bwrap)                   2.5-5.0        28       4       3 of 3      0
24, three clients KILLed              3.2-6.2         -       4       3 of 3      3
24, three clients TERMed                  6.2         -       4       3 of 3      3
two makes, one KILLed whole, the other ends after:
  the second design              never (20 s)                         0 of 3     26
  this one                            4.4-4.8                         3 of 3  12-13
```

bga's audit, controller, relay and bst's scheduler have not met a loan yet: that is the Proof. This third design has not been attacked
whole when this was written; the third pass in `## Attacks` changes it, and that wins where the two differ.

Not covered: a farm whose storage dies too (the element fails when BuildStream uploads its output); a farm that accepts and never answers keeps its
loans out, since recc has no deadline by default (`UX-3274`).

## Attacks

The breaker's design pass, 2026-12-24, on the first Decision (the client moved the tokens). Reproduced unless marked.

1. high · signal · a killed client leaves the pool one over and the farm one short: `kill -9` of a lending client under `make -j4 -k`, "Exiting with 5 jobserver tokens available; should be 4!". Answer: the lender owns the loan and collects the debt
2. high · ordering · a loan that meets a resting pool closes the books unbalanced: pool 3, vault 3, `surplus` 1, `balanced: false`. Answer: Books
3. high · ordering · recc takes its own byte back before the client reads it, and the client hangs: 1 in 400 with an `Execute()` that fails at once. Answer: Slot, no blocking read
4. high · signal · a client that waits for its token cannot be stopped: TERM at 0.3 s, gone at 6.0 s. Answer: it exits, the lender is owed
5. high · unrun-mode · the route brings every element here: one for `aarch64` on x86-64 cannot build, one with no `remote-apis-socket` leaves the farm. Answer: the first goes whole, as today; the second is the owner's choice
6. medium · unrun-mode · under a make with its own `-jN` the loan goes to a pool that make minted. Answer: no loan there, so no gain either; named in the capture
7. medium · unrun-mode · `RECC_CACHE_ONLY` with `RECC_RUNNER_COMMAND` runs here while its token is lent. Answer: no loan
8. medium · unrun-mode · make 4.2 and 4.3 give a plain recipe line a closed fd, so it never lends. Answer: the client needs no fd of the pool; 4.3 is what Measured ran
9. medium · unrun-mode · exit status misread: 130 on a cancelled call has no fallback; a tool that exits 101 runs twice. Answer: accepted, recc's own behaviour and one repeated failure
10. medium · unrun-mode · a compile falls back in a project that did not ask for it. Answer: Fallback, only where the project sets it
11. medium · ordering · bst's scheduler starts another element on a lent slot, and the lender waits for that whole build. Answer: accepted, see 18
12. medium · capacity · the farm's width does not bound what is in flight: farm 1, `-j4`, 5 at once. Answer: the bound is N plus the pool, as Second pool says
13. medium · unrun-mode · ninja before 1.13 fixes its `-j` at the tokens it took, so it gains no width. Answer: accepted; other elements use the tokens
14. low · identity · `xargs -P8` in one recipe lends 8 tokens for one job. Answer: accepted, bounded by N, and in the ledger
15. low · unrun-mode · a tree named by another variable is not sent (from source, not run). Answer: Route reads both prefixes; a script's own export is counted, not seen

Second pass, on the second design (a lender, its debts first, bst held back by the loan count):

16. high · signal · one killed make stops every other element: its lent tokens are gone and the debts take each token that comes; 3 runs of 3 never ended. Answer: Loan, the living first and the count of the living; 3 of 3 end
17. high · signal · the lender's own death mints every loan: pool 3 -> 6. Answer: Loan, the lender's end; an answer to a client that left no longer raises
18. medium · ordering · bst starts no second element while a wide one lends: the vault was above the loans in 8 of 1,406 samples. Answer: that rule is gone, and 11 is accepted
19. medium · ordering · a link takes lent tokens and a finished compile waits 3.7 s for it. Answer: accepted; the host is at work, and the wait is on the row
20. medium · capacity · 1,100 connections pass a descriptor limit of 1,024 and end the lender. Answer: Limits
21. medium · capacity · a project path over 107 bytes leaves the socket unbound. Answer: Limits; a 120-byte directory ran
22. medium · unrun-mode · an element brought here that never lends gains nothing. Answer: the owner's choice; the capture names it as lending nothing

Third pass, on the third design (round 297, [scripts](../../audits/data/round-297-recc/design/rp.py)). **Verdict: change it, do not build it as written.**
The route and the lender stay; the count of the living and the `refilled` row go. Two rules replace them: (A) a loan that starts pays the
oldest loan that waits, and no token moves; (B) the controller forgives one waiting loan when the vault is empty and the host is under
`capacity - 1` for two ticks, books it as one extra pool token, and takes it back when one lies unread.

```text
arm                                       as written        with A and B      (3 runs an arm, width 4, 24 farm tokens)
two ninjas                                stuck 3 of 3      2.3 s, balanced
a dead make beside a relayed one          stuck 3 of 3      2.9 s
a client with no ledger row               mints 4 to 6      vault 3 of 3, balanced
300 units                                 6.3 to 7.5 s      4.0 to 4.1 s
links that burn CPU, at once              4                 4
links that only sleep, at once            4                 11, the price of B
```

23. high · capacity · two ninjas deadlock: one started while the other lends holds lent tokens until it exits, and its last compile waits for one only it holds. Answer: B
24. high · identity · the count of the living counts a relayed make twice and never refills: stuck 3 of 3. Answer: the count is gone
25. high · identity · the count mints for a client with neither a row nor a make (cargo, ninja 1.13): vault 7 of pool 3. Answer: the count is gone
26. high · unrun-mode · an `execution-service` without an `action-cache-service` sends nothing: 0 of 24 on the farm, 24 counted `execute_remote`. Answer: the route needs both; else as today, and said
27. high · unrun-mode · a cache-only block still brings recc's `Execute()` byte, so the lender would lend for compiles here. Answer: the patch writes one byte once it has read the specs; none, no lending
28. high · unrun-mode · a farm fault becomes a cached failure of the element under its normal key (stock: `SandboxError`, retried). Answer: a nested farm error is raised as `SandboxError`
29. medium · ordering · a finished compile holds a farm token and a slot, so both hosts idle. Answer: A
30. medium · signal · a plain make writes no row, so the audit refunds nothing when it is KILLed, with or without a farm. Answer: the sentence is wrong and goes
31. medium · unrun-mode · a new `wrappers/recc` wraps every recc without a farm too (4 ms a call), and a new row in `OBJECTS` can refuse a farm-less `--bst-patch`. Answer: its own directory, and the farm's objects checked with `--jobserver-farm` alone
32. medium · identity · "a make that minted its own pool" cannot be told on make 4.3, and shuts out the relay, which lends well. Answer: the rule goes
33. medium · unrun-mode · a link under `CC="recc gcc"` inherits the private FIFO and loses its width, 4 to 1. Answer: only a command with `-c` is wrapped
34. low · unrun-mode · `RECC_LINK_REMOTE_PLATFORM_*` is a third prefix (read). Answer: read it too
35. low · capacity · N does not bound the connections, and `select` ends at 1,023 (read). Answer: `poll`, and connections are counted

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
