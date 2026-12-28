# The jobserver protocol

**Version:** 11

The pool's contract: who moves tokens, what each actor writes to the one
ledger, how a client finds the pool, and what must hold when it stops.
Read from `tools/jobserver/*.py` (`bst_scheduler.py` runs inside bst), `tools/native_trace/bwrap_shim.py`,
`tools/jobserver/client/token.c` and every file under `tools/jobserver/client/wrappers/`;
the code is the source, this page the contract `token.c` (`UX-1512`'s compiled client) keeps.
`tests/unit/test_the_protocol_names_every_row_kind.py` holds the two row
tables below to the writers in both directions.

## Versioning

The version is one integer for the page, not a field on a row. It is
bumped when a row kind, an action, an auth style or the invariant is added,
removed or changes meaning; a field added to an existing row does not bump it.
`UX-2611` (version 9): `BGA_ADMISSION=1` is refused, and its broker, its rows and its files are gone. An older
capture's `admission_wait` rows are still reduced to `jobserver_admission_wait_by_element`.
`UX-3182` (version 10): with `--jobserver-farm`, loans are a term of the invariant and seven kinds of row name them. Without it no actor,
row or field here is new. `UX-3180` (version 11): with `--jobserver-lto dtlto` beside it, `seat` and `seat_end`.

## The pool

A token is one byte, `+`. The vault is the global FIFO. `ceiling` is the
build's width; the pool lends at most `ceiling - 1` tokens, because every
`make` also holds one implicit token that is never written. The pool seeds
at `ceiling - 1` unless `--jobserver-seed` clamps it lower. `UX-2213` (version 7): under `--bst-patch jobserver`
the `- 1` is bst's own floating slot - its first build in flight takes no token, and each build past it holds one
from the vault, so a sandbox's top client runs on the token its build holds.

## Actors

| Actor | Where | What it does |
|---|---|---|
| wrapper client | `token.c`, `wrappers/_common.sh` | In a sandbox the wrapper execs `bga-token` (`$BGA_TOKEN`) in its own pid. It blocks `CHLD` and every catchable signal whose default kills (signal(7)'s Term and Core rows, realtime too, less `KILL` and the faults `SEGV` `BUS` `ILL` `FPE` `TRAP` `SYS`), waits up to `BGA_WRAPPER_ACQUIRE_MS` for the vault, reads the tool's tokens in one `read`, writes an `acquire` row, forks the tool, writes `release`, then writes back the bytes it read. A signal is forwarded to the tool and re-raised once the bytes are home; its own `SIGXFSZ` or `SIGPIPE` on a ledger append is the row refused (`EFBIG`, `EPIPE`) |
| relay | `token.c`, `wrappers/make` | `UX-1543`: a `make` with `-jN` (N > 1), in its arguments (not in a `MAKEFLAGS` or `GNUMAKEFLAGS` word among them, which make reads itself: `UX-2042`), beside a trusted auth runs as `bga-token relay N -- make <argv without -jN>`, in the wrapper's pid, signals held as the wrapper client's. `UX-1859`: first, unless N is past 999999, the wrapper runs `bga-token gate make -- <real make>`: one probe, `make --bga-jsgate-probe` with stdio on `/dev/null`, `PR_SET_PDEATHSIG`, and `BGA_JSGATE_PROBE=FD:PID`, FD an inheritable pipe write end at 900 or above (64 below the soft limit when none is free there), PID the prober's. jsgate.so's constructor, in a `make`/`gmake` image whose parent is PID, whose argv is exactly that, and whose FD is a write-only FIFO, writes `g` when its identity held and the image holds "GNU Make" and "jobserver-auth", `l` in such an image with no pool to gate (`UX-2393`), else `n`, and exits. `g` within 1000 ms execs `bga-token as make -- <real make> <the caller's argv>`, -jN kept, so the gate feeds the pool make mints (`attach` relay below); anything else - EOF, `n`, the deadline (the probe SIGKILLed and reaped), no `/jsgate.so` in `LD_PRELOAD`, `BST_TRACE_JSGATE=off`, a fork or pipe that fails - relays as below, unless a `MAKEFLAGS` or `GNUMAKEFLAGS` word among the arguments may give a width (`UX-2042`): that make is handed its own argv and opens a pool of its own, as plain make does, since without its `-jN` it would run at the word's. A preload ld.so skipped (noexec, a foreign class, machine or OSABI, `ET_EXEC`, `AT_SECURE`, a missing file) never writes `g`. `as` unsets `BGA_JSGATE_PROBE`. `UX-2063`: a pipe, `fifo:` open or dup that a gated make gets on a stream of fds 0-2 it was started without moves above fd 2, and that stream stays closed (fd 2 gets `/dev/null` in a 4.2-4.3 started without 1 and 2). `UX-2393`: with two or more of fds 0-2 closed, `as --hold` (an ungated make) and `relay` ask the same probe; on `g` or `l` jsgate lifts make's pool off stdio and fills fd 2 for 4.2-4.3 at make's own calls (its `-O` checks find it open; its check of a pair does not, so a pair naming it is refused, as with plain make), and only a make it is not loaded in has all but one of them held on `/dev/null` (there `-O` lets a recipe's write to a closed stderr pass, `UX-2390`). make gets an anonymous pipe of the relay's (`--jobserver-auth=R,W`, or `--jobserver-fds=` if that was the parent's spelling; `UX-1797`: with `--style fifo`, which the wrapper passes when one `$real --help` names `jobserver-style`, and a `fifo:` auth in (a pair in is a pair out, brk402), `--jobserver-auth=fifo:/proc/self/fd/N`, N the pipe's O_RDWR description at fd >= 700, close-on-exec cleared in the child alone, so every descendant opens its own fd N and a plain recipe line reaches the sub-pool; any dup errno gives the pair and one stderr line with its strerror; a client trusts such an auth only as the pipe `BGA_TOKEN_RELAY` names, and the make wrapper reads one whose path does not resolve (no /proc) as the pair `N,N`, judged as any pair, and a pool the trust rule refuses (a closed fd, a regular file, /dev/null, a socket; `UX-2012`) gives way, under a `-jN` past 1 or such a `MAKEFLAGS` word, to the last earlier `fifo:` word that names a live one (`UX-2391`; never past `-2,-2`, a make's own refusal, nor to an earlier pair, whose numbers may since be another pipe's; jsgate, in a make reached by path, picks its vault the same way), or with none is written `--jobserver-auth=-2,-2` with make's own argv, so make runs at its own `-j1` or argv width, as with that pool's fds closed; a trusted one has make's -jN dropped; placed before MAKEFLAGS' `--`, every old auth and `-j` word dropped, the command-line variables after the `--` kept as they are) and argv[0] `make`, and its subtree runs with `BST_TRACE_JOBSERVER_LEDGER` and `_AUDITED` unset and `BGA_TOKEN_RELAY=N@<dev>:<ino>` (its width and pipe, which `bga jobserver doctor` names when the auth it judges is that pipe: a make below that mints its own FIFO inherits the variable). Every 10 ms the relay reads the pipe's `FIONREAD`: past one idle token it reads the extras back and returns as many parent tokens (borrowed ones first); at none it takes one parent token, up to N-1 held (`ceiling`), or past N-1 while the vault has an idle token and the gate is green (`adaptive`, the default): no gate named is no controller, and the pool alone caps; a named one is green only when its file says `green` and is under 750 ms old (three ticks). Past N-1 no idle token is kept once the vault is empty: the lookahead goes home first, and the relay borrows again only when the vault holds more than that token. `UX-2672`: make's returned token goes back into that pipe and never past the vault, so with the vault empty the relay waits on the pipe within its tick, as a client would, and offers a copy it wins: a `release` row, the byte home, up to three ticks in the vault. Taken by then, the next offer comes in 1 s / (held + 1), so the relay that holds more gives more often; left there, the relay takes it back and the pause doubles, to 1 s at most. No offer for two ticks after a take. A refused `release` row puts the copy back, the token still held. Upstream make 4.2 reads its pool blocking, so a byte gone between its `pselect` and that read would hold it there, its ended children's tokens unreturned: jsgate, in a 4.2, reads that one byte through a non-blocking description of its own and answers 0, which make takes as no token; and a `relay N` whose child's read end (`/proc/PID/fdinfo/R`) is not `O_NONBLOCK`, or cannot be read, makes no offer. Short of a token below N-1 it waits on the vault in the same poll. `UX-2760`: a relay whose rows are booked reads `<gate>.waits`, one byte the patched scheduler writes, before it would take or borrow: at `1` a ready build under bst's floor waits, and the relay neither waits on the vault nor reads it; once it sees a token rest 50 ms (bst dead, stopped or busy) it writes `0` there for every relay, takes, and does not hear the byte for 1 s; after 10 s with no token it does not hear it for 1 s either, and writes nothing; a step that would take none starts the first again, one that finds a copy left in the pipe the second. Each parent token is one `acquire` and one `release` row, `tokens` 1; the bytes go home as they were read. A SIGKILLed relay leaves make running on what its pipe holds (N-1 tokens at most, until make exits, or under `fifo` the last holder of fd N); its open rows are the audit's once the sandbox is gone (`UX-2043`). A SIGKILL between a vault read and its `acquire` row, or between a `release` row and the write home, loses that one token, as `run`'s does: writing either row on the other side would mint. `UX-1910`: the relay makes a lifeline pipe L before its fork, its write end at fd >= 900 inherited by make and every process make forks. After the reap it reads back the idle copies (never more than it holds), each a token home; with tokens still held and L not hung up it hands them to a detached holder in the lose-not-mint order: the holder forked (stdio on `/dev/null`, every other fd closed but its vault, the pool and L's read end), the relay's `release` for them, `g` on a hand pipe only once that row landed (an `EPIPE` is the holder gone, the tokens lost until the sandbox exit's refund), then the holder's `acquire` under its own pid and start, and the relay exits with make's status. A holder that reads EOF without `g` gives nothing; an `acquire` the ledger refuses keeps the tokens with no row, home by plain writes. The holder runs the attach relay's tail on L `UX-1849`: a make the wrapper reads as `-j1`, on argv or in a `MAKEFLAGS` assignment there, is no relay's: in every mode, `off` too, it is exec'd with each unescaped auth word of MAKEFLAGS turned into `-j1` and every other byte kept, so its own `MAKEFLAGS+=` finds no auth to read again. `BGA_PIN_AUTH` then names the pool (not under `off`, nor one the trust rule refuses): a wrapped make below with no auth and a width past 1, on argv or as MAKEFLAGS' last `-jN`, takes it back as its auth and drops the variable; a wrapped ninja below it is serial. `UX-1933`: the first `acquire` row the ledger refuses is said on stderr, once a process, with the ledger's path, the errno and the width left, unless stderr has no room or is the vault; dtlto says the same. |
| plain make | `jsgate.c` | `UX-2758`: a `make` with no `-jN` reads the vault itself and writes no row. jsgate counts the tokens that make reads from the inherited pool and writes back, each byte and its count with make's fatal signals (`TERM` `INT` `HUP` `QUIT` `XCPU` `XFSZ`) held. Make's handler first puts its signal at default; jsgate puts its own handler there instead, so make's last `kill` of itself, or a second such signal while it waits for its jobs, sends home what it still holds and then ends it by that signal. On `QUIT` make leaves by `exit`, where a destructor sends them home. Under every policy, `off` too. A signal make does not catch (`KILL`, `PIPE`, `USR2`, `ALRM`, `ABRT`, `VTALRM`) still loses them until the sandbox exits, and any signal between make's read of a token and its count loses that one (`UX-3066`). `UX-2045`: musl hands a constructor no argc or argv and answers no `dlsym` for `open64` and `openat64`; there the gate reads `/proc/self/cmdline` and calls `open` and `openat`, 64-bit under musl. |
| `attach` relay | `token.c` | `UX-1853`: `bga-token relay --attach POOL --ctl FD [--done FD] --life FD`, `POOL` `R,W` or `fifo:PATH`, runs the relay's step on a pool a make minted rather than one of its own, signals held as the wrapper client's; the vault is `MAKEFLAGS`' auth, the pool is refused (exit 2) when it is the vault or no FIFO (`UX-2059`: by identity alone, both ends one FIFO, as the gate names make's pool by the write end it seeded; the vault by `trust.h`'s `pair_trusted`: R readable, W writable, R == W only `O_RDWR`, no fd number special), and its inherited `R,W` are closed at once for a description of its own. `UX-1926`: once those refusals pass it writes `r` on done; the gate (`jsgate.c`) waits for it at most `ANSWER_MS` (1000 ms) from its socketpair, and on `e` (the exec's errno), EOF or the deadline fails closed (`UX-1859`): the seed is swallowed and counted, the relay marked gone, and make's stop still armed with no ctl, so make runs on its own slot and counts its seed home from the gate; one line, `bga: jsgate: the gate cannot start; make PID runs on its own slot`. make still advertises its auth over that empty pool: a client of its own that reads it with no implicit slot waits for make's end. ctl sends never wait: a `+` a full ctl refuses is owed, flushed before the next send, before each of make's pool reads and before the stop byte. After `r` make is never ungated: a failed send or done hung up (before a pool read, or at the stop) is the relay gone, said once, the pool's idle copies drained and make's returns swallowed. Each `+` on ctl is one seed byte make wrote: the width is 1 + the ctl bytes read so far and grows while the seed runs, and nothing is fed below width 2. The step is the relay's, offers included (`UX-2672`; lookahead 1, `ceiling` when `BST_TRACE_JOBSERVER_SUBPOOL` says so, else `adaptive`), its rows `make-relay` with `subpool` the attached pool's `dev:ino` and `width` the width at the row. Any other ctl byte, ctl EOF (its writer dead or re-exec'd) or a caught signal is the stop, and nothing is fed after it: the idle copies it holds are read back from the pool (never more), done is closed on the stop byte (on ctl EOF or a signal it stays open until the relay exits), each copy read back is a parent token home behind its `release` row; then (`UX-1910`) each tick one token goes home per copy read back, and the rest once `--life` (L, a pipe whose write end make held until its stop and every process it forked holds) reaches POLLHUP: no process left can hold a copy; while it waits its stdio is `/dev/null`, so it never holds make's output pipe. It exits at none held, a caught signal said once (`<sig>: feeding stops; <n> tokens held until make's children leave`) and re-raised. `UX-1798`: nothing is refilled. The gate waits for done's EOF at most `ANSWER_MS` after its stop byte (on make's fatal path too), says `relay <pid> did not answer the stop in 1000 ms` when it had none at its first look past the deadline, and from that stop on answers make's own reads of its pool, matched by inode in make's pid, with `+` up to its seed and then EOF: make's exit count is the gate's, the relay answering, stopped, dead or late. No trusted vault: `unavailable`, and each ctl `+` goes into the pool as make's own seed byte. `UX-1856`: with a vault and at least one `+` read (`UX-1926`), on every one of those exits, one `attached` row before done closes, naming the make the gate passed in `BGA_JSGATE_MAKE`; a refused append is silent |
| DTLTO distributor | `token.c` | `UX-1651`: `bga-token dtlto [--slots=N] [--cap=N] [--compiler=PATH] JSON`, run by lld 21+ as its `--thinlto-distributor=` (one `--thinlto-distributor-arg=` per word), signals held and forwarded as the wrapper client's. It reads the job file whole (any JSON; `common.args` and `jobs[].args` kept, a malformed one exits 2 naming its byte) and runs `common.args` + `jobs[i].args` per backend, filling an empty `common.args[0]` from `--compiler=` (exit 2 without one). `--slots` (default 1) are the slots lld holds while it waits: a backend each, never written to the pool. Each further backend runs on one token read from the vault, non-blocking, up to `--cap` (default the CPUs); a finished backend's slot starts the next pending one, and a token goes home once none is pending. No trusted auth: `unavailable`, and the slots alone under a `MAKEFLAGS` (a serial make), the slots and the cap outside make. Each token is one `acquire` and one `release` row, `tool` `dtlto`, `tokens` 1, which the audit adds as a relay's. A failed backend stops new starts, the running ones finish, exit 1; a caught signal goes to every backend and is re-raised once they are reaped and the tokens are home. `UX-3180`: with `BGA_LEND` set it asks the lender for a seat before each backend and sends one that gets it to the farm: `trexe --no-wait` on the slot or token (`--submit-ms`, default 30000), then `trexe --operation --wait` on the seat alone. Only a result at rc 0 with every output there and not empty is moved to where lld reads it. With nothing left to start and a slot idle, the last one sent also runs here, its outputs aside until it has won; the loser gets TERM, and KILL after 2 s, as a group; every backend here is one, and writes aside, while the link has a process of the farm's. What nobody waits for is cancelled, 2 s at most. A backend here that fails or a fork that fails, while the link has a process of the farm's, is not the link's failure: it sends no more, ends its clients in 2 s, starts nothing until they and the copies are gone, and runs that backend once more, first. It holds no more tokens for it: backends here and submissions are at most the slots and the tokens held |
| patched scheduler | `bst_scheduler.py`, in bst's own interpreter | `UX-2213`: under `--bst-patch jobserver` each BuildQueue's `Resources` is a proxy over the stock counter. A reservation past the one build in flight (bst's implicit slot) spends a token a release kept, else reads one byte non-blocking from the vault (`BST_TRACE_JOBSERVER`, opened `O_RDWR`), else registers the vault for read on bst's loop and refuses; the reader wakes bst's `_sched` once and is removed. A release keeps its token for the next harvest: a settle queued behind the pending harvest writes every token past `builds - 1` home, at once when no build is left. `UX-2670`: that is the rule up to a floor of builds, `max(2, ceiling // 4)`, which the `Pool` names in `BGA_BST_PATCH_FLOOR` (patched only; popped before bst's CLI; unset, every build is under it). With the floor's builds running, a release writes its token home at once, before the harvest, and a reservation reads the vault only after a grace: the reader is removed when it fires, a loop timer looks again 0.05 s later, each token there at both looks starts one build, and an empty vault arms the reader again. All of that is suspended while the controller's one byte, in the file `BGA_BST_PATCH_SCARCE` names (`lifecycle.py` makes it beside the ticket FIFO; popped before bst's CLI), is not `0` or cannot be read: there is then no floor, as below it. A reservation and a release each read it once. `UX-2760`: `<gate>.waits` (`BST_TRACE_JOBSERVER_GATE`'s path, opened and set to `0` before bst's CLI) is written `1` behind each harvest that refused a build under the named floor (each, as a relay may have lowered it) and `0` behind the next reservation or wake that leaves none, and once no build runs (after `terminate` it may stay `1` until a relay lowers it); no gate named, no byte. `UX-2612`: a wake with no build running does nothing. Each token is one `acquire` and one `release` row, `tool` `bst-scheduler`, `tokens` 1, keyed by bst's pid and start; a release row refused under `BST_TRACE_JOBSERVER_AUDITED` keeps its token for the audit. `UX-2221`: `BGA_BST_PATCH_TICKETS` names the withdraw-ticket FIFO (made by the `Pool` in a 0700 `mkdtemp` directory outside the bind, named only when patched; popped before bst's CLI, opened `O_RDWR`, `O_NONBLOCK` and `O_CLOEXEC`, refused unless a FIFO, with one stderr line and no tickets); a release whose kept token is past need with a ticket readable (`FIONREAD`) sends that token home at once, and every token going home first reads one ticket byte non-blocking after its release row: a byte read destroys the token, none writes it home. A dead bst (SIGTERM's `os._exit`, a crash, kill -9) leaves its open rows to the leak audit, which is why the patch refuses every pool without one (`--jobserver-pool fixed`, `--plan`). `UX-2220`: when `cli()` exits by code with `idle()` (every proxy's held and kept tokens 0), `main` writes one `C` to the fd `BGA_KEEPER_CLEAN` names (`fd:dev:ino`, popped, non-inheritable); an `EPIPE` or `EBADF` is swallowed. `UX-2236`: `clean_fd` writes one `A` on the fd it accepts (armed); `install` wraps `Job.terminate` and `utils._kill_process_tree` (`functools.wraps`, so no digest moves) to set `ended` before calling through, the latter only when its pid still resolves; `C` is withheld once `ended` |
| keeper | `keeper.py`, bga's interpreter (`-I`), the patched launch's outermost argv | `UX-2220`: bst's argv rides in `BGA_KEEPER_ARGV` (chunked, popped). Refuses (exit 2) unless `/proc` is its own pid namespace's; `PR_SET_CHILD_SUBREAPER`, then bst in a session of its own. A bst that never execs gets `D` and exit 127 (`UX-2232`). While bst is unreaped INT and TERM go to bst's group, USR1 (bga's kill step) SIGKILLs it, and any other signal that would end the keeper reaches the group as TERM (`UX-2234`). At bst's reap: exited by code with `AC` read and no signal forwarded -> `D` at once, nothing ended; else every other child gets TERM then CONT once (group and pid, never the keeper's group), `buildbox-casd` once no other is left, KILL to all from +15 s; when `waitpid` answers ECHILD, `K` (C read anything: armed, the tree did not end clean) or `N` (C read nothing: never armed, `UX-2236`), exit without a byte at +45 s. `D` goes on a pipe whose read end only the `PoolController` holds; it exits as bst did. Writes no ledger row |
| `PoolController` | `controller.py` | Owns the pool size. Every 0.25 s writes one control row and moves the pool by at most one token (`add`, `withdraw`). `UX-2221`, patched: a due withdraw (memory PSI, the memory gate's `rss_over_width`, or a CPU cause with own above target) whose vault read is empty writes one byte to the ticket FIFO, at most one out and only with the pool at 1 or more; `UX-2666`: a memory one then waits up to 0.1 s of its tick for a token a make returns; each tick first reads it back - a byte, unspent; `EAGAIN`, the scheduler spent it, and the tick's one move is `withdraw` with `from: ticket`, the posting cause and its reason; a read error turns tickets off. `UX-2670`, patched: each tick ends by writing the byte bst's floor hangs on, `1` while memory binds ([the memory gate's sums](#the-memory-gates-sums)), and its row carries it as `scarce`. `stop` reads back the same way once the tick thread is joined; every 1 s audits leaks unless a `Broker` exists. `UX-2220`: `hold_scheduler(fd)` adds a keeper's latch before bst starts; a latch reads pending, `D` (drained), `K` (killed), `N` (unarmed) or EOF (never), terminal once read; a `bst-scheduler` key is refunded only when every latch is drained, killed or unarmed, read after the tail's second refresh, and the `final` row books a withheld key alive and unvouched (`balanced: null`). `UX-2236`: that refund runs only in `stop`'s audit after both joins, between two `FIONREAD` counts; a delta != `landed` adds the key's tokens to `unwitnessed`, and the `final` row reads `balanced: false` with `unwitnessed: n`. A count that cannot be read adds them to `uncountable` instead: `balanced: null`, `_UNCOUNTABLE`. A verdict that would read false under a latch not drained, with `unseen` (pool - vault - outstanding) above 0 and no surplus, debt or unwitnessed, reads `balanced: null` with `unseen` and the reason `_UNSEEN` (`_UNARMED` when a latch is unarmed and none killed) |
| lender | `lender.py`, bga's own thread | `UX-3182`: with `--jobserver-farm N` under `--bst-patch jobserver`, once the patch's one byte says bst has an execution-service and an action-cache-service. A `SOCK_SEQPACKET` socket, `lend.sock` beside the pool's FIFO; one connection is one compile. It answers a connection with `a` once it hears it, or `n` and a close when it has no room or no descriptor for it (one is kept back to say so). It takes one of N farm tokens, writes `lent`, then puts one token in the vault; when the client hands back it takes the next token out, writes `returned` and answers. A new loan pays the oldest one that waits, and no token moves. A connection that closes with its loan out is `owed`: closed at once, its token `gone`; a tick takes one for it only from a vault that holds more than the pool, the loans out and `extra`. The controller's tick forgives one waiting loan once enough ticks found the vault empty with no loan paid between them; a payment of any kind sets the count to 0, a change of the host's state does not. While fewer cores are busy than `max(1, min(capacity - 1, pool))` and memory has room for one more job, 2 ticks, and 16 with an `extra` out; otherwise (busy, unread, no room, memory PSI over the bound) 16, doubled by each `extra` out, twice at most while so few cores are busy. It is booked as `extra`, and one unread token is taken back a tick |
| lender's seats | `lender.py` | `UX-3180`: `T` on a connection asks for one of the N for a link's backend. `g` at once when no compile waits for one and loans at work and seats are under N, else `n`. No token moves. The seat is its connection: it ends when that closes, which the distributor does once the action is over or its cancellation is. `B` before that says that the farm's result was no good. The distributor keeps 8 descriptors free of seats |
| lending client | `token.c`, `client/farm/recc` | `UX-3182`: `bga-token lend -- recc CC ...`. recc gets a private pipe as its jobserver; its byte there says `Execute()` starts, and the client asks for the loan. It writes no token and no row, and holds no descriptor of the pool. A signal goes to recc and the client ends as recc does, or of that signal after 2 s, its token owed; recc's own death by a signal is the client's too. A connection that got no `a` in 3 s is given up. Exit 101 or 102 from recc compiles here once the token is back, only where the project set `RECC_FALLBACK_TO_LOCAL` |
| `Broker` | `broker.py` | Needs `--plan`. Every 0.1 s moves what the vault holds into the proxy FIFO of the running element with the least slack, drains a proxy when its sandbox exits, and is then the sole auditor of wrapper holders. `UX-2083`: that exit pays no token a live holder of the proxy has (a pid of this namespace, its row down before the drain): it waits, `unclaimed`, for the holder's release or death, the next sandbox of the element (which is lent it), or the stop. `UX-1831`: a byte drained while the ledger cannot be read, that could be a give-back, waits as `undecided` for the next good read, which books it as given back or as a mint; the stop reads once more and calls the rest a mint. `UX-2730`: an exit whose ledger read fails closes, at the next good read, only holds whose acquire row lies within the file's size at that exit (what was read by then, if the size cannot be). `UX-2613`: an element with tokens out when the ledger was cut is in doubt until each is home: its exit pays nothing before the stop, and the element's next sandbox is lent what is out, and a byte within what is owed is that token, not a mint |
| leak audit | `PoolController.audit_leaks`, `Broker._audit_wrapper_leaks` | Finds an `acquire` row with no `release`, `leaked` or `closed` row whose holder is gone, and writes the tokens back. `UX-2043`: a `make-relay` row's holder is its sandbox (`inv`), not its pid: the copies it fed run on after it, so its tokens come back once the sandbox is gone; a relay with no numeric `inv` is judged by its pid, and one alive in this pid namespace keeps them |
| `PoolShutdown` | `shutdown.py` | The one stop order: controller, then broker, so every writer of the vault has stopped before the last `final` row counts it |

A holder is keyed `(pid, inv, pidns, start)`: a pid is unique only inside its
sandbox's pid namespace, so `inv` (the invocation) and `pidns` travel with
every row that opens or closes it. `UX-1534` (version 5): `start` is the process's
`/proc/<pid>/stat` starttime, which `_common.sh` reads for `$$` and passes as
`BGA_TOKEN_START=<pid>:<start>` to the `bga-token` it execs in that pid (another pid's is ignored); a pid and namespace
both recycled are another holder. `/proc` reads a starttime on its reader's time namespace's
clock, so the writer and the auditor each subtract their own `/proc/self/timens_offsets`
boottime offset: every `start` is on the initial namespace's clock (an offset of part of
a tick: no `start`, and the auditor cannot tell). A row without `start` (no `/proc`) keys
`(pid, inv, pidns)`. A holder is gone when `kill(pid, 0)`
finds no process (or finds a zombie, state `Z`, which holds no token; for a `make-relay` row that is not enough, `UX-2043`), or a host
holder's pid answers with another `start`, or its
sandbox invocation is gone, or its fully inventoried namespace no longer lists
it; any other answer is "cannot tell" and nothing is refunded.

## The ledger

One JSONL file per capture, `<output>.jobserver_ledger.jsonl` (`BST_TRACE_JOBSERVER_LEDGER`
in the sandbox). Every actor appends to it; a failed append (full disk) costs
the row, never the build. Two shapes share it. Beside it, `<ledger>.acquires` gets one byte per `acquire` row
that landed, appended by its writer (`token.c`, `tools/jobserver/`) after the row; a refused byte reads low, never
as an erasure (`UX-1643`).

### Framing

Every writer of the ledger and the decisions file (`token.c`, `_common.sh`,
`tools/jobserver/`, `bwrap_shim.py`) writes a row as `\n{...}\n` in one `write`, and reads nothing first. A
row is written iff that write got through its closing `}` (`n - 1` of its `n` bytes or more); a
shorter one is refused. A refused row is a strict prefix of one JSON object, which never parses, and
the next row's leading newline isolates it, so a refused row is never read and a written one always
is. Blank lines are framing, skipped by every reader. A last row with no newline is read once it
parses (it was written); a torn one waits for the next row's newline. bash line-buffers, so
`_common.sh`'s row leaves it as two writes, its leading newline alone, and another writer's row can
land between them: objects side by side on one line are each a row. A row `_common.sh` writes
never carries tokens (`"tokens":0`): a torn frame between its two writes can glue and lose it,
and that costs the row alone (`UX-1536`).

A row is UTF-8 where its writer can make it so. `token.c` and `_common.sh` write a string's bytes
above `0x7f` as they are (the build sets `BST_TRACE_ELEMENT`, and it need not be UTF-8); `tools/jobserver/`
and `bwrap_shim.py` hold the same bytes as a `surrogateescape` str and write it JSON-escaped
(`\udcff` for `0xff`). So every reader reads bytes, splits a line on `\n` alone and decodes it with
`surrogateescape`: a written row is read whatever bytes it holds, one element's bytes read as one
str whichever writer wrote them (the holder key, the plan's and the decisions' `element`), and a
row cut inside a character still never parses. A str read so is written back through `json.dumps`'s
default ASCII escape, never encoded strictly. `_common.sh` escapes `"` and `\` and writes a control
character as `?`.

### Controller actions

A control row has no `event`: `t_us`, `busy_cores`, `psi_some10`, `psi_mem10`,
`pool`, `action`, `cause`, `reason`, `own`, `target`. `action` is one of four, written by
`PoolController.tick`; `cause` is one of the closed set below and `reason` is its free text (it embeds numbers).
`UX-3742`: from the second row on, the sample that the tick before took once its row was down: `mono_s` (`CLOCK_MONOTONIC`), `vault` (the
tokens readable then, `null` when uncounted) and `out` (the pool and the farm's loans less `vault`: what clients held).

`UX-2140`: `own` and `target` are read at the tick's start (after a ticket's booking), `null` when unknown; a
booked ticket's row also carries `from: ticket` (`UX-2221`), a patched pool's `scarce` (`UX-2670`). `UX-3040`: a row whose cause
is the gate's own sum (`rss_over`, `rss_over_width`, `rss_unsettled`) carries `beside` and `job_bytes`, the element and job that sum was made of:
the live one with the largest job seen, the one with a job above its finished ones (`rss_unsettled`), or, for a shortage of the last minute,
the largest running then; and `rss_over_width`'s `reason` names both; a booked ticket's row carries the pair of the tick that posted it. Under `--bst-patch jobserver`
`own` is `pool + 1` (every job the pool's clients run is a token or bst's floating slot) and `target` is
`capacity`. Otherwise `own` is `pool` plus the live unpinned sandboxes and `target` is `min(capacity, the sum of
their max_jobs)`, from the decisions file: a row is live when its `pid`'s starttime, less this process's boottime
offset, is its `start`; any unparseable row, a non-int `pid`, `start` or `max_jobs`, an unreadable boottime offset
or a `decisions.unrecorded` file makes both unknown. A CPU cause (`cpu_psi`, `busy_over`) withdraws only while
`own > target` or own is unknown, else it holds `outside_load`. With no `Broker`, a memory gate, `own < target`, a
vault that reads 0, two such ticks in a row (the count resets on any tick that does not reach the check) and no
memory PSI over and no memory withdraw within the quiet window, one token goes in as `own_demand`. The window
starts at `REVERSAL_TICKS`, doubles up to 64 ticks when a memory withdraw lands within it after an `own_demand`
add, and halves after a full window with no memory event.

| Action | Meaning |
|---|---|
| `hold` | Nothing moved: in band, a streak under two, vault full, tokens idle, memory withheld, or the pool at its floor |
| `add` | One `+` written to the vault; `pool` rose by one |
| `withdraw` | One token read back and kept; `pool` fell by one |
| `withdraw_held` | A withdrawal was due and every token was held; nothing moved |

### The memory gate's sums

`MemoryGate` (`memory.py`, `UX-2610`'s Decision) asks two questions of `MemAvailable` (or the tightest cgroup's
headroom). Under the patch a decision row is live while its `pid` has its `start`.

- **Stock.** One more token fits when the largest job of any live element, running or finished, times `pool`, the live
  elements, the one added and one in reserve, is within what is free plus what the build holds; no token is added while a
  live job is above every finished one of its element. The pool is over when, every live job settled, the same sum
  without the added token does not fit; only unread tokens are taken.
- **Under `--bst-patch jobserver`** a build's token is its make's implicit slot, so `pool + 1` jobs run. A tick is short
  when less is free than one more job like the largest running, at most 3 GiB. The pool is over when a short tick of the
  last 60 s, with only its `pool + 1` largest jobs, would be short again in what is free plus what the build holds now. A
  memory withdraw with an empty vault posts its ticket and waits 0.1 s for a token a make returns (`UX-2666`). An unread
  token costs no build and goes sooner: when the stock sum at one implicit slot does not fit, every live job settled,
  each slot taken at the largest job seen or 4 GiB (`--jobserver-slot-memory`), whichever is less, one of
  them at the largest, every other running job past that at what it holds, and the whole never above every slot at the largest (`UX-2667`).
- **Who gets a freed token while memory binds** (`UX-2670`). Past bst's floor a freed token rests in the vault for up to
  two graces, then usually widens a running make. That is wrong twice while memory binds: the make may be the giant whose
  jobs do not fit, and the gate may take a resting token as unread. So the controller writes `1`, and bst starts a build
  with every token, as before the floor. Memory binds while `pool + 2` of the largest job a live element has shown do not
  fit; from memory pressure until every element that ran then has ended; and from a memory withdraw until the pool is as
  wide as before it, or two minutes in all went by in which a return wanted only builds: no large job grew, the add's
  sum fit, and over half of `pool + 1` builds ran (`UX-2658`). An unread token is taken only once the byte has said `1`
  for a tick.
- **What lets one more in, under the patch.** No token is added while two jobs, each the largest running or the largest
  seen up to 4 GiB, whichever is more, pass what is free, or the pool one wider is over.
  New width also needs `pool + 3` slots, sized as the unread token's sum above (`UX-2667`), to fit and no live job above every finished one of its element. A token
  that was taken comes back a minute after the pool last moved though such a job runs, if `pool + 3` fit, none is past 512 MiB, and
  since that move `pool + 1` builds ran at once (`UX-2664`). Under a cap, `active_file` counts as free.

### Controller causes

`CONTROLLER_CAUSES` in `controller.py` is this set. The report counts rows by `(action, cause)` in
`jobserver_pool.decisions`, with `reversals`: a move against the previous move's direction within
`REVERSAL_TICKS` (4, one second) control rows.

| Cause | With action | Meaning |
|---|---|---|
| `no_sample` | `hold` | no CPU sample yet |
| `in_band` | `hold` | busy cores within the band |
| `pool_floor` | `hold` | overloaded with an empty pool |
| `streak` | `hold` | underloaded, fewer than two samples in a row |
| `tokens_idle` | `hold` | underloaded, but tokens sit unread in the vault |
| `rss_unsettled` | `hold` | memory gate: a running job's peak not yet settled; under the patch, unless a token that was taken may come back (`UX-2664`) |
| `rss_over` | `hold` | memory gate: one more job would not fit |
| `vault_full` | `hold` | the vault took no token |
| `vault_refused` | `hold` | the vault write failed |
| `underload` | `add` | two samples below `capacity - 1` |
| `memory_psi` | `withdraw`, `withdraw_held` | memory pressure over its bound |
| `cpu_psi` | `withdraw`, `withdraw_held` | CPU pressure over its bound |
| `busy_over` | `withdraw`, `withdraw_held` | busy cores above `capacity` |
| `rss_over_width` | `withdraw`, `withdraw_held` | the width already out does not fit the memory; held only under the patch, where it posts a ticket (`UX-2660`) |
| `outside_load` | `hold` | a CPU cause, but the pool's own load is within its target (`UX-2140`) |
| `own_demand` | `add` | own below target, the vault empty two ticks in a row, the gate passed (`UX-2140`) |

### Event rows

Every other row has an `event`. `t` is `time.time()` in Python,
`clock_gettime(CLOCK_REALTIME)` in `token.c` and `date +%s.%N` in a row the
shell writes (`date +%s` when that is not a number, `0` when neither is);
`tokens` is a count of bytes. A `shortfall` field is present only when a refill landed fewer tokens
than it owed. A wrapper row always carries `inv` and `pidns` (possibly empty);
a `leaked` or `closed` row from `tools/jobserver/` carries each only when non-empty.

| Kind | Writer | File | Fields |
|---|---|---|---|
| `acquire` | wrapper client, relay, DTLTO distributor, patched scheduler | `token.c`, `bst_scheduler.py` | `tool`, `pid`, `tokens` (bytes read, possibly 0), `t`, `inv`, `pidns`, `start` (when read), `fifo` (the `dev:ino` of the FIFO its vault read, `UX-1721`), `element`, `want`, `got`, `wait_s` (below). Opens a holder. A relay's (`tool` `make-relay`) also carries `subpool` (its pipe's `dev:ino`, an `attach` relay's the pool it was given), `width` (N; an `attach` relay's at the row, seed + 1) and `held` (the most tokens it has held at once, `UX-3920`), `tokens` 1: its rows under one key add, its holder the sum still open; a DTLTO distributor's (`tool` `dtlto`) are one token each too, without a `subpool`; the patched scheduler's (`tool` `bst-scheduler`) are one token each, `inv`, `pidns` and `element` empty (the slot floats), no wait fields |
| `release` | wrapper client, patched scheduler | `token.c`, `bst_scheduler.py` | the `acquire` fields; `tokens` is what the helper holds at exit (the scheduler's: 1, closing its newest hold). Written before the bytes go back; closes the holder |
| `unavailable` | wrapper client, relay, DTLTO distributor | `token.c`, `_common.sh` | the `acquire` fields; the auth was not a pool the helper trusts, or the wrapper found no `$BGA_TOKEN`: the tool runs on its implicit token; a relayed make's `-jN` is dropped instead, the auth kept, so it joins the pool uncapped (`UX-1560`) |
| `attached` | `attach` relay, a relay below another | `token.c` | the `acquire` fields less `start` and `fifo`, `tokens` 0, `subpool`, `held` and the final `width`, and `make` (`pid:start:t[:r,w]`, `BGA_JSGATE_MAKE`); written only when a vault fed the pool. A wrapper relay below another writes one at its end, with `start` and no `make`, to `BGA_ATTACHED` (`UX-1844`). Moves no token; `pool_escapes` reads the pool as inside below that make image alone (`UX-1856`) |
| `alone` | the gate | `jsgate.c` | `tokens` 0, `make`, `subpool` and `element` as `attached`, `width` 1: the gate had no pool to feed this make from, so it runs one job. Moves no token; `pool_escapes` names no such make (`UX-3921`) |
| `client` | the gate, in make or ninja | `jsgate.c` | `tokens` 0, `make` (`pid:start:t`), `subpool` (here the shim's own pool), `element`, `width` 1 and `at_ns` (`CLOCK_MONOTONIC`): its first touch of the pool the shim injected, a token read, a wait or a refusal. Moves no token (`UX-3742`) |
| `client_end` | the gate, in make or ninja | `jsgate.c` | the `client` fields, `end_ns`, `held_ns` (its tokens added over time), `held_max`, `wait_ns` (the time in its wait for a token with a job ready; `null` in a make with no `pselect`). Written as the process leaves or runs itself again; a killed one leaves its `client` row alone. Moves no token (`UX-3742`) |
| `grant` | `Broker` | `broker.py` | `element`, `tokens`, `t`: tokens landed in the element's proxy |
| `memory_withheld` | `Broker` | `broker.py` | `element`, `tokens`, `mem_available`, `peak_rss`, `reserved`, `t`: a grant refused for memory |
| `drain` | `Broker` | `broker.py` | `element`, `tokens`, `t`, `shortfall`: the first refill of a proxy's unspent tokens to the vault |
| `repaid` | `Broker` | `broker.py` | `element`, `tokens`, `t`, `cause`: a later landing of a refill whose first attempt fell short |
| `closed` | `Broker` | `broker.py` | `element`, `tool`, `pid`, `tokens`, `cause` (`sandbox_exit`; `foreign_fifo` from the audit, one row per leading run of one source on a key: a zero-token hold rides the run after it, `UX-1834`), `t`, `inv`, `pidns`, `start`, `seq`, `of`: closes a holder the exit refund already paid, or one that drew from no pool of ours (`foreign_fifo`, never refunded): the pool its `fifo` names decides (`UX-1721`, `UX-1835`), a row without one its own `element`, else its pid in the trace's map (a host pid); on one key an untagged hold closes only behind older untagged ones of the same sandbox, as every reader closes them oldest first. After a decisions restart, or while the exit's missing tokens are `unclaimed`, it waits for that refund to commit (`UX-1663`); a live holder's hold stays open until its release, its death or the stop (`UX-2083`) |
| `leaked` | leak audit, `Broker` | `controller.py`, `broker.py` | `pid`, `tokens`, `t`, `inv`, `pidns`, `start`, `seq`, `of`, `shortfall`, and by writer: controller audit `tool`, no `element`; broker audit of a running element's holder `element`, no `tool`; broker audit of any other holder `tool`, `element: null`; sandbox exit `element`, `pid: null`, no `tool`. Refilled tokens of a holder that never closed; a proxy's run goes back into it only while its element runs and has never exited, or was lent that token by a claim (`UX-2083`), else an exit pays it and the run is `closed` (`UX-1832`) |
| `surplus` | `PoolController`, `Broker` | `controller.py`, `broker.py` | controller: `tokens`, `pool`, `t`, once per growth; broker: `element`, `tokens`, `t`. Tokens that exist beyond what was lent: minted by a client, never absorbed |
| `shortfall` | `Broker` | `broker.py` | `tokens`, `t`: tokens read off the vault that it refused back, held and sent again |
| `claimed` | `Broker` | `broker.py` | `element`, `tokens`, `t`: tokens a drain found missing from the proxy, lent again to a sandbox of the element whose row was read after it; unclaimed after one more decisions read with none live, they are a gone holder's `leaked`, less what a live holder of the proxy has (`UX-2083`) |
| `decisions_unread` | `Broker` | `broker.py` | `polls`, `markers`, `t`: the decisions file unreadable for `polls` polls in a row; the `markers` listed are applied without their rows from then on |
| `malformed_rows` | `Broker`, `PoolController` | `broker.py`, `controller.py` | `file` (`decisions`), `rows`, `t`: complete lines of that shim file that are no JSON object - a short write's remnant joined to the next row, both lost; `file: ledger` (`UX-1536`), once at stop by the verdict's owner: ledger lines the holder tail lost, a newline-free run past 1 MiB among them |
| `lent` | lender | `lender.py` | `UX-3182`: `loan` (its number), `out` (loans out with it), `element`, `inv`, `queued_s` (its wait for a farm token), `t`. In the ledger before its token is in the vault |
| `returned` | lender | `lender.py` | `loan`, `out`, `waited_s` (from the hand-back to the token), `paid_by` the loan that took its token over, `refused` when the vault did not take its token, `t`. Closes the loan |
| `forgiven` | lender | `lender.py` | `loan`, `out`, `waited_s`, `t`: closed with no token back; `extra` rose by one |
| `owed` | lender | `lender.py` | `loan`, `out`, `waited_s` when it was handed back, `t`: its client left with it out; `gone` rose by one |
| `seat` | lender | `lender.py` | `UX-3180`: `out` (loans and seats out with it), `element`, `inv`, `t`: a link's backend may go to the farm. A `lent` row's `out` counts seats too |
| `seat_end` | lender | `lender.py` | `out`, `element`, `inv`, `away_s`, `bad` true when the backend was compiled here after all, `t`. A lender that stops leaves the last ones out |
| `farm_fault` | lender | `lender.py` | `element`, `inv`, `t`: a client said the farm failed its compile and it does not fall back, once a connection. `bst_farm.py` words the element's error by it, and decides nothing by it: every failure bst would record of an element that may use the farm is a `SandboxError` |
| `farm_here` | farm hooks | `bst_farm.py` | `element`, `root`, `t`: `element` ran a command on this host, its compiles free to go; `root` is the name a client in that directory puts in its own rows' `element`. Once a pair |
| `farm_whole` | farm hooks | `bst_farm.py` | `element`, `why`, `t`: this host cannot build it, so bst sent it to the farm whole |
| `error` | every worker loop, `PoolShutdown` | `_io.py`, `shutdown.py` | `loop` (`pool`, `audit`, `broker`, `lender`, or `<loop>-stop`), `error` (cut at 200 characters), `t`, `repeats` when the same error recurred |
| `final` | `PoolController`, `Broker` | `controller.py`, `broker.py` | the books at stop, below |

`UX-1517`: an `acquire` from `token.c` carries its wait. `want` is the tokens it asked for (`--cap`; a relay's 1),
`got` the tokens read (`tokens`), `wait_s` seconds on `CLOCK_MONOTONIC`, one clock across sandboxes: `run`'s
from its first poll of the vault to the read that took them, or to its deadline (`BGA_WRAPPER_ACQUIRE_MS`) with
`got` 0. A process stopped (`SIGSTOP`) while it waits counts the stopped time too, past its deadline if need be:
the clock runs while it does not. A difference below 0 (a clock gone back) writes none of the three: the wait
is unmeasured, never 0 s. A relay's `wait_s` is refill latency, not a client's wait: from the first 10 ms
step that found its pipe dry and took nothing to the step that read the parent token, whether or not make wanted
a token then, reset when a token comes back into the pipe, not when its row was refused; a relay writes a row only for a token it read, so its
`got` is `want`. A DTLTO distributor's runs from the first poll that found a backend pending and every slot busy to the read that took the token. Only the difference is recorded, never the two instants. The wait of a native `make` or
`ninja` on the FIFO is in no `acquire` row: its `client_end` row has it as `wait_ns` (`UX-3742`), and `jobserver_slots` adds it up. The report's `jobserver_waits` publishes per element `waits` (the clients')
and `refill` (the relays' rows, those with a `subpool`), each the p50, p95 and max `wait_s` and the share of
acquires with `got < want`; the broker's `final` row carries `proxy_empty_s`, per running element the seconds
its proxy read empty after the grants at both ends of a 0.1 s tick, an endpoint estimate as `vault_empty_s` is:
what happens between two ticks is unobserved, and an empty proxy no client wanted reads the same as one a
client waited on.

A `leaked` row from a sandbox exit has `pid: null` and never closes a
holder; the audit's `leaked` row repeats `inv`, `pidns` and `start` so it closes the
`acquire` rows it refunds - a relay's or a DTLTO distributor's one-token rows as many as its `tokens` cover. A `shortfall` field on `leaked` leaves the rest owed.
`UX-1533`: `seq` on a `leaked` or `closed` row is the ledger's count of `acquire` rows through the newest one it
closes; an `acquire` of its key past that count, read after the audit judged the holder, stays open.
`UX-1552`: a key's open `acquire` rows are holds, oldest first; `release` closes the newest, and a `leaked` or
`closed` row, among the holds whose `acquire` carried its `of` element (every hold, on a row without `of`), the
oldest its `tokens` cover through its `seq`, at least one (a `shortfall` closes all of them
and leaves that much owed). The rest stay open, read as a leak, in the audit and in `bga analyze` alike. A
sandbox exit writes one `closed` row per `element` its holds on a key carried; an audit refunds a key's holds of
its newest hold's `element` alone, so a reused key never sums one sandbox's holds into another's refund.

## The shim files

Beside the ledger, a shim writes two things the `Broker` reads; its JSONL file is framed as the ledger
is and read in written rows only, from where the last read stopped, so a row still being written waits for
the next poll; a complete line that is no JSON object is skipped and counted in a `malformed_rows` row.
`UX-1545`, `UX-1645`: a reader keeps the file's `(st_dev, st_ino)`, its offset and the last 64 bytes it read,
and starts again from byte 0 when the file is another inode, when it is shorter than the offset, or when those
bytes are no longer where it read them - so a file truncated and written past its old length is read from the
top. A line already applied is not applied again: the reader keeps a digest of each line it applied across the
restart, so only rows the earlier read never took are new (an identical line written twice counts twice).

| File | Where | Writer | Content |
|---|---|---|---|
| decisions | `BST_TRACE_JOBSERVER_DECISIONS` | `bwrap_shim.py`, before `bwrap` runs | one row per sandbox: `element`, `max_jobs`, `decision`, `kind`, `policy`, `pid` (the shim's), `nonce` (16 hex digits, the sandbox's own), `start` (the shim's own `/proc/self/stat` starttime: a later holder of its pid is another process; `UX-2140`: a row that does not land touches `<decisions>.unrecorded`), `wheel_scrubbed` (`UX-3771`: true where a wheel's make takes a pair and Python would close it, so the shim gave it none; absent otherwise), `build_root` (`UX-2187`: its first `--dir` as `build_root_key`, the non-empty segments joined by `/`, `null` with none); the `Broker` notes the element running unless `decision` is `pinned`. `element` is the shim's own spelling, read from `--dir`, and the live file keeps it; the copy the report reads (`jobserver_decisions`) is re-keyed by the host from the pre-build `bst show` over every target, whose `%{vars}` give each element's work directory (`cwd` when it has one, else `build-root`, under `command-subdir`) - `{key: [full names]}`: `dir_tag` is the shim's spelling; `element` is the full name a root one element owns, else `null` with `candidates` the owners (a shared root) or `[]` (a root the show did not list, or no `build_root`); `kind_mismatch` is `true` when the row's kind is not the show's for its element; a show that produced no roots leaves the rows as written with `qualified: false` |
| `<element>.<nonce>.done` | `BST_TRACE_PROXY_DIR` | `bwrap_shim.py`, after `waitpid` | empty; `<element>` with `%` and `/` written `%25` and `%2F`, `nonce` its decision row's; the `Broker` drains the element's proxy once no sandbox of it is live - a marker, or a dead `pid`, ends one |
| `jobserver_memory_gate` | `BST_TRACE_JOBSERVER_GATE`, named only when a `PoolController` runs | `PoolController`, every tick | `green` or `red` (a memory cause this tick, memory PSI over, or one more job would not fit; on a `--plan` build the gate's RSS reading takes the plan's peaks as finished ones); read by an `adaptive` relay, which borrows only on a fresh `green` - an absent or older file reads red |
| `jobserver_memory_gate.waits` | the gate's path plus `.waits` | the patched scheduler; a relay, `0` only | `1` while a ready build under its floor waits for a token, else `0` (`UX-2760`); read by every relay whose rows are booked; absent, nobody waits |

## Auth styles

A client learns the pool from the last `--jobserver-auth=` or
`--jobserver-fds=` word of `MAKEFLAGS` before any `--`; a word of 512 bytes or more is no pool (`UX-1516`).
A word ends where make ends one: at a space or a tab that no backslash escapes, so nothing inside a value is a switch, and a
relayed make reads every byte its parent wrote but for the auth words and the width (`UX-3661`).

| Style | Form | Client reads it by |
|---|---|---|
| `fifo:` | `--jobserver-auth=fifo:PATH` | opening `PATH` read-write; trusted only when it is a FIFO and the opened file is that one (`st_dev`, `st_ino`) |
| `R,W` | `--jobserver-auth=R,W` | the inherited descriptors, trusted only when both are one pipe (`st_dev`, `st_ino`); `R` reopened read-write through `/proc/self/fd`, a description of its own. With `/dev/fd` unusable the make wrapper asks `bga-token check`, or says the pool is unchecked when there is no helper (`UX-1560`) |
| `--jobserver-fds` | `--jobserver-fds=R,W` | the same pair as `R,W`, the spelling of make below 4.2 |

A value no check trusts is not a pool: the helper writes `unavailable` and
the tool runs on its implicit token. `bga-token check` (`bga jobserver doctor`, `UX-1516`) runs the same
check, names the first refusal, and reads the vault's count without taking a token. `bga capture run --jobserver-auth` picks
`fd`, `fifo` or `auto` (the default; it resolves to `fd`, and to `fifo` for a make or autotools element whose make is
4.4 or newer, `UX-1862`) for the build, and `public: bga: jobserver-auth:` overrides one
element (`off`, `fd`, `fifo`, `flto`; `docs/guides/jobserver.md`).

### The injected pool

`UX-1855`: a trusted auth is a pool, not necessarily the one the vault lent. Beside the ledger the shim sets
`BST_TRACE_JOBSERVER_POOL=<st_dev>:<st_ino>` of the FIFO or pipe its injected `MAKEFLAGS` names (a `fifo:`
path read at its host path under the trace bind, an `R,W` by `fstat`; a bind keeps both numbers). `run`,
`relay` (`--attach` too) and `dtlto` write ledger rows only when their trusted auth is that pool, compared by
`dev:ino`, never by the auth's spelling: make 4.3 that resets to a forced `-jN` mints a new pipe and hands its
children `--jobserver-auth=3,4`, the spelling its own parent's pool had. Any other pool is one a make minted,
whose bytes are copies: the client takes and returns them as before, writes no row, and the audit refunds none.
A value that is no `dev:ino` matches no pool. With the variable unset or empty (an older shim, a test harness)
every trusted pool books, as before `UX-1855`. A shim whose auth names no FIFO or pipe unsets the variable, so
an outer sandbox's value never survives, and says so on stderr.

### The pool's name

`UX-1844`: a command-line `MAKEFLAGS`, a stripped environment or a `-j1` pin hides the auth from a make below. So the shim also sets
`BGA_POOL=<dev>:<ino>:<path>`, the path the FIFO's in the sandbox, only when that FIFO is the pool it injected, else it unsets it. A
wrapper relay sets it to its own pipe, `/proc/<relay>/fd/<n>`, as its subtree's tokens are its own. jsgate opens it when no word
of `MAKEFLAGS` names a live pool, and the `make` wrapper joins it for a make with no auth and an argv `-jN` (not under `off`, nor beside a
`MAKEFLAGS=` word that may give a width). The inode decides, never the path: a name that opens nothing or another file fails closed
under the gate, the minted seed swallowed, one job, one line on stderr; a wrapped make with no gate then keeps its own width.

`UX-3783`: make's argv `-jN` drops the inherited jobserver, then a command-line `MAKEFLAGS` makes 4.3 and 4.4 read the auth again and run
with no limit. Where argv surely sets a width jsgate blanks the auth before main, in `MAKEFLAGS`, `GNUMAKEFLAGS` and any argv word that
assigns either, no length moved: the injected pool's always, another make's where argv or `MAKEFLAGS` assigns make's flags or a
name with a `$`. The pair's fds become close-on-exec. This runs under `off` too.

## Pool escapes

The hook writes the auth a process inherited on its START line, `jsauth=<word>[@<dev>:<ino>]`: the
last `--jobserver-auth=` or `--jobserver-fds=` word of `MAKEFLAGS` before any `--` (the word the helper judges), and the FIFO's device and inode
when the `fifo:` path, or both fds as one pipe, resolve. A process tree's root carries the injected
auth; a root with none was injected nothing, and nothing under it escapes. A process is under a
**foreign** pool when its `dev:ino` differs from the root's (both resolved), else when its word differs
from its nearest ancestor's that resolved; make 4.4's `-2,-2` (fds closed for a plain recipe) is no
pool, and a `9,9` re-export of the same pipe is the same pool. An **escape** is the process that minted
a foreign pool, or a make whose argv carries `-jN` (N > 1) or a bare `-j` (its children get no auth)
beside the root's auth, its last `-j` read as the `make` wrapper reads it (clustered `-kj4`, `-C -j8` a directory), or
a driver with no jobserver client (`samu`, `samurai`) that ran a child beside it (`UX-1549`), each row's `reason`
saying which (`own pool`, `no jobserver client`). `tools/native_trace/pool_escapes.py` classifies; the Plane 2 report's
`jobserver_escapes` names each per element with its width (argv's N, `unlimited`, else unknown), its
parent, its subtree's CPU and a saving bound; with no N, `width_used` is the most jobs seen at once (the children
of a driver named `make`, `gmake`, `ninja`, `ninja-build`, `samu` or `samurai`, each to its subtree's last END; a
recipe shell is none while a driver under it lives, its slot that one's implicit token, but its own other children
beside that driver are jobs, `UX-1556`), and `longest_job_us`, its longest childless process inside its life (`UX-1566`). The reader streams: each
sandbox's STARTs, ENDs and execs are swept in time order 1 s behind its newest line into live counters (a process's
slot and driver cover, each ancestor's jobs and leaves at once), and a dead subtree is released into its parent's
sums, so it holds the live processes, not the run's (`UX-1565`). A process with no END yet counts once the log
decides it (its END, a child, or a descendant's END); a late child of a released process finds its ghost. make 4.4.1 and 4.3 print `-jN forced in submake:
resetting jobserver mode.` (or `in makefile`); 4.2.1 prints `-jN forced in submake: disabling jobserver
mode.` and keeps a Makefile's `MAKEFLAGS += -jN` in the pool (`UX-1542`); over the injected pool `jsgate.so` leaves the
line out (`UX-2758`). A relay's pipe, the `subpool` of
its ledger rows, is inside the pool at its rows' `width`, or at `held` and make's own slot where that is more
(`UX-1543`, `UX-3920`); so is the pipe a relay's make child
carries, read off the processes (the static relay keeps the `make` wrapper's START, `-jN` and all), so a relay
that wrote no row - none acquired, every row refused, or nested under a relay - is inside it too. A
Makefile's own `MAKEFLAGS += -jN` is inside when the gate's attach relay fed that pool (`UX-1856`), its plain recipes too when make closed
the pool's fds and re-exec'd itself (`UX-2044`). Still escapes:
a static or renamed make, an `LD_PRELOAD` reset, a relay killed before its row. Still read as inside: an ungated
pipe on its gated parent's fd numbers.

argv is read off the START's `cmd=` as the hook framed it (`UX-1554`): `argv=whole` says the words are joined by
one space with a byte that is whitespace, a control or `\` written `\xHH`, so `NINJAFLAGS='-v -j8'` is one word;
`argv=cut` says the line ran out (8 KB) and `argv=unread` that `/proc/self/cmdline` would not open, and either
reads the width as unknown. A cut `make` wrapper with a new pipe below it is a relay, and a process on a relay's
pipe is never an escape by its argv. A line with no `argv=` (a capture before it) is split on whitespace. Each
escape row's `argv` says which: `whole`, `cut`, `unread` or `unframed`.

## The conservation invariant

Name the tokens: `V` in the vault, `P` in the proxies, `H` held by live
clients (a relay's `H` is the tokens its open `acquire` rows name), `U` read off the vault and not yet sent back, `D` owed by an exited
element and not yet refunded, `O` owed for dead holders. After every step:

```text
V + sum(P) + H  <=  pool  <=  ceiling - 1
```

With a farm (`UX-3182`) read `pool + L + X + G` for `pool` in this section: `L` the loans out, from a `lent` row to its `returned`,
`forgiven` or `owed` row, `X` the forgiven ones not yet taken back (`extra`), and `G` the tokens of clients that left (`gone`), which may live on
in another make or be lost with a killed one. Control rows and the controller's `final` row then carry `loans`, `extra` and `gone`, and a lender that failed leaves `balanced: null`, its `unknown` naming the loans out.

At quiescence the sum is equal, `V + sum(P) + H + U + D + O == pool`. An
`acquire` the ledger refused opens no holder: the helper writes its bytes back
itself, so no term counts them. No token is minted (`surplus` names one that was) and none is lost without a
row. A relay keeps its own books after every step: bytes read from the parent == bytes given back + the
tokens its open `acquire` rows name, less at most one token a SIGKILL caught in one of its two one-syscall windows; the bytes in its pipe are copies, never pool tokens. An `attach` relay is a holder like it; it refills nothing: make counts its seed home from the gate (`UX-1798`). `UX-1910`: a stopped relay gives a parent token home once, against a copy read back or after its lifeline hangs up, so copies out of its pool never exceed the tokens it holds while a process its make forked lives; a `relay N`'s hand-off holder holds them under its own rows the same way. `UX-2213`: the patched scheduler keeps the same books, losing at most one token, never minting, to a death between a vault read and its `acquire` row or between a `release` row and its write; a dead bst's open rows are the audit's. `UX-2220` (version 8): its bound, 1 + its tokens + the clients' `<= ceiling`, holds however bst dies: the audit refunds a `bst-scheduler` key only once bst's pid is gone and every keeper so far has written `D`, read after the tail's second refresh. A keeper that dies or gives up without `D` leaves bst's tokens unrefunded and the `final` row `balanced: null` (lose, never mint). `UX-2236`: a plain make's tokens no row names, lost with a tree that did not end clean, read `balanced: null` with `unseen`; a shortfall with every latch `D` still reads false (`UX-1643`). The bound is per live bst: a second bst under one pool (a restart while the first's orphans drain) runs its own implicit slot beside them. Nothing moves after the `final` row.

The `final` row is the check. The controller's reads
`vault + outstanding == pool` and no `surplus`; the broker's, written last,
reads `vault == pool` with nothing `lent`, no `debt` and no `surplus`. A
reader takes the last `final` row. Its fields: `source`, `ceiling`, `pool`,
`vault`, `lent`, `debt`, `holders`, `outstanding`, `refills`, `surplus`,
`balanced`, `unknown`, `idle_token_s`, `vault_empty_s`, `sampled_s`, `t`; the broker's adds `proxy_empty_s`.
A row whose tail started over on a replaced ledger adds `restarted` (how many times) and `forgotten` (each
holder open at any restart, once: `pid`, `inv`/`pidns` when set, `tool`, `tokens`, `element`) - `UX-1642`.
A controller row whose tail parsed fewer `acquire` rows than its writers counted adds `erased` (how many); the
broker's row reads the controller's - `UX-1643`.
`refills` splits the tokens written back by cause: `sandbox_exit`,
`wrapper_audit`, `drain_back`.

## What `unknown` means

`balanced` is `true` (every token is home), `false` (counted, and a token is
missing, owed or minted) or `null`. `null` comes with an `unknown` string
that says why. Only a row whose books were not read (the first four causes
below) also nulls `pool`, `vault`, `lent`, `debt`, `holders`,
`outstanding` and `refills`; the controller's such row lacks `surplus`,
`idle_token_s`, `vault_empty_s` and `sampled_s` too. An uncounted pool is
never reported as a balanced one. The other causes carry counts: under a
`Broker` the controller's `final` row has real counts and `balanced: null`;
the broker's row with no controller row before it has real `vault`, `lent`
and the rest, and `pool: null`.

| `unknown` | Cause |
|---|---|
| a worker thread outlived stop()'s join and may still move tokens | a thread was still running at the join timeout |
| a pool worker's stop() raised: what it moved after its last row is unread | `PoolShutdown` caught an exception in a step |
| a pool FIFO could not be read at stop: the tokens in it are uncounted | the vault (`self.fd` for the controller, `global_fd` for the broker) failed one `FIONREAD` count, with no retry (`_READ_TRIES` bounds only reads of tokens) |
| the ledger could not be read at stop: its holders are uncounted | the writer's read of the ledger's wrapper holders failed, and the row is its verdict's; a failed read is never the tail read last (`UX-1528`); or the controller's last audit in `stop` read no ledger, so no holder its row would book was judged (`UX-1723`) |
| a signal ended the build: tokens its clients still held are named by no ledger row | `UX-2654`, without `--bst-patch`: bga was interrupted, or `bst` itself died of a signal, and the vault is `unseen` tokens short with no surplus, debt or token lent; the same shortfall in a build that ended by itself reads `false` |
| the lender failed (...): N loan(s) were out | `UX-3182`: its thread or its socket raised; it lent no more, and what its loans left in the pool is not known |
| the ledger refused a loan's last row | `UX-3182`: a loan was closed and no row says so |
| a broker owns the audit: its final row carries the verdict | the controller's row when a `Broker` ran; its counts are real and its `balanced` is `null`, the broker's row decides; a failed read of the ledger there nulls only its `holders`, `debt` and `outstanding`, the broker reads for itself |
| no controller final row: no pool to read the vault against | the broker's row with no controller row before it |
| the ledger was truncated or replaced under the audit: its holders are uncounted | the verdict's writer's tail started over (`restarted`), each holder open then named once in `forgotten`; counts are real, `balanced` is `null`, and no audit refunds a holder for the rest of the run (`UX-1642` review 3: a refund on unknown books can mint) |
| the ledger lost acquire rows its writers counted: its holders are uncounted | the controller's tail parsed fewer `acquire` rows than `<ledger>.acquires` counted (`erased`): a truncate to the size the tail had read erased an unread row and left no trace in the file; counts are real and `balanced` is `null`. A token taken with no row is not counted, and still reads `false` (`UX-1643`) unless a signal ended the build (`UX-2654`). The count is absent until a row is counted, so one present reads at least 1, and the most the tail ever read stands when it is cut or unlinked later (`UX-1665`) |

A later writer inherits an earlier writer's `unknown`: once one actor may
still move tokens, every later `final` row is unknown.

## A modelled capture (UX-2273)

`bga capture run --model-manifest PATH` (hidden; no environment variable enables it) swaps the controller's
sensors for the files of a virtual-core meter, at the two seams `controller.py` already has: `bind_cpu_sampler`
(busy cores, extrapolated to the read instant, `None` past 0.5 s) and `psi_paths` (CPU and memory pressure,
`meminfo`, the cgroup files). `tools/vcpu/readers.py` names every other core-count reader and what the model does
about it; `BST_TRACE_LTO_CAP` is typed N. The control socket must answer `ok <id> <nonce>` in 5 s before the pool opens.

Every file it leaves says modelled: the output must end `.modelled.json` (each derived file inherits the name), the
output and the resource profile are wrapped as `{"schema": "bga-modelled-capture/1", "modelled", "capture"}`,
and `--run-dir`, `--json` and `--plan` exit 2. The bind's `jobserver_ledger.jsonl` is copied in
every pool mode, with the vault's `FIONREAD` at the pool's close in the stamp (`vault_close`).
`--model-no-hook` drops only the hook from `LD_PRELOAD` and is refused where a controller runs (`--jobserver` on and
`--jobserver-pool` not `fixed`; `--jobserver off` passes): without the hook's END lines the memory gate holds a
controlled pool at its seed.
