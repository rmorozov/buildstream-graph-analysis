# The wrapper contract (`UX-880`/`UX-881`)

`bga capture run --wrapper-dir PATH` (`UX-881`) lets an operator mount
their own directory of wrapper scripts alongside, or instead of, the
one `bga` ships (`tools/jobserver/client/wrappers/`). This is what a script
in that directory must do to behave the way the shipped ones do.

## Why a wrapper directory at all

A jobserver-active capture (`--jobserver`) binds a directory read-only
ahead of BuildStream's own `PATH`, so a recipe that invokes a
token-holding tool **by bare name** (`ninja`, `ld.lld`, `gcc`, …) gets
a shim instead of the real tool. `bga`'s own shims cover the tools it
ships; a compiler at a custom prefix, invoked by absolute path
(`/usr/sysroot/bin/gcc-13`) or through `toolchain.cmake`'s
`CMAKE_C_COMPILER`, is never on that `PATH` at all and `--wrapper-dir`
exists for exactly that case: point it at a directory holding your own
shim, named the way the real compiler is invoked.

## The entry points

Every script sources `_common.sh` (shipped alongside the reference
shims — copy it, or write your own that speaks the same entry points)
and calls one of its functions. All but `make` call this one:

```sh
#!/bin/sh
set -eu
. "$(dirname -- "$0")/_common.sh"
bga_run_wrapped <flag_style> "$@"
```

`bga_run_wrapped` does the rest: finds the real tool further down
`PATH` (never itself — the second half below), reads a jobserver auth
from `MAKEFLAGS`, and hands the tokens to the helper below, which runs
the real tool with that width and returns exactly the tokens it held.

| entry point | who calls it |
|---|---|
| `bga_run_wrapped <flag_style> "$@"` | every shipped script but `make`, the `flto/` ones too |
| `bga_run_make "$@"` | the shipped `make`: [below](#the-make-wrapper) |
| `bga_run_flto`, `bga_run_isolated`, `bga_run_pool` | `bga_run_wrapped` itself, for the styles `flto`, `isolate` and `pool`. Each expects what that call has read by then, so a script asks for the style instead |

## `<flag_style>`

The one argument `bga_run_wrapped` takes, naming how the real tool
spends the acquired width:

| style | passed to the real tool as | shipped example |
|---|---|---|
| `dashj` | `-j <width>` | `ninja` |
| `threads` | `--threads=<width>`, last; COFF (`lld-link`, `lld -flavor link`) `/threads:<width> /opt:lldltojobs=<width>` | `ld.lld`, `lld`, `lld-link`, `ld.gold`, `mold` |
| `flto` | not a token-holder at all — see below | the `flto/` GCC-driver shims |
| `isolate` | not a token-holder: a reopened copy of an fd-pair auth | `ctest` |
| `pool` | not a token-holder: the command after the script's own options, on our pool | `jobserver_pool.py` |

A `ninja` that is itself a jobserver client holds nothing and loses the
recipe's `-j`, which would turn its client off: 1.13 and later on a
`fifo:` auth, and a pre-1.13 build carrying the community patch (ninja
PR #1140, found by the warning string in its binary). The patch reads
only an fd pair, so on a `fifo:` auth the wrapper opens the fifo on fd 9
and puts `--jobserver-fds=9,9` ahead of it in `MAKEFLAGS` (`UX-1336`).

`isolate` is for a tool that is itself a client but joins an fd-pair pool
through libuv: ctest 3.29 and later dup the auth's fds and set `O_NONBLOCK`,
which lands on the open file description make shares, and make 4.2.1 then
aborts with `read jobs pipe: Resource temporarily unavailable`. The wrapper
reopens the read end on fd 9 and rewrites the auth to `9,9`; a `fifo:` auth
is already opened per process and passes through (`UX-1337`).

`pool` is for ninja's `jobserver_pool.py`, which GNOME's elements put before
`ninja` and `cmake --build`: it makes a pool and replaces `MAKEFLAGS`. Under an
auth it can trust the wrapper reads the script's options and runs its command
in the script's place, so one pool holds; `-j0`, `-j1`, an option it does not
know or no auth runs the script itself (`UX-3061`). A count below the element's
`JOBS`, or any count where `JOBS` arrives empty, is the recipe's own cap and runs
the script too; with no `JOBS` a count is read as a width and not kept, as with
`ninja -jN`. A `make` is given that count, or `JOBS`, as its own `-jN`, so that its
wrapper relays it and an interrupted one leaves no token behind. A sandbox without the script runs the command. The file is sh that Python can also
read, for a recipe that names an interpreter.

`flto` is a different mechanism: it never holds a token. It strips
`--jobserver-auth=…` from the `MAKEFLAGS` it hands the real compiler
(a grandchild across the sandbox boundary cannot open the raw fd) and,
only when `-flto`/`-flto=jobserver`/`-flto=auto` is already in argv,
rewrites it to a static `-flto=$BST_TRACE_LTO_CAP`. It is gated on
`BST_TRACE_FLTO_ACTIVE=1`, set only for a `flto:`-matched element
(`--jobserver-auth-override`), so a bystander element's compiler
invocation is untouched even though the shim is on its `PATH` too.

## The `make` wrapper

`make` is itself a jobserver client, so its wrapper takes no token for it. It keeps a recipe's own `-jN` from opening a second pool beside
ours (`UX-1543`), and an operator's `make` has to do the same, or call `bga_run_make "$@"`:

- **A `-jN` beside an auth it can trust** is a ceiling inside the pool. A make that the gate is loaded in keeps its argv and runs through
  `bga-token as`; any other runs through `bga-token relay N`, on a pipe that the relay fills from our pool.
  A width in a `MAKEFLAGS=` word stays make's own (`UX-2042`): without the gate, that make has a pool of its own.
- **`-j1`** is a pin: that make gets no auth. **A bare `-j`** is dropped, so make joins the pool with no ceiling (but not under `off`).
- **No auth** leaves the call as it is.

[`--jobserver-subpool`](jobserver.md) chooses another policy for the first; under `off` both `-jN` and `-j` stand, and make has a pool of its own.

## Finding the real tool, and never re-entering yourself

A wrapper must skip its own directory when it looks for "the real
tool" — the reference implementation (`bga_find_real` in
`_common.sh`) walks `PATH`, skips its own directory, resolves symlinks
(`readlink -f`), and also skips any candidate whose own first three
lines carry a UX-846 marker (a copy of a wrapper, not a symlink, would
otherwise re-enter). It additionally exports `BGA_WRAPPER_TOOL=tool:PID` (and
`BGA_WRAPPER_FORK` on forked commands) and refuses outright (exit 127)
if its own PID or parent PID is the recorded one - a nested build
under the real tool is a descendant, not a repeat, and any chain stops at
16 wrappers deep (`BGA_WRAPPER_DEPTH`, `UX-1315`) — belt and braces against the loop a symlink or relocated
copy produced in production once (32,000 processes, a container
restart).

## The token helper (`BGA_TOKEN`)

A shell cannot read a token and record it as one step a signal cannot
split, so the token-holding styles do not acquire in shell (`UX-1512`).
After the argv-free work (finding the real tool, the `--help` probe) the
wrapper execs `$BGA_TOKEN run --tool T --cap N --budget-ms M -- "$0" "$@"`
in its own pid (`-- <shell> "$0" "$@"` when `$0` has no `/` or no +x, the
shell running it re-reads it; a +x wrapper re-runs under its shebang's
`/bin/sh` even when `bash` ran it). `BGA_TOKEN` is the static `bga-token` the capture
compiles from `tools/jobserver/client/token.c` into its bind and sets in
every sandbox that mounts a wrapper directory, in `replace` mode too.
The helper:

- blocks `CHLD` and every catchable signal whose default kills (`HUP`
  `INT` `QUIT` `ABRT` `USR1` `USR2` `PIPE` `ALRM` `TERM` `STKFLT` `XCPU`
  `XFSZ` `VTALRM` `PROF` `IO` `PWR`, the realtime ones) before anything
  else - its own `SIGXFSZ` or `SIGPIPE` on a ledger append is that row
  refused;
- trusts the auth only when it names one FIFO (`st_dev` and `st_ino`),
  else writes `unavailable` and grants width 1;
- waits up to `BGA_WRAPPER_ACQUIRE_MS` for the vault, reads up to
  `$BST_TRACE_WRAPPER_CAP` bytes in one `read`, and appends `acquire`;
- forks the wrapper again with `BGA_TOKEN_GRANT=T:<helper pid>:<width>`,
  which the wrapper honours only when it names its own tool and `$PPID`,
  and execs the real tool at that width;
- forwards a signal it receives to the tool, waits for the tool, appends
  `release`, writes back exactly the bytes it read, then dies of the
  signal it held, or exits with the tool's status.

A `release` row the ledger refuses under an auditor
(`BST_TRACE_JOBSERVER_AUDITED=1`) leaves the bytes to the audit's one
refund and says how many on stderr; the exit stays the tool's own, so a build
that succeeded does not fail for bga's ledger (`UX-3666`). Only SIGKILL still loses tokens, until the next
audit pass. A line the helper says waits for room in stderr for at most 1 s over the
life of its process, and is dropped then (`UX-3668`); so does a line of a wrapper or of the gate inside make (`UX-3960`). `bga-token` has these modes; a wrapper of your own needs `run`, and a `make` `relay` or `as`:

| mode | what it does |
|---|---|
| `run` | takes tokens, runs the wrapper again at that width, gives them back |
| `relay` | runs a make on a pipe of its own that our pool fills, at most `N` jobs wide; `--attach` feeds a pool that a make opened itself |
| `as` | runs a command under another `argv[0]`; `--hold` first fills all but one of two or more closed standard streams from `/dev/null`, so that make's pool does not land on one (`UX-2063`) |
| `check` | says whether the auth can be trusted, for [`bga jobserver doctor`](cli.md#bga-jobserver); takes no token |
| `gate` | says whether `jsgate.so` loads in a make, so that the wrapper can leave its argv alone |
| `dtlto` | is lld's ThinLTO distributor: one backend for each token (`--jobserver-lto dtlto`) |
| `lend` | runs a `recc` call and asks for its token to be lent while it waits for the farm (`--jobserver-farm`) |

With `BGA_TOKEN` unset or not an executable file the wrapper writes
`unavailable` and runs its tool on the implicit token. An operator's own
wrapper may exec the same helper the same way.

## What `--wrapper-dir-mode` changes

- `augment` (default): the operator's directory is mounted **and**
  bound ahead of the shipped one on `PATH` — the shipped `ninja`/
  `ld.lld`/… coverage stays, the operator's own scripts take priority
  for anything they also name.
- `replace`: **only** the operator's directory is mounted, at the same
  path the shipped one would have used. No shipped shims, no shipped
  `flto/` subdir — the operator's directory is theirs to populate
  completely, including a `flto/` shim of their own if they want the
  LTO-cap behaviour above. No shipped `make` stands in front of the
  sandbox's either, so a make below 4.4 gets an fd pair and never a
  `fifo:` (`UX-3184`); a recipe that reuses that fd (`exec 3>log`), or
  a ninja 1.13 that a script's Python starts, loses the pool there. A recipe's own `make -jN` then opens a pool of its own beside
  ours, as under `--jobserver-subpool off`, unless the gate loads in that make and feeds it. A `ninja` that is no jobserver client, with none in the
  operator's directory, keeps the recipe's own `-jN` (`UX-3361`).

## What this cannot validate

`bga` cannot check at runtime that a foreign script actually honours
this contract — a malformed wrapper simply behaves like whatever
`sh` makes of it. A lint-style `--check-wrapper-dir` that greps for
the entry points is a possible follow-up (filed, not built).
