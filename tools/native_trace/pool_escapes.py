"""UX-1542: the processes that left their sandbox's jobserver pool, read off the hook's START `jsauth=`.

The injected auth is a process tree's root's own (bwrap's `--setenv` hands it to every process); a root
with none was injected nothing, and nothing under it escapes. A process is under a **foreign** auth when
its `dev:ino` differs from the root's (both resolved), else when its word differs from its nearest
ancestor's that resolved (a plain recipe's fds are closed; a `9,9` re-export is the same pipe). The
**escape** is the process that minted that foreign pool (the parent of the outermost foreign process),
or a make whose argv carries `-jN` (N > 1) or a bare `-j` beside the root's auth: a bare `-j` hands its
children no auth; or a driver with no jobserver client (samurai, UX-1549) under it. Its descendants are its whole subtree. A relay's pipe (UX-1543: its ledger rows'
`subpool`, or the pipe a relay's make child carries) is inside the pool, and no process on it escapes by its
argv. argv is read framed when the START says `argv=` (UX-1554), its width unknown when cut. Pure: the
tracer feeds it parsed heads and the relays' rows; a finished subtree is folded and released (UX-1565).
"""

import bisect
import heapq
import itertools
import os
import re

#: `ld.so(8)`'s options that take a value: a program run through its loader is the word after them.
_LOADER_VALUE_OPTIONS = frozenset(
    {
        "--library-path",
        "--argv0",
        "--preload",
        "--audit",
        "--inhibit-rpath",
        "--glibc-hwcaps-prepend",
        "--glibc-hwcaps-mask",
    }
)
_LOADER = re.compile(r"^ld(-linux)?[-.\w]*\.so(\.\d+)*$")
_MAKES = frozenset({"make", "gmake"})
#: Drivers with no jobserver client (UX-1549): under an inherited auth each runs its own width.
_NO_CLIENT = frozenset({"samu", "samurai"})
#: Build drivers by their own name (UX-1556): CMake's `ninja-build`, samurai's `samu`; each child is one job.
_DRIVERS = _MAKES | _NO_CLIENT | {"ninja", "ninja-build"}
#: An escape row's `reason`: it minted a pool of its own, or it is a driver that cannot read the one it was handed.
OWN_POOL, NO_CLIENT = "own pool", "no jobserver client"
_CLOSED = re.compile(r"^-\d+,-\d+$")
_DIGITS = re.compile(r"^[0-9]+\Z")  # `$` matches before a final newline: `-j8<NL>` is no width to make
#: `bga-token relay`'s CAP_MAX: a wider `-j` is left to make, which wraps it mod 2^32 (4.4.1).
RELAY_MAX = 999999
UNLIMITED = "unlimited"
#: The heaviest descendants an escape lists by name; the count and the CPU total cover the rest.
TOP_DESCENDANTS = 20


def split_auth(field):
    """`word@dev:ino` -> `(word, (dev, ino))`; the id is None when the hook could not resolve one.

    make 4.4 hands a plain recipe `-2,-2` (its fds closed): no pool at all, so `(None, None)`."""
    word, at, ident = field.rpartition("@")
    dev, colon, ino = ident.partition(":")
    resolved = at and colon and dev.isdigit() and ino.isdigit()
    word, ident = (word, (int(dev), int(ino))) if resolved else (field, None)
    return (None, None) if _CLOSED.match(word) else (word, ident)


_ESCAPE = re.compile(r"\\x([0-9a-f]{2})")
#: UX-1554: the hook's `argv=`: `cmd=` framed (`hook.c`'s `frame_argv`), whole, cut or unread; absent, space-joined.
FRAMED = frozenset({"whole", "cut", "unread"})
#: The readings whose last `-j` may be missing from the line.
PARTIAL = frozenset({"cut", "unread"})


def words(cmd: str, framing=None) -> list:
    """A `cmd=` value's argv: framed, split on ' ' and each hex escape decoded; unframed, split on whitespace."""
    if framing not in FRAMED:
        return cmd.split()
    if not cmd:
        return []
    if "\\" not in cmd:
        return cmd.split(" ")
    return [_ESCAPE.sub(lambda hit: chr(int(hit.group(1), 16)), word) for word in cmd.split(" ")]


def display(cmd: str, framing=None) -> str:
    """A framed `cmd=` as the space-joined line an unframed one is."""
    return " ".join(words(cmd, framing)) if framing in FRAMED and "\\" in cmd else cmd


def program_argv(cmd: str, framing=None) -> list:
    """The program's own argv: an explicit loader's options dropped, its `--argv0` the program's name."""
    words_ = words(cmd, framing)
    if not words_ or not _LOADER.match(os.path.basename(words_[0])):
        return words_
    at, argv0 = 1, None
    while at < len(words_) and words_[at].startswith("--"):
        if words_[at] in _LOADER_VALUE_OPTIONS and at + 1 < len(words_):
            argv0 = words_[at + 1] if words_[at] == "--argv0" else argv0
            at += 2
        else:
            at += 1
    rest = words_[at:]
    return [argv0, *rest[1:]] if argv0 and rest else rest


#: make 4.4.1's long options, `_common.sh`'s `bga_make_longs`: `name:option:`, `r` when it takes the next word.
_MAKE_LONGS = """always-make:B: assume-new:W:r assume-old:o:r check-symlink-times:L: debug:D: directory:C:r dry-run:n:
environment-overrides:e: eval:E:r file:f:r help:h: ignore-errors:i: include-dir:I:r jobs:j: jobserver-auth:A:r
jobserver-fds:F:r jobserver-style:Y:r just-print:n: keep-going:k: load-average:l: makefile:f:r max-load:l: new-file:W:r
no-builtin-rules:r: no-builtin-variables:R: no-keep-going:S: no-print-directory:P: no-silent:Q: old-file:o:r
output-sync:O: print-data-base:p: print-directory:w: question:q: quiet:s: recon:n: shuffle:U: silent:s: stop:S:
sync-mutex:M:r touch:t: trace:T: version:v: warn-undefined-variables:V: what-if:W:r"""


def _jval(following: str, at: int):
    """A bare `-j` takes the next word if all digits or empty (make 4.4.1), else is unlimited; NUL: no next word."""
    taken = following.isascii() and (following.isdigit() or not following)
    return (following, at + 1) if taken else (UNLIMITED, at)


def _cluster(rest: str, following: str, at: int, found: str):
    """One short-option word less its `-`: `(found, at)` past it, a value-taking letter eating the rest or next word."""
    while rest:
        letter, rest = rest[0], rest[1:]
        if letter == "j":
            found, at = (rest, at) if rest else _jval(following, at)
            rest = ""
        elif letter in "CfIoWE":
            at, rest = at + (not rest), ""
        elif letter in "lO":
            rest = ""
    return found, at


#: UX-1632/1710: a command-line MAKEFLAGS or GNUMAKEFLAGS assignment make 4.4.1 decodes as switches (`?=` sets only
#: GNUMAKEFLAGS; `!=` runs a shell, unread here). `\s` under re.A is C's isspace;
#: after the name only a blank opens such a run.
_ASSIGNED = re.compile(r"\s*((?:GNU)?MAKEFLAGS)(?:[ \t]\s*)?(:::=|::=|:=|\+=|\?=|!=|=)\s*(.*)", re.S | re.A)
#: `_assignment`'s and `jobs_word`'s answer for an assignment make expands or runs (UX-1711): its width is unknown.
UNREAD = "?"
#: A make reference or a backslash escape inside a command-line value: `$(N)`, `${N}`, `$N`, `\\x`.
_REFERENCE = re.compile(r"\$(?:\([^)]*\)?|\{[^}]*\}?|.?)|\\.?", re.S)


def _assignment(word: str):
    """`(name, op, value words)` of a (GNU)MAKEFLAGS assignment make reads, `UNREAD` for one it expands or runs, else
    None: a name, or such a value, holding `$` or a backslash, or a `!=` (UX-1711)."""
    if "=" in word and re.search(r"[$\\\\]", word.partition("=")[0]):
        return UNREAD
    hit = _ASSIGNED.fullmatch(word)
    if not hit or (hit[2] == "?=" and hit[1] == "MAKEFLAGS"):
        return None
    if hit[2] == "!=" or (hit[1], hit[2]) == ("GNUMAKEFLAGS", ":::="):
        return UNREAD  # `:::=` is a goal before make 4.4: unknown here
    words = [w for w in re.split("[ \t]+", hit[3]) if w]
    # make reads a blank after the last word as one more, empty, word: a bare -j's argument
    return hit[1], hit[2], words + [""] if words and hit[3][-1:] in (" ", "\t") else words


def jobs_word(args: list, inherited: bool = True, relay: bool = False) -> str:
    """The last `-j`'s value as make 4.4.1 reads `args` (`bga_make_scan`'s port): clustered short options (`-kj4`),
    a value-taking one eating the next word, a long option by its exact name or unambiguous prefix, `--` ending them;
    `unlimited` for a bare one, '' for none. A value reads as strtoul into make's unsigned int (mod 2^32, UINT_MAX past
    2^64-1); one make refuses (empty, 0, no number) ends the read, as written. With no option's -j, a command-line
    MAKEFLAGS assignment's, else GNUMAKEFLAGS' (UX-1632, UX-1710): each value split on blanks, a fold's first word with
    no `-` and no `=` read as `-word`, `+=` reading on from the words before it (from `inherited` flags for MAKEFLAGS),
    a refused -j skipped, a reference read as a word unless its expansion moves the width. `UNREAD` (unknown, never an
    escape) where it does, or where only an assignment `_assignment` cannot read was met. `relay`: the width the
    wrapper relays at instead (`_wrapper_word`)."""
    if relay:
        return _wrapper_word(args)
    found, refused, assigned = _read(args, True)
    if refused:
        return found
    folds: dict = {"MAKEFLAGS": None, "GNUMAKEFLAGS": None}
    unread = False
    for word in assigned:
        hit = _assignment(word)
        unread = unread or hit == UNREAD
        if not isinstance(hit, tuple):
            continue
        name, op, value = hit
        if op == "?=":
            unread = unread or folds[name] is None  # sets only where neither argv nor the environment did
            continue
        fold = folds[name]
        if fold is None:
            fold = ["-k"] if inherited and name == "MAKEFLAGS" else []  # a word the inherited flags hold
        fold = fold[:-1] if fold[-1:] == [""] else fold  # an append's blank closes no word
        prior = fold if op == "+=" else []  # any word before, `--` too, keeps the value's first word as written
        # GNUMAKEFLAGS' `+=` reads on past an earlier `--`; MAKEFLAGS' starts afresh (make 4.4.1, measured).
        fold = (fold if name == "GNUMAKEFLAGS" or "--" not in fold else fold[: fold.index("--")]) if op == "+=" else []
        if not prior and value and not (value[0][0] == "-" or "=" in value[0]):
            value = ["-" + value[0], *value[1:]]  # the whole value's first word, whichever assignment brought it
        folds[name] = fold + value
    return found or _folds_width([fold for fold in folds.values() if fold is not None], unread)


def _folds_width(folds: list, unread: bool) -> str:
    """The first fold's width that reads one; a reference unknown only where its expansion moves the width."""
    for fold in folds:
        one, two = (_read([_REFERENCE.sub(digit, word) for word in fold], False)[0] for digit in "12")
        if one != two or not one and any(_REFERENCE.search(word) for word in fold):
            return UNREAD  # moved by a reference, or none but a reference could supply one
        if one:
            return one
    return UNREAD if unread else ""


#: UX-1632: the assignment `bga_make_scan` reads (`?=`, `!=` and GNUMAKEFLAGS not); its rewrite is UX-1851's.
_WRAPPER_ASSIGNED = re.compile(r"[ \t]*MAKEFLAGS[ \t]*(:::=|::=|:=|\+=|=)[ \t]*(.*)", re.S)


def _wrapper_word(args: list) -> str:
    """The width the make wrapper relays at, `bga_make_scan`'s port: `jobs_word`'s options, else the command-line
    MAKEFLAGS assignments' fold, its value split on blanks, a first word with no `-` and no `=` read as `-word`."""
    found, refused, assigned = _read(args, True)
    if found or refused:
        return found
    fold = []
    for word in assigned:
        hit = _WRAPPER_ASSIGNED.fullmatch(word)
        if not hit:
            continue
        value = [w for w in re.split("[ \t]+", hit[2]) if w]
        fold = fold[: fold.index("--")] if "--" in fold and hit[1] == "+=" else fold if hit[1] == "+=" else []
        if not fold and value and not (value[0][0] == "-" or "=" in value[0]):
            value = ["-" + value[0], *value[1:]]  # the whole value's first word, whichever assignment brought it
        fold += value
    return _read(fold, False)[0]


def _read(args: list, refusal_ends: bool):
    """`(found, refused, non-options)`: `jobs_word`'s option read, past `--` every word a non-option."""
    longs = dict(re.findall(r"([a-z-]+):(\S*)", _MAKE_LONGS))

    def strtoul(value):
        read = re.fullmatch(r"[ \t\n\v\f\r]*([+-]?)([0-9]+)", value)
        digits = (read[2].lstrip("0") or "0") if read else ""
        n = int(digits) if read and len(digits) <= 20 and int(digits) < 2**64 else None
        digits = value if not read else "4294967295" if n is None else str((-n if read[1] == "-" else n) % 2**32)
        return digits, not read or digits == "0"

    found, at, loose = "", 0, []
    while at < len(args) and args[at] != "--":
        arg, at = args[at], at + 1
        following, value, bare = args[at] if at < len(args) else "\0", "\0", False
        if arg.startswith("--"):
            name, eq, attached = arg[2:].partition("=")
            named = {longs[n] for n in longs if n.startswith(name)}
            meant, bare = longs.get(name) or (named.pop() if len(named) == 1 else ""), not eq
            jval = (attached, at) if eq else _jval(following, at)
            value, at = jval if meant == "j:" else (value, at + (meant.endswith(":r") and not eq))
        elif arg.startswith("-"):
            value, at = _cluster(arg[1:], following, at, value)
            bare = arg.endswith("j")
        else:
            loose.append(arg)
        if value != "\0":
            read, refused = (UNLIMITED, False) if bare and value == UNLIMITED else strtoul(value)
            if refused and refusal_ends:
                return read, True, loose
            found = found if refused else read
    return found, False, loose + args[at + 1 :]


def width(cmd: str, framing=None, relay: bool = False):
    """The last `-j`'s N when N > 1 (`jobs_word`, `relay` for a wrapper's), `UNLIMITED` for a bare `-j`/`--jobs`, else
    None: always None (unknown) for a cut or unread argv, whose last `-j` may be past the cut."""
    if framing in PARTIAL:
        return None
    found = jobs_word(program_argv(cmd, framing)[1:], relay=relay)
    if found == UNLIMITED:
        return UNLIMITED
    if not _DIGITS.match(found) or len(found) > len(str(RELAY_MAX)):
        return None  # past the relay, make's own wrap: unknown here
    return int(found) if int(found) > 1 else None


def is_make(cmd: str, framing=None) -> bool:
    argv = program_argv(cmd, framing)
    return bool(argv) and os.path.basename(argv[0]) in _MAKES


def gain_bound(work_us, wall_us, used, *, longest_us=None, idle=None):
    """`(useful width, saving bound us)`: useful width is work over wall, a lower bound with no dependency graph;
    no schedule beats its longest single process, nor `work / (used + idle)` with idle known, so the saving is at
    most wall less the larger. None where an input is; the saving None with no process span."""
    if not work_us or not wall_us or not isinstance(used, int):
        return None, None
    floor = 0 if idle is None else work_us / (used + idle)
    return work_us / wall_us, None if longest_us is None else max(0, round(wall_us - max(longest_us, floor)))


def is_relay(cmd: str, framing=None) -> bool:
    """UX-1543: the `make` wrapper that became `bga-token relay N` - a static binary the hook never sees, so its pid
    keeps the wrapper's own START (`sh .../wrappers/make -jN`). A wrapper that exec'd make reads as that make.
    A cut wrapper argv (UX-1554) may hold its `-jN` past the cut: one with a new pipe below it is a relay."""
    argv = program_argv(cmd, framing)
    script = argv[1] if len(argv) > 1 else ""
    named = os.path.basename(script) in _MAKES and os.path.basename(os.path.dirname(script)) == "wrappers"
    return named and (framing == "cut" or isinstance(width(cmd, framing, relay=True), int))


def relay_subpools(rows) -> dict:
    """UX-1543: `{(dev, ino): width}` from the relays' ledger rows - each a sub-pool inside the pool."""
    out: dict = {}
    for row in rows or []:
        dev, _, ino = str(row.get("subpool") or "").partition(":") if isinstance(row, dict) else ("", "", "")
        if dev.isdigit() and ino.isdigit() and isinstance(row.get("width"), int):
            out[(int(dev), int(ino))] = row["width"]
    return out


#: Seconds a line may be logged after a later-stamped one in its sandbox: the reader sweeps an event once it is this
#: much older than the newest there; a `Fold` with no slack sweeps every event at `escapes`, with the whole log known.
SLACK = 1.0
_NEW, _LIVE, _PENDING, _DEAD = range(4)
_BIRTH, _EXEC, _DEATH, _CHECK = "birth", "exec", "death", "check"
_LOW = -(1 << 62)  # a segment no instant has been committed into yet


class _Mark:
    """A pending process's segment: the most at once from its start to the next one's, less the deltas before it."""

    __slots__ = ("stored", "delta", "prev", "next")
    prev: "_Mark | None"
    next: "_Mark | None"

    def __init__(self, prev):
        self.stored, self.delta, self.prev, self.next = _LOW, 0, prev, None


class _Level:
    """Jobs (or leaves) at once under one process: the live level and its peak; a pending process's +1 from its start
    to its settling lands, if it settles alive, on its own segment and every later one (a suffix add)."""

    __slots__ = ("level", "peak", "total", "head", "tail", "dirty")
    head: "_Mark | None"
    tail: "_Mark | None"

    def __init__(self):
        self.level = self.peak = self.total = 0
        self.head = self.tail = None
        self.dirty = False

    def commit(self):
        """The level at the end of one instant (frozen's edges sort each instant's ends before its starts)."""
        self.dirty = False
        if self.tail is None:
            self.peak = max(self.peak, self.level)
        else:
            self.tail.stored = max(self.tail.stored, self.level - self.total)

    def mark(self):
        mark = _Mark(self.tail)
        if self.tail is None:
            self.head = mark
        else:
            self.tail.next = mark
        self.tail = mark
        return mark

    def settle(self, mark, alive):
        if alive:
            mark.delta += 1
            self.total += 1
        value = mark.stored + mark.delta
        if mark.prev is None:
            self.peak = max(self.peak, value)
            self.head = mark.next
        else:
            mark.prev.stored = max(mark.prev.stored, value)
            mark.prev.next = mark.next
        if mark.next is None:
            self.total -= mark.delta
            self.tail = mark.prev
        else:
            mark.next.delta += mark.delta
            mark.next.prev = mark.prev

    def result(self):
        self.commit()
        while self.head is not None:
            self.settle(self.head, False)
        return self.peak or None


class _Stats:
    """A subtree's released descendants: what an escape row sums over them."""

    __slots__ = ("count", "measured", "cpu", "top", "first", "last", "words", "jobs")

    def __init__(self):
        self.count = self.measured = self.cpu = self.jobs = 0
        self.top, self.first, self.last, self.words = [], None, None, set()

    def add(self, other):
        if not other.count:
            return
        self.count += other.count
        self.measured += other.measured
        self.cpu += other.cpu
        self.jobs += other.jobs
        self.top = heapq.nsmallest(TOP_DESCENDANTS, self.top + other.top) if other.top else self.top
        self._span(other.first, other.last)
        self.words |= other.words

    def own(self, node, foreign, job):
        """`node` itself, one descendant; `job` when its parent is a driver and it is none."""
        self.count += 1
        self.jobs += job
        self.ended(node["pid"], node["argv"], node["start"], node["end"], node["cpu_us"])
        if foreign:
            self.words.add(node["word"])

    def ended(self, pid, argv, start, end, cpu_us):
        if cpu_us is not None:
            self.measured += 1
            self.cpu += cpu_us
            top = self.top
            if len(top) < TOP_DESCENDANTS or (-cpu_us, pid) < top[-1][:2]:
                bisect.insort(top, (-cpu_us, pid, " ".join(argv)[:120]))
                del top[TOP_DESCENDANTS:]
        if end is not None:
            self._span(start, end)

    def _span(self, first, last):
        if first is not None:
            self.first = first if self.first is None else min(self.first, first)
            self.last = last if self.last is None else max(self.last, last)


#: Released parents a sandbox keeps as ghosts (a late child's or END's), oldest dropped first: 4,096 x ~6 blocks.
GHOSTS = 4096
#: Lines a sandbox with every process ENDed may go unwritten before it is read to its end and dropped; one with a
#: process that never ENDs (dash), `STALE_LINES`. A line of it after that starts it afresh.
IDLE_LINES, STALE_LINES = 1024, 65536


class _Sandbox:
    __slots__ = (
        "current", "ghosts", "roots", "pools", "rows", "heap", "seq", "newest", "group", "dirty", "final", "open",
        "touched",
    )  # fmt: skip

    def __init__(self, subpools):
        self.current, self.ghosts, self.roots, self.pools, self.rows = {}, {}, {}, dict(subpools), []
        self.heap, self.seq, self.dirty, self.final = [], itertools.count(), [], False
        self.newest = self.group = float("-inf")
        self.open = self.touched = 0


class Fold:
    """Process heads in log order -> `{element: [escape, ...]}`; one sandbox's pids are one namespace.

    An unended START of a known pid with the same ppid is an exec (a new image); any other is a new
    process. A SIGKILLed process whose pid a sibling reuses reads as that sibling's exec: a known limit.
    UX-1565: each sandbox's births, deaths and execs are swept in time order, `slack` behind its newest line, into
    live counters: each process's slot and driver cover, each non-foreign ancestor's jobs and leaves at once. A
    process the log has not decided yet (no END, nothing under it that has one) is a pending segment, settled by
    what comes; a dead subtree is released into its parent's `_Stats`, a parent kept as a ghost for a late child."""

    def __init__(self, subpools=None, slack=None):
        self.subpools = subpools or {}
        self.slack = slack
        self._sandboxes: dict = {}
        self._done: list = []  # the rows of sandboxes read to their end and dropped
        self._lines = 0
        self.authed = 0

    def start(self, sandbox, head):
        """`head` is `(element, pid, ppid, ts, cmd, jsauth[, framing])`; `jsauth` None when the START carried none,
        `framing` the START's `argv=` (UX-1554), None for a capture before it."""
        element, pid, ppid, ts, cmd, jsauth, *rest = head
        framing = rest[0] if rest else None
        word, ident = split_auth(jsauth) if jsauth else (None, None)
        self.authed += word is not None
        box = self._sandboxes.get(sandbox) or self._sandboxes.setdefault(sandbox, _Sandbox(self.subpools))
        proc = box.current.get(pid)
        if proc is not None and proc["end"] is None and proc["ppid"] == ppid:
            proc.update(cmd=cmd, framing=framing, word=word, ident=ident)
            _name(proc)
            for kid in proc["children"].values():
                _relay(box, kid)  # an exec into a relay: the pipe its children already carry is inside the pool
            _place(box, proc)
            _push(box, ts, 1, proc, _EXEC)
        elif proc is None and _unended_ghost(box, pid, ppid):
            proc = _resurrect(box, pid)  # an exec of a process released unended: alive again from it, counted once
            proc.update(cmd=cmd, framing=framing, word=word, ident=ident, state=_NEW, counted=_EXEC)
            _name(proc)
            _push(box, ts, 1, proc, _BIRTH)
        else:
            parent = box.current.get(ppid)
            if parent is None and ppid in box.ghosts:
                parent = _resurrect(box, ppid)
            box.ghosts.pop(pid, None)
            proc = _new(box, parent, (pid, ppid, element, cmd, framing, word, ident, ts, None, None))
            box.open += 1
            _push(box, ts, 1, proc, _BIRTH)
        self._advance(sandbox, box, ts)

    def end(self, sandbox, pid, ts, cpu_us):
        box = self._sandboxes.get(sandbox)
        if box is None:
            return
        proc = box.current.get(pid)
        if proc is None and pid in box.ghosts:
            _late_end(box, pid, ts, cpu_us)
        elif proc is not None and proc["end"] is None:
            proc["end"], proc["cpu_us"] = ts, cpu_us
            box.open -= 1
            if proc["parent"] is not None:
                proc["parent"]["open"] -= 1
            proc["sub_end"] = max(ts, proc["sub_end"] or ts)
            _extend(box, proc["parent"], ts)
            _push(box, ts, 0, proc, _DEATH)
        self._advance(sandbox, box, ts)

    def _advance(self, sandbox, box, ts):
        if ts > box.newest:
            box.newest = ts
        if self.slack is None:
            return
        if box.heap and box.heap[0][0] < box.newest - self.slack:
            _sweep(box, box.newest - self.slack)
        self._lines += 1
        box.touched = self._lines
        boxes = self._sandboxes
        boxes[sandbox] = boxes.pop(sandbox)  # the least recently written first
        for _ in range(2):
            name, old = next(iter(boxes.items()))
            idle = self._lines - old.touched
            if idle < IDLE_LINES:
                return
            del boxes[name]
            if old.open and idle < STALE_LINES:
                boxes[name] = old  # a process of it may still END: look again later
            else:
                self._done += _emitted(old)

    def escapes(self) -> dict:
        out: dict = {}
        rows = [row for box in self._sandboxes.values() for row in _emitted(box)]
        for element, row in [*self._done, *rows]:
            out.setdefault(element, []).append(row)
        for rows in out.values():
            rows.sort(key=lambda row: row["pid"])
        return out


def _emitted(box) -> list:
    """`[(element, row)]` for a sandbox read to its end, every process released."""
    _finish(box)
    out = []
    for row, minter in box.rows:
        parent = minter["parent"]
        row["parent"] = {"pid": parent["pid"], "cmd": " ".join(parent["argv"])} if parent else None
        out.append((minter["element"], row))
    return out


def _new(box, parent, fields, attach=True):
    pid, ppid, element, cmd, framing, word, ident, start, end, cpu_us = fields
    proc = {
        "pid": pid, "ppid": ppid, "element": element, "cmd": cmd, "framing": framing, "word": word, "ident": ident,
        "parent": parent, "children": {}, "kids": False, "start": start, "end": end, "cpu_us": cpu_us,
        "sub_end": end, "open": 0, "state": _NEW, "sdrv": None, "c": 0, "sumc": 0, "ncov": 0, "livekids": 0,
        "check": None, "jobs": None, "leaves": None, "jobm": None, "leafm": None, "stats": None, "fchild": False,
        "lmax": None, "counted": False, "released": False, "fo": False, "up": None,
    }  # fmt: skip
    proc["root"] = parent["root"] if parent else proc
    _name(proc)
    proc["sdrv"] = proc["drv"]
    if parent is not None and attach:
        parent["children"][id(proc)] = proc
        parent["kids"] = True
        parent["open"] += end is None
        if parent["leafm"]:
            _settle(parent, "leafm", False)  # it has a child: no leaf
    else:
        box.roots[id(proc)] = proc
    box.current[pid] = proc
    return proc


def _place(box, proc, relay=True):
    """Its foreign flag and its nearest non-foreign ancestor, read again at its birth (its parent's image final in
    a sweep at `escapes`): a foreign process is no escape, so it keeps no levels of its own."""
    parent = proc["parent"]
    if relay:
        _relay(box, proc)
    proc["fo"] = _foreign(proc, box.pools)
    proc["up"] = None if parent is None else parent if not parent["fo"] else parent["up"]


def _extend(box, node, ts):
    """An END under `node`: each ancestor's subtree runs to it at least; an unended one waiting is checked then."""
    while node is not None and (node["sub_end"] is None or node["sub_end"] < ts):
        node["sub_end"] = ts
        waiting = node["state"] == _PENDING or (node["state"] == _LIVE and not node["livekids"])
        if node["end"] is None and node["check"] is None and waiting:
            _check_at(box, node, ts)
        node = node["parent"]


def _late_end(box, pid, ts, cpu_us):
    """The END of a process released with none (its subtree done a slack before): its CPU and span go to the
    nearest unreleased ancestor's sums, which hold its released ones'; its slot past its release is lost."""
    ghost = box.ghosts[pid]
    if ghost[8] is not None:
        return
    box.ghosts[pid] = (*ghost[:8], ts, cpu_us, ghost[-1])
    node = ghost[-1]
    while node is not None and node["released"]:
        node = node["parent"]
    if node is not None:
        node["stats"] = node["stats"] or _Stats()
        node["stats"].ended(pid, program_argv(ghost[3], ghost[4]), ghost[7], ts, cpu_us)
        _extend(box, node, ts)


def _unended_ghost(box, pid, ppid) -> bool:
    ghost = box.ghosts.get(pid)
    return ghost is not None and ghost[8] is None and ghost[1] == ppid


def _resurrect(box, pid):
    """A released parent's ghost, back for a late child (a hook's stale-pid END, UX-1620): dead, counted once."""
    fields = box.ghosts.pop(pid)
    parent = fields[-1]
    proc = _new(box, parent, fields[:-1], attach=parent is not None and not parent["released"])
    proc.update(state=_DEAD, sdrv=proc["drv"], kids=True, counted=True)
    _place(box, proc, relay=False)
    box.open += proc["end"] is None
    return proc


def _relay(box, proc):
    """A relay's make child's pipe is inside the pool: read off the processes, no ledger row needed."""
    parent = proc["parent"]
    if (
        parent is not None
        and proc["ident"] not in (None, proc["root"]["ident"])
        and is_relay(parent["cmd"], parent["framing"])
    ):
        box.pools[proc["ident"]] = width(parent["cmd"], parent["framing"], relay=True)


def _push(box, ts, kind, proc, tag):
    heapq.heappush(box.heap, (ts, kind, next(box.seq), proc, tag))  # an instant's deaths (0) before its births (1)


def _check_at(box, proc, ts):
    proc["check"] = ts
    _push(box, ts, 0, proc, _CHECK)


def _sweep(box, until):
    heap = box.heap
    while heap and heap[0][0] < until:
        ts, _kind, _seq, proc, tag = heapq.heappop(heap)
        if ts != box.group:
            if box.dirty:
                _commit(box)
            box.group = ts
        if tag is _BIRTH:
            _birth(box, proc, ts)
        elif tag is _DEATH:
            _death(box, proc, ts)
        elif tag is _EXEC:
            _exec(box, proc)
        elif proc["check"] == ts:
            proc["check"] = None
            _check(box, proc, ts)


def _commit(box):
    for level in box.dirty:
        level.commit()
    box.dirty.clear()


def _finish(box):
    """The rest of the log at once: every event swept with the whole log known, then every subtree released."""
    box.final = True
    for proc in _walk(box):
        if proc["state"] == _LIVE and proc["end"] is None and proc["sub_end"] is not None and proc["check"] is None:
            _check_at(box, proc, max(proc["sub_end"], box.group))
    _sweep(box, float("inf"))
    _commit(box)
    order = _walk(box)
    for proc in order:
        for field in ("jobm", "leafm"):
            if proc[field]:
                _settle(proc, field, False)
        proc["state"] = _DEAD
    for proc in reversed(order):
        _try_release(box, proc)


def _walk(box) -> list:
    order, stack = [], list(box.roots.values())
    while stack:
        proc = stack.pop()
        order.append(proc)
        stack.extend(proc["children"].values())
    return order


def _birth(box, proc, ts):
    """Alive from its START when its END or a descendant's is known, or it is a driver (frozen's open one);
    else, with the whole log known, never alive; else pending until the log decides."""
    if proc["state"] != _NEW:
        return
    proc["sdrv"] = proc["drv"]
    _place(box, proc)
    ended = proc["end"] is not None
    if not proc["kids"] and (ended or not box.final):
        proc["leafm"] = _marks(box, proc, "leaves")
    if ended or proc["drv"] or proc["sub_end"] is not None:
        _live(box, proc)
        if not ended and proc["sub_end"] is not None:
            _check_at(box, proc, proc["sub_end"])
    elif box.final:
        proc["state"] = _DEAD
        _try_release(box, proc)
    else:
        _pend(box, proc)


def _death(box, proc, ts):
    proc["check"] = None
    state = proc["state"]
    if state == _NEW:
        proc["state"] = _DEAD  # a zero-length life: frozen's END sorts before its START
        proc["sdrv"] = proc["drv"]
        _place(box, proc)
    elif state == _LIVE:
        _die(box, proc, ts, _DEAD)
    elif state == _PENDING:
        if proc["jobm"]:
            _settle(proc, "jobm", True)
        proc["state"] = _DEAD
    if proc["leafm"]:
        _settle(proc, "leafm", True)  # ENDed with no child: a leaf from its START
    _try_release(box, proc)


def _check(box, proc, ts):
    """An unended process at its subtree's last END: dead, unless (log still open) a child runs or may yet END."""
    if proc["end"] is not None or proc["sub_end"] is None or proc["state"] not in (_LIVE, _PENDING):
        return
    if ts < proc["sub_end"]:
        if proc["check"] is None:
            _check_at(box, proc, proc["sub_end"])
        return
    final = box.final
    if proc["state"] == _PENDING:
        if proc["jobm"]:
            _settle(proc, "jobm", True)
        if not final and proc["open"]:
            _pend(box, proc)
            return
        proc["state"] = _DEAD
    elif not final and proc["livekids"]:
        return
    else:
        _die(box, proc, ts, _PENDING if not final and proc["open"] else _DEAD)
    _try_release(box, proc)


def _live(box, proc):
    was = _covering(proc)
    proc["state"] = _LIVE
    if proc["sdrv"]:
        _flip(box, proc, was)
    else:
        _recalc(box, proc)
    parent = proc["parent"]
    if parent is not None:
        parent["livekids"] += 1
        unended = parent["end"] is None and not parent["released"] and not box.final
        if unended and (parent["state"] == _PENDING or (parent["state"] == _DEAD and parent["sub_end"] is not None)):
            if parent["jobm"]:
                _settle(parent, "jobm", True)
            _live(box, parent)  # it was running after all: alive again (from now, after a gap)


def _die(box, proc, ts, state):
    was = _covering(proc)
    proc["state"] = state
    if proc["sdrv"]:
        _flip(box, proc, was)
    else:
        _recalc(box, proc)
    if state == _PENDING:
        _pend(box, proc)
    parent = proc["parent"]
    if parent is not None:
        parent["livekids"] -= 1
        if not parent["livekids"] and parent["end"] is None and parent["state"] == _LIVE:
            _check(box, parent, ts)


def _pend(box, proc):
    """Pending from now: a job's +1 kept as a segment in each ancestor's jobs until it settles."""
    proc["state"] = _PENDING
    parent = proc["parent"]
    if parent is not None and parent["sdrv"] and not proc["sdrv"]:
        proc["jobm"] = _marks(box, proc, "jobs")


def _exec(box, proc):
    """An exec into (or out of) a driver after its START was swept: its live children change role (job or not)."""
    if proc["state"] == _NEW or proc["drv"] == proc["sdrv"]:
        return
    was = _covering(proc)
    kids = [kid for kid in proc["children"].values() if not kid["sdrv"] and kid["c"]]
    if proc["drv"]:
        _set_c(box, proc, 0)
        proc["sdrv"] = True
        for kid in kids:
            proc["sumc"] -= kid["c"]
            _bump(box, kid, "jobs", kid["c"])
    else:
        for kid in kids:
            _bump(box, kid, "jobs", -kid["c"])
            proc["sumc"] += kid["c"]
        proc["sdrv"] = False
        _recalc(box, proc)
    _flip(box, proc, was)


def _covering(proc) -> bool:
    """A live driver, or anything with one under it: its ancestors' slots are its jobs' then (frozen's cover)."""
    return (proc["sdrv"] and proc["state"] == _LIVE) or proc["ncov"] > 0


def _flip(box, proc, was):
    while proc["parent"] is not None:
        now = _covering(proc)
        if now == was:
            return
        parent = proc["parent"]
        was = _covering(parent)
        parent["ncov"] += 1 if now else -1
        if not parent["sdrv"]:
            _recalc(box, parent)
        proc = parent


def _recalc(box, proc):
    if not proc["sdrv"]:
        _set_c(box, proc, _slot(proc))


def _slot(proc):
    """A non-driver's slots: 1 while alive with no driver under it, else its children's (UX-1556)."""
    return 0 if proc["state"] != _LIVE else 1 if not proc["ncov"] else proc["sumc"]


def _set_c(box, proc, value):
    while True:
        delta = value - proc["c"]
        parent = proc["parent"]
        if not delta:
            return
        proc["c"] = value
        if parent is None:
            return
        if parent["sdrv"]:
            _bump(box, proc, "jobs", delta)  # a job: one more (or fewer) at once in each ancestor's
            return
        parent["sumc"] += delta
        proc, value = parent, _slot(parent)


def _levels(proc, kind):
    """`proc`'s non-foreign ancestors' levels of `kind` (an escape counts its strict descendants)."""
    if proc["root"]["word"] is None:
        return
    node = proc["up"]
    while node is not None:
        level = node[kind]
        if level is None:
            level = node[kind] = _Level()
        yield level
        node = node["up"]


def _dirty(box, level):
    if not level.dirty:
        level.dirty = True
        box.dirty.append(level)


def _bump(box, proc, kind, step):
    for level in _levels(proc, kind):
        level.level += step
        _dirty(box, level)


def _marks(box, proc, kind):
    out = []
    for level in _levels(proc, kind):
        out.append((level, level.mark()))
        _dirty(box, level)
    return out or None


def _settle(proc, field, alive):
    for level, mark in proc[field]:
        level.settle(mark, alive)
    proc[field] = None


def _try_release(box, proc):
    while (
        proc is not None
        and not proc["released"]
        and proc["state"] == _DEAD
        and not proc["children"]
        and not proc["leafm"]
        and not proc["jobm"]
    ):
        foreign = _foreign(proc, box.pools)
        reason = _reason(proc, foreign, proc["fchild"], box.pools)
        if reason and not box.final:
            return  # an escape is held to `escapes`: a late child of it still counts
        proc = _release(box, proc, foreign, reason)


def _release(box, proc, foreign, reason):
    """Fold a dead, complete subtree into its parent; keep its escape row, if any; the parent's, if no parent left."""
    stats = proc["stats"] or _Stats()
    if reason:
        box.rows.append((_row(proc, reason, stats), proc))
        box.rows[-1][0]["pool_auth"] = proc["root"]["word"]
    proc["released"] = True
    pid, parent = proc["pid"], proc["parent"]
    box.open -= proc["end"] is None
    if box.current.get(pid) is proc:
        del box.current[pid]
        if proc["kids"]:
            _ghost(box, proc)
    if proc["stats"] is not None or proc["jobs"] is not None:
        proc.update(stats=None, jobs=None, leaves=None)
    if parent is None or parent["released"] or id(proc) not in parent["children"]:
        box.roots.pop(id(proc), None)
        if box.final and proc["root"] is proc:
            proc["root"] = None  # its own: a cycle the collector, not the refcount, would free
        return None
    into = parent["stats"] = parent["stats"] or _Stats()
    into.add(stats)
    if not proc["counted"]:
        into.own(proc, foreign, parent["drv"] and not proc["drv"])
    elif proc["counted"] is _EXEC:
        into.ended(proc["pid"], proc["argv"], proc["start"], proc["end"], proc["cpu_us"])  # its END, after it
    parent["fchild"] |= foreign
    parent["open"] -= proc["end"] is None
    del parent["children"][id(proc)]
    if not proc["kids"] and proc["end"] is not None and proc["root"]["word"] is not None:
        _longest(proc)
    return parent


def _ghost(box, proc):
    """Its START's fields, its parent's own objects where equal (fewer blocks); past `GHOSTS`, the oldest dropped."""
    parent, ghosts = proc["parent"], box.ghosts
    element, word, ident = (
        parent[key] if parent is not None and parent[key] == proc[key] else proc[key]
        for key in ("element", "word", "ident")
    )
    fields = (proc["ppid"], element, proc["cmd"], proc["framing"], word, ident, proc["start"], proc["end"], None)
    ghosts.pop(proc["pid"], None)
    ghosts[proc["pid"]] = (proc["pid"], *fields, parent)
    if len(ghosts) > GHOSTS:
        del ghosts[next(iter(ghosts))]


def _longest(leaf):
    """A leaf's span inside each non-foreign ancestor's life (UX-1566): one unended now ENDs after it, or never."""
    node = leaf["up"]
    while node is not None:
        high = leaf["end"] if node["end"] is None else min(leaf["end"], node["end"])
        span = high - max(leaf["start"], node["start"])
        node["lmax"] = span if node["lmax"] is None else max(node["lmax"], span)
        node = node["up"]


def _reason(proc, foreign, fchild, subpools):
    """`OWN_POOL` for a non-foreign parent of a foreign process or a make with its own width; `NO_CLIENT` for a
    client-less driver under the root's auth that ran a child; else None."""
    if foreign or proc["root"]["word"] is None:
        return None
    if fchild:
        return OWN_POOL
    if proc["word"] is not None and proc["name"] in _MAKES:
        on_relay = proc["ident"] is not None and proc["ident"] in (subpools or {})  # its width is the relay's
        if not on_relay and is_make(proc["cmd"], proc["framing"]) and width(proc["cmd"], proc["framing"]):
            return OWN_POOL
    return NO_CLIENT if proc["kids"] and proc["name"] in _NO_CLIENT else None  # `samu --version` ran none


def _row(minter, reason, stats):
    work_us = stats.cpu if stats.measured == stats.count else None
    if minter["end"] is not None:
        wall_us = round((minter["end"] - minter["start"]) * 1e6)
    else:
        wall_us = round((stats.last - stats.first) * 1e6) if stats.first is not None else None
    argv_width = width(minter["cmd"], minter["framing"])
    level = minter["jobs"] if stats.jobs else minter["leaves"]
    peak = level.result() if level is not None else None
    used = argv_width if isinstance(argv_width, int) else peak
    longest_us = round(max(0, minter["lmax"]) * 1e6) if minter["lmax"] is not None else None
    useful, saving = gain_bound(work_us, wall_us, used, longest_us=longest_us)
    return {
        "pid": minter["pid"],
        "reason": reason,
        "cmd": " ".join(minter["argv"]),
        "argv": minter["framing"] or "unframed",
        "width": argv_width,
        "parent": None,
        "pool_auth": None,
        "foreign_auths": sorted(stats.words),
        "descendants": stats.count,
        "descendant_cpu_us": work_us,
        "descendant_cpu_measured": stats.measured,
        "descendants_top": [{"pid": pid, "cmd": cmd, "cpu_us": -cpu} for cpu, pid, cmd in stats.top],
        "wall_us": wall_us,
        "width_used": used,
        "width_used_source": "argv" if isinstance(argv_width, int) else "observed peak",
        "longest_job_us": longest_us,
        "useful_width": round(useful, 2) if useful is not None else None,
        "idle_tokens": None,
        "saving_bound_us": saving,
    }


def _foreign(proc, subpools=None) -> bool:
    """A resolved id against the root's and the relays'; else the word against the nearest ancestor's that resolved."""
    if proc is None or proc["word"] is None or proc["root"]["word"] is None:
        return False
    root = proc["root"]
    if proc["ident"] is not None and proc["ident"] in (subpools or {}):
        return False
    if proc["ident"] is not None and root["ident"] is not None:
        return proc["ident"] != root["ident"]
    ref = proc["parent"]
    while ref is not None and ref["ident"] is None and ref is not root:
        ref = ref["parent"]
    if ref is None or ref is root:
        return proc["word"] != root["word"]
    return _foreign(ref, subpools) or proc["word"] != ref["word"]


def _name(proc):
    """The program's own argv, its basename and whether it is a driver (`make`, a ninja or a samurai: its children
    are the jobs, each one slot), read once per image."""
    argv = proc["argv"] = program_argv(proc["cmd"], proc["framing"])
    proc["name"] = os.path.basename(argv[0]) if argv else ""
    proc["drv"] = proc["name"] in _DRIVERS
