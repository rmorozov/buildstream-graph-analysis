"""UX-1542: the processes that left their sandbox's jobserver pool, read off the hook's START `jsauth=`.

The injected auth is a process tree's root's own (bwrap's `--setenv` hands it to every process); a root
with none was injected nothing, and nothing under it escapes. A process is under a **foreign** auth when
its `dev:ino` differs from the root's (both resolved), else when its word differs from its nearest
ancestor's that resolved (a plain recipe's fds are closed; a `9,9` re-export is the same pipe). The
**escape** is the process that minted that foreign pool (the parent of the outermost foreign process),
or a make whose argv options carry `-jN` (N > 1) or a bare `-j` beside the root's auth: a bare `-j` hands its
children no auth; or a make on a relay's pool whose own job slots exceed the relay's width (UX-1859); or a driver with
no jobserver client (samurai, UX-1549) under it. A sandbox whose summed job slots exceed the injected ceiling is named
as the element, the makes alive then listed as candidates. No MAKEFLAGS assignment's text makes a row. Its descendants are its whole subtree. A relay's pipe (UX-1543: the pipe a relay's make
child carries) is inside the pool, and no process on it escapes by its argv. UX-1856: a ledger row's `subpool` is
inside only below the process image the row names, by (inv, pid, start[, t]), and a make an `attached` row names
loses only its argv width. argv is read framed when the START says `argv=` (UX-1554), its width unknown when cut. Pure: the
tracer feeds it parsed heads and the relays' rows; a finished subtree is folded and released (UX-1565).
"""

import bisect
import heapq
import itertools
import os
import re
from typing import Any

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
#: UX-1859: a sandbox whose summed job slots passed the injected ceiling; it names the element, no one process.
SANDBOX = "sandbox over the ceiling"
#: The makes a sandbox row lists as candidates, and the residue entries a capture keeps.
CANDIDATES = RESIDUE = 20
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


#: make 4.4.1's short options: a letter outside them ends the cluster as an error, so no `E` after it is an option.
_SHORT = frozenset("bmBCdeEfhiIjklLnoOpqrRsStvwW")


def _cluster(rest: str, following: str, at: int, found: str, seen=None):
    """One short-option word less its `-`: `(found, at)` past it, a value-taking letter eating the rest or next word;
    an `-E` read appends to `seen`."""
    while rest:
        letter, rest = rest[0], rest[1:]
        if letter not in _SHORT and seen is not None:
            seen = None
        if letter == "E" and seen is not None:
            seen.append("E")
        if letter == "j":
            found, at = (rest, at) if rest else _jval(following, at)
            rest = ""
        elif letter in "CfIoWE":
            at, rest = at + (not rest), ""
        elif letter in "lO":
            rest = ""
    return found, at


#: UX-1632: a command-line MAKEFLAGS assignment make 4.4.1 decodes as switches (`?=` and `!=` are not read here).
_ASSIGNED = re.compile(r"[ \t]*MAKEFLAGS[ \t]*(:::=|::=|:=|\+=|=)[ \t]*(.*)", re.S)


def jobs_word(args: list) -> str:
    """The last `-j`'s value as make 4.4.1 reads `args` (`bga_make_scan`'s port): clustered short options (`-kj4`),
    a value-taking one eating the next word, a long option by its exact name or unambiguous prefix, `--` ending them;
    `unlimited` for a bare one, '' for none. A value reads as strtoul into make's unsigned int (mod 2^32, UINT_MAX past
    2^64-1); one make refuses (empty, 0, no number) ends the read, as written. Options only: no assignment's text is
    read here (UX-1859, J5)."""
    return _read(args, True)[0]


def _assigned_word(args: list) -> str:
    """The `-j` a command-line MAKEFLAGS assignment gives make 4.4.1 when no option has one (UX-1632): its value split
    on blanks, a first word with no `-` and no `=` read as `-word`, `+=` reading on from the words before it, a
    refused -j skipped. '' when an option has a -j or any value holds a `$`."""
    found, refused, assigned = _read(args, True)
    if found or refused:
        return ""  # an option's -j decides: no assignment's is read
    fold: list = []
    for word in assigned:
        hit = _ASSIGNED.fullmatch(word)
        if not hit:
            continue
        if "$" in hit[2]:
            return ""
        value = [w for w in re.split("[ \t]+", hit[2]) if w]
        fold = fold[: fold.index("--")] if "--" in fold and hit[1] == "+=" else fold if hit[1] == "+=" else []
        if not fold and value and not (value[0][0] == "-" or "=" in value[0]):
            value = ["-" + value[0], *value[1:]]  # the whole value's first word, whichever assignment brought it
        fold += value
    return _read(fold, False)[0]


def assigned_bare_j(args: list) -> bool:
    """Report-only (owner, 2026-12-11): whether `args` carry, past every option's own `-j`, a command-line MAKEFLAGS
    assignment whose literal value ends at a bare `-j` (`MAKEFLAGS=-j`, `MAKEFLAGS+=-k -j`). It never feeds a row; a
    `$` in any value is no literal: nothing is reported."""
    return _assigned_word(args) == UNLIMITED


def has_eval(args: list) -> bool:
    """Whether make 4.4.1 reads `-E`/`--eval` among `args` (UX-1930): `jobs_word`'s own option walk, so `-I/opt/Eigen`,
    `-Csrc/Etc` and a word past `--` are not one."""
    seen: list = []
    _read(args, False, seen)
    return bool(seen)


def _read(args: list, refusal_ends: bool, seen=None):
    """`(found, refused, non-options)`: `jobs_word`'s option read, past `--` every word a non-option; `seen` collects
    each `-E`/`--eval`."""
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
            if meant == "E:r" and seen is not None:
                seen.append("eval")
        elif arg.startswith("-"):
            value, at = _cluster(arg[1:], following, at, value, seen)
            bare = arg.endswith("j")
        else:
            loose.append(arg)
        if value != "\0":
            read, refused = (UNLIMITED, False) if bare and value == UNLIMITED else strtoul(value)
            if refused and refusal_ends:
                return read, True, loose
            found = found if refused else read
    return found, False, loose + args[at + 1 :]


def width(cmd: str, framing=None):
    """The last `-j`'s N when N > 1 (`jobs_word`), `UNLIMITED` for a bare `-j`/`--jobs`, else None: always None
    (unknown) for a cut or unread argv, whose last `-j` may be past the cut."""
    if framing in PARTIAL:
        return None
    found = jobs_word(program_argv(cmd, framing)[1:])
    if found == UNLIMITED:
        return UNLIMITED
    if not _DIGITS.match(found):
        return None
    return min(int(found), RELAY_MAX) if int(found) > 1 else None  # past the cap the wrapper relays at it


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
    return named and (framing == "cut" or isinstance(width(cmd, framing), int))


_PAIR = re.compile(r"^[0-9]+,[0-9]+\Z")


def relay_bindings(rows) -> dict:
    """UX-1856: `{inv: {(pid, start): [(t, (dev, ino), width, word), ...]}}` from the relays' ledger rows: an `attached`
    row's `make` (`pid:start:t_ns[:r,w]`, t in seconds here), a wrapper relay's `acquire` row its own pid and `start`
    (t None), one per (inv, pid, start, t, pool); an `alone` row, a make the gate left on its own slot, at width 1 (UX-3921). A row with no inv, no start or no `subpool` binds nothing."""
    out: dict = {}
    for row in rows or []:
        dev, _, ino = str(row.get("subpool") or "").partition(":") if isinstance(row, dict) else ("", "", "")
        inv = row.get("inv") if dev.isdigit() and ino.isdigit() and isinstance(row.get("width"), int) else None
        if not isinstance(inv, str) or not inv:
            continue
        pool, made = (int(dev), int(ino)), str(row.get("make") or "").split(":")
        held = row.get("held")
        paid = max(row["width"], held + 1 if type(held) is int else 0)  # UX-3920: an adaptive relay lends past -jN
        if (
            row.get("event") in ("attached", "alone")
            and len(made) in (3, 4)
            and all(_DIGITS.match(m) for m in made[:3])
        ):
            word = made[3] if len(made) == 4 and _PAIR.match(made[3]) else None
            key, binding = (int(made[0]), int(made[1])), (int(made[2]) / 1e9, pool, paid, word)
        elif (row.get("event") == "acquire" or (row.get("event") == "attached" and made == [""])) and all(
            type(row.get(k)) is int for k in ("pid", "start")
        ):
            key, binding = (row["pid"], row["start"]), (None, pool, paid, None)
        else:
            continue
        if key[1] > 0:  # a wrapper relay's acquire rows repeat one binding: kept once
            found = out.setdefault(inv, {}).setdefault(key, {})
            if binding[:2] not in found or found[binding[:2]][2] < paid:
                found[binding[:2]] = binding
    return {inv: {key: list(found.values()) for key, found in keys.items()} for inv, keys in out.items()}


#: Seconds a line may be logged after a later-stamped one in its sandbox: the reader sweeps an event once it is this
#: much older than the newest there; a `Fold` with no slack sweeps every event at `escapes`, with the whole log known.
SLACK = 1.0
_NEW, _LIVE, _PENDING, _DEAD = range(4)
_BIRTH, _EXEC, _DEATH, _CHECK, _RAN = "birth", "exec", "death", "check", "ran"
_LOW = -(1 << 62)  # a segment no instant has been committed into yet


class _Mark:
    """A pending process's segment: the most at once from its start to the next one's, less the deltas before it."""

    __slots__ = ("stored", "delta", "prev", "next", "wit", "settled")
    prev: "_Mark | None"
    next: "_Mark | None"

    def __init__(self, prev):
        self.stored, self.delta, self.prev, self.next, self.wit, self.settled = _LOW, 0, prev, None, (), False


class _Level:
    """Jobs (or leaves) at once under one process: the live level and its peak; a pending process's +1 from its start
    to its settling lands, if it settles alive, on its own segment and every later one (a suffix add)."""

    __slots__ = ("level", "peak", "total", "head", "tail", "dirty", "witness")
    head: "_Mark | None"
    tail: "_Mark | None"

    def __init__(self):
        self.level = self.peak = self.total = 0
        self.head = self.tail = None
        self.dirty = False
        self.witness: Any = ()  # `_snap` read at the peak's own instant, kept with its segment

    def _snap(self) -> Any:
        return ()

    def commit(self):
        """The level at the end of one instant (frozen's edges sort each instant's ends before its starts)."""
        self.dirty = False
        tail, level = self.tail, self.level
        if tail is None:
            if level > self.peak:
                self.peak, self.witness = level, self._snap()
        elif level - self.total > tail.stored:
            tail.stored, tail.wit = level - self.total, self._snap()

    def mark(self):
        mark = _Mark(self.tail)
        if self.tail is None:
            self.head = mark
        else:
            self.tail.next = mark
        self.tail = mark
        return mark

    def settle(self, mark, alive):
        if mark.settled:
            return  # `result` read this level before the log said more
        mark.settled = True
        if alive:
            mark.delta += 1
            self.total += 1
        value = mark.stored + mark.delta
        if mark.prev is None:
            if value > self.peak:
                self.peak, self.witness = value, mark.wit
            self.head = mark.next
        else:
            if value > mark.prev.stored:
                mark.prev.stored, mark.prev.wit = value, mark.wit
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


class _Total(_Level):
    """UX-1859: a sandbox's job slots at once, over every driver in it; a new peak keeps the makes alive then."""

    __slots__ = ("box",)

    def __init__(self, box):
        super().__init__()
        self.box = box

    def _snap(self):
        live = {(p["pid"], " ".join(p["argv"])[:120]) for p in (self.box.makes or {}).values()}
        return sorted(live)[:CANDIDATES]

    def commit(self):
        super().commit()
        if self.box.ops is not None and self.box.ops and self.box.ops[-1] is not _COMMIT:
            self.box.ops.append(_COMMIT)

    def settle(self, mark, alive):
        super().settle(mark, alive)
        if self.box.ops is not None:
            self.box.ops.append((_S, mark, alive))


class _Residual(_Level):
    """The sandbox's total replayed without the slots a named process accounts for; a new peak keeps the makes then."""

    __slots__ = ("makes",)

    def __init__(self):
        super().__init__()
        self.makes = {}

    def _snap(self):
        return sorted(set(self.makes.values()))[:CANDIDATES]


_C, _S, _B, _M, _T = range(5)  # the total's ops a ceiling logs: commit, settle, bump, mark, a make's track
_COMMIT = (_C,)
_OWN, _SUB = "own", "subtree"  # a named process accounts its own jobs, or every job below it


def _covered(links, key, memo):
    """`key` or an ancestor of it accounts every job below it."""
    path = []
    while key is not None and key not in memo:
        up, mode = links.get(key, (None, None))
        if mode is _SUB:
            memo[key] = True
            break
        path.append(key)
        key = up
    hit = memo.get(key, False) if key is not None else False
    for step in path:
        memo[step] = hit
    return hit


def _residual(box):
    """UX-1859 (Codex on #417): the most job slots at once that no named process accounts for, and the makes then; a
    peak per named make subtracted from the sandbox's peak hides work in another phase."""
    links, memo, free, marks = box.links, {}, {}, {}
    level = _Residual()
    for op in box.ops:
        kind = op[0]
        if kind == _C:
            level.commit()
        elif kind == _T:
            if op[3] is None:
                level.makes.pop(op[1], None)
            else:
                level.makes[op[1]] = (op[2], op[3])
        elif kind == _S:
            if op[1] in marks:
                level.settle(marks.pop(op[1]), op[2])
        else:
            up = op[1]  # the job's parent
            if up not in free:
                free[up] = up is None or not (links.get(up, (None, None))[1] is _OWN or _covered(links, up, memo))
            if not free[up]:
                continue
            if kind == _B:
                level.level += op[2]
            else:
                marks[op[2]] = level.mark()
    return level.result() or 0, level.witness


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
#: The hook's START and END lines a sandbox with every process ENDed may go unwritten before it is read to its end;
#: one with a process that never ENDs (dash), `STALE_LINES`. A line of it after that starts it afresh: a rule on the
#: whole log's lines, so a shard that reads one sandbox in four decides alike (UX-3781).
IDLE_LINES, STALE_LINES = 1024, 65536


class _Sandbox:
    element: "str | None"
    first: "int | None"
    __slots__ = (
        "current", "ghosts", "roots", "pools", "rows", "heap", "seq", "newest", "group", "dirty", "final", "open",
        "touched", "attach", "parents", "wrapped", "total", "makes", "ceiling", "element", "first", "named",
        "ops", "links", "gaps",
    )  # fmt: skip

    def __init__(self, bindings, ceiling=None):
        self.current, self.ghosts, self.roots, self.pools, self.rows = {}, {}, {}, {}, []
        self.attach, self.parents, self.wrapped = {}, {}, {}
        for key, rows in (bindings or {}).items():  # UX-1856: an attach row waits for its image's START
            for t, pool, width_, word in sorted(rows, key=lambda row: row[0] or 0.0):
                if t is None:
                    self.wrapped.setdefault(key, {})[pool] = width_
                else:
                    self.attach.setdefault(key, []).append([t, pool, width_, word, False])
                    self.parents.setdefault(key[0], set()).add(key)
        self.heap, self.seq, self.dirty, self.final = [], itertools.count(), [], False
        self.newest = self.group = float("-inf")
        self.open = self.touched = 0
        self.total = self.makes = None  # made with the first job, the first make
        self.ceiling, self.element, self.first, self.named = ceiling, None, None, 0
        self.ops = [] if ceiling is not None else None  # the total's ops, replayed for the residual peak
        self.gaps: dict = {}  # UX-3390: a released unended job by its pid: its slot since it was last covered
        self.links: dict = {}  # a released process's key: (its parent's key, what it accounts)


class Fold:
    """Process heads in log order -> `{element: [escape, ...]}`; one sandbox's pids are one namespace.

    An unended START of a known pid with the same ppid is an exec (a new image); any other is a new
    process. A SIGKILLed process whose pid a sibling reuses reads as that sibling's exec: a known limit.
    UX-1565: each sandbox's births, deaths and execs are swept in time order, `slack` behind its newest line, into
    live counters: each process's slot and driver cover, each non-foreign ancestor's jobs and leaves at once. A
    process the log has not decided yet (no END, nothing under it that has one) is a pending segment, settled by
    what comes; a dead subtree is released into its parent's `_Stats`, a parent kept as a ghost for a late child."""

    def __init__(self, bindings=None, slack=None, ceiling=None, gate=None):
        self.bindings = bindings or {}
        self.slack = slack
        self.ceiling, self.gate = ceiling, gate  # UX-1859: the injected ceiling N, the gate's state, once per capture
        self._residue: list = []  # `(line, what it held)`, the first `RESIDUE`
        self._bare_n = 0
        self._sandboxes: dict = {}
        self._done: list = []  # the rows of sandboxes read to their end and dropped
        self._lines = 0
        self.authed = 0

    def _box(self, sandbox, line):
        """The sandbox's state, read to its end first when it has gone unwritten too long by the log's own lines."""
        self._lines = self._lines + 1 if line is None else line
        box = self._sandboxes.get(sandbox)
        if box is not None and self.slack is not None and self._stale(box):
            self._drop(sandbox)
            return None
        return box

    def _stale(self, box) -> bool:
        return self._lines - box.touched >= (STALE_LINES if box.open else IDLE_LINES)

    def _drop(self, sandbox) -> None:
        box = self._sandboxes.pop(sandbox)
        self._done += [(box.touched, *found) for found in _emitted(box)]

    def start(self, sandbox, head, inv=None, line=None):
        """`head` is `(element, pid, ppid, ts, cmd, jsauth[, framing[, start]])`; `jsauth` None when the START carried
        none, `framing` the START's `argv=` (UX-1554), None for a capture before it; `start` its `start=` (UX-1864).
        `inv` the START's `inv=`: only with one does a ledger row bind (UX-1856). `line` how many the hook had written with it."""
        element, pid, ppid, ts, cmd, jsauth, *rest = head
        framing = rest[0] if rest else None
        word, ident = split_auth(jsauth) if jsauth else (None, None)
        self.authed += word is not None
        box = self._box(sandbox, line)
        if box is None:
            box = self._sandboxes[sandbox] = _Sandbox(self.bindings.get(inv) if inv else None, self.ceiling)
            box.element, box.first = element, pid
        proc = box.current.get(pid)
        if proc is not None and proc["end"] is None and proc["ppid"] == ppid:
            proc.update(cmd=cmd, framing=framing, word=word, ident=ident)
            _name(proc)
            _bind(box, proc, (pid, ppid, rest[1] if len(rest) > 1 else None), ts)
            for kid in proc["children"].values():
                _relay(box, kid)  # an exec into a relay: the pipe its children already carry is inside the pool
            _place(box, proc)
            _push(box, ts, 1, proc, _EXEC)
        elif proc is None and _unended_ghost(box, pid, ppid):
            proc = _resurrect(box, pid)  # an exec of a process released unended
            _alive_again(box, proc, ts)
            proc.update(cmd=cmd, framing=framing, word=word, ident=ident)
            _name(proc)
            _bind(box, proc, (pid, ppid, rest[1] if len(rest) > 1 else None), ts)
        else:
            parent = box.current.get(ppid)
            if parent is None and ppid in box.ghosts:
                parent = _resurrect(box, ppid)
            _alive_again(box, parent, ts)
            box.ghosts.pop(pid, None)
            _forget(box, pid)
            proc = _new(box, parent, (pid, ppid, element, cmd, framing, word, ident, ts, None, None))
            _bind(box, proc, (pid, ppid, rest[1] if len(rest) > 1 else None), ts)
            box.open += 1
            _push(box, ts, 1, proc, _BIRTH)
        if (
            "MAKEFLAGS" in cmd
            and proc["name"] in _MAKES
            and framing not in PARTIAL
            and assigned_bare_j(proc["argv"][1:])
        ):
            self._bare_n += 1  # every image's START: a reused pid is another make
            if len(self._residue) < RESIDUE:
                found = {"element": element, "pid": pid, "cmd": " ".join(proc["argv"])[:120]}
                self._residue.append((self._lines, found))
        self._advance(sandbox, box, ts)

    def end(self, sandbox, pid, ts, cpu_us, line=None):
        box = self._box(sandbox, line)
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
            _push(box, ts, 0, proc, _DEATH)
            _extend(box, proc["parent"], ts)
        self._advance(sandbox, box, ts)

    def _advance(self, sandbox, box, ts):
        if ts > box.newest:
            box.newest = ts
        if self.slack is None:
            return
        if box.heap and box.heap[0][0] < box.newest - self.slack:
            _sweep(box, box.newest - self.slack)
        box.touched = self._lines
        boxes = self._sandboxes
        boxes[sandbox] = boxes.pop(sandbox)  # the least recently written first
        for _ in range(2):
            name, old = next(iter(boxes.items()))
            if self._stale(old):
                self._drop(name)
            elif self._lines - old.touched >= IDLE_LINES:
                boxes[name] = boxes.pop(name)  # a process of it may still END: look again later
            else:
                return

    def notes(self) -> dict:
        """What the capture records beside its rows: the ceiling, the gate's state, the bare `-j` assignments read."""
        return {
            "ceiling": self.ceiling,
            "gate": self.gate,
            "bare_j_assigned": [found for _line, found in self._residue],
            "bare_j_count": self._bare_n,
        }

    def settle(self) -> None:
        """Every sandbox read to its end: what is left is rows and counts, which `absorb` adds up."""
        for sandbox in list(self._sandboxes):
            self._drop(sandbox)
        self.bindings = {}

    def absorb(self, other: "Fold") -> None:
        """UX-3781: another shard's settled fold; no sandbox is in two."""
        self._done += other._done
        self._residue = sorted(self._residue + other._residue, key=lambda held: held[0])[:RESIDUE]
        self._bare_n += other._bare_n
        self.authed += other.authed

    def escapes(self) -> dict:
        self.settle()
        out: dict = {}
        for _line, element, row in sorted(self._done, key=lambda found: found[0]):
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
    total = (box.total.result() if box.total else 0) or 0  # no END: every job settled unconfirmed, no peak
    if box.ceiling is None or total <= box.ceiling:
        return out
    peak, witness = _residual(box) if box.named else (total, box.total.witness)
    if peak > box.ceiling:
        out.append((box.element, _sandbox_row(box, peak, total, witness)))
    return out


def _sandbox_row(box, peak, total, witness):
    """UX-1859: the element's row at sandbox scope: the peak against the ceiling, the makes alive then, none blamed."""
    return {
        "pid": box.first, "reason": SANDBOX, "cmd": "", "argv": "sandbox",  # no process's own text labels it
        "width": None, "parent": None, "pool_auth": None, "foreign_auths": [], "descendants": 0,
        "descendant_cpu_us": None, "descendant_cpu_measured": 0, "descendants_top": [], "wall_us": None,
        "width_used": peak, "width_used_source": "observed peak", "longest_job_us": None, "useful_width": None,
        "idle_tokens": None, "saving_bound_us": None, "slots": peak, "total_slots": total, "ceiling": box.ceiling,
        "candidates": [{"pid": p, "cmd": c} for p, c in witness],
    }  # fmt: skip


def _new(box, parent, fields, attach=True):
    pid, ppid, element, cmd, framing, word, ident, start, end, cpu_us = fields
    proc = {
        "pid": pid, "ppid": ppid, "element": element, "cmd": cmd, "framing": framing, "word": word, "ident": ident,
        "parent": parent, "children": {}, "kids": False, "start": start, "end": end, "cpu_us": cpu_us,
        "sub_end": end, "open": 0, "state": _NEW, "sdrv": None, "c": 0, "sumc": 0, "ncov": 0, "livekids": 0,
        "check": None, "key": next(box.seq), "jobs": None, "own": None, "leaves": None, "jobm": None, "leafm": None, "stats": None, "fchild": False,
        "lmax": None, "gap": None, "counted": False, "released": False, "fo": False, "up": None, "bound": None, "binds": False,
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
    nearest unreleased ancestor's sums, which hold its released ones'; its slot ran to here."""
    ghost = box.ghosts[pid]
    if ghost[8] is not None:
        return
    box.ghosts[pid] = (*ghost[:8], ts, cpu_us, ghost[-1])
    if pid in box.gaps:
        _push(box, ts, 0, box.gaps.pop(pid), _RAN)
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
    """A released parent's ghost, back for a late child or its own exec, counted once: dead where it ENDed (a hook's
    stale-pid END, UX-1620); else quiet, as is every unended ancestor released before it."""
    line = [pid]
    while _unended_ghost(box, *box.ghosts[line[-1]][:2]) and _is_ghost(box, box.ghosts[line[-1]][-1]):
        line.append(box.ghosts[line[-1]][1])
    proc: Any = None
    for back in reversed(line):
        fields, old = box.ghosts.pop(back), box.gaps.pop(back, None)
        parent = proc or _now(box, fields[-1])
        proc = _new(box, parent, fields[:-1], attach=parent is not None and not parent["released"])
        ended = proc["end"] is not None
        proc.update(state=_DEAD, sdrv=proc["drv"], kids=True, counted=ended or _EXEC)
        if not ended:
            proc["gap"] = (old and old["gap"]) or ()
        _place(box, proc, relay=False)
        box.open += not ended
    return proc


def _same(proc, ppid, start) -> bool:
    return (proc["ppid"], proc["start"]) == (ppid, start)


def _is_ghost(box, proc) -> bool:
    """The released `proc` is the one its pid's ghost keeps."""
    if proc is None or not proc["released"]:
        return False
    ghost = box.ghosts.get(proc["pid"])
    return ghost is not None and _same(proc, ghost[1], ghost[7])


def _now(box, proc):
    """A released process as it stands now: itself, or the one `_resurrect` made of it."""
    back = box.current.get(proc["pid"]) if proc is not None and proc["released"] else None
    return back if back is not None and _same(proc, back["ppid"], back["start"]) else proc


def _alive_again(box, node, ts):
    """UX-3390: each unended process from `node` up that was read as dead ran on to `ts` and lives from there. Over one
    not quiet, none is."""
    while node is not None and node["end"] is None and node["gap"] is not None and node["state"] == _DEAD:
        _push(box, ts, 0, node, _RAN)
        node["state"] = _NEW
        _push(box, ts, 1, node, _BIRTH)
        node = node["parent"]


def _forget(box, pid):
    """A process whose ghost goes: nothing can say any more that it ran past its last child's END."""
    gone = box.gaps.pop(pid, None)
    if gone is not None:
        _settle(gone, "gap", False)


def _bind(box, proc, ids, ts):
    """UX-1856: an image's START opens its scope; an attach row binds the first START of its (pid, start) at or after
    its t with no START of a child of that pid between, a wrapper relay's rows every START of its (pid, start)."""
    pid, ppid, start = ids
    for key in box.parents.get(ppid, ()):
        for row in box.attach.get(key, ()):
            row[4] = row[4] or row[0] <= ts  # a child of an image this row's START never showed
    if proc["bound"] and proc["bound"][-1][1] is None:
        proc["bound"][-1][1] = ts  # an exec in place ends the last image's scope
    rows = box.attach.get((pid, start), ())
    due = [row for row in rows if row[0] <= ts]
    if due:
        box.attach[(pid, start)] = [row for row in rows if row[0] > ts]
    pools = {row[1]: row[2] for row in due if not row[4]}
    words = {row[3] for row in due if not row[4] and row[3]}
    attached = bool(pools)
    pools.update(box.wrapped.get((pid, start), {}))
    if pools:
        proc["bound"] = [*(proc["bound"] or []), [ts, None, pools, words, attached]]
        proc["root"]["binds"] = True


def _scope(anc, child):
    """`anc`'s binding of the image `child` was born under, or None."""
    born = child["start"]
    for binding in anc["bound"] or ():
        if binding[0] <= born and (binding[1] is None or born < binding[1]):
            return binding
    return None


def _attached(anc, child):
    """True when an `attached` row binds the image of `anc` that `child` was born under."""
    binding = _scope(anc, child)
    return binding is not None and binding[4]


def _inside(proc, ident):
    """UX-1856: the binding of an ancestor's image `proc` is under whose pools hold `ident`, or None."""
    if ident is None or not proc["root"]["binds"]:
        return None
    child, anc = proc, proc["parent"]
    while anc is not None:
        binding = _scope(anc, child)
        if binding is not None and ident in binding[2]:
            return binding
        child, anc = anc, anc["parent"]
    return None


def _relay(box, proc):
    """A relay's make child's pipe is inside the pool: read off the processes, no ledger row needed."""
    parent = proc["parent"]
    if (
        parent is not None
        and proc["ident"] not in (None, proc["root"]["ident"])
        and is_relay(parent["cmd"], parent["framing"])
    ):
        box.pools[proc["ident"]] = width(parent["cmd"], parent["framing"])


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
        elif tag is _RAN:
            _settle(proc, "gap", True)
        elif tag is _DEATH:
            _death(box, proc, ts)
        elif tag is _EXEC:
            _exec(box, proc, ts)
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
    if proc["gap"]:
        _settle(proc, "gap", True)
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
    if proc["sdrv"] and not final:
        return  # a make or a ninja writes its END unless it was killed: silent, it still covers its job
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
    if not final and proc["state"] == _DEAD:
        proc["gap"] = (_marks(box, proc, "jobs") if _is_job(proc) else None) or ()
    _try_release(box, proc)


def _live(box, proc):
    was = _covering(proc)
    proc["state"] = _LIVE
    if proc["name"] in _MAKES:
        _track(box, proc, True)
    if proc["sdrv"]:
        _flip(box, proc, was)
    else:
        _recalc(box, proc)
    parent = proc["parent"]
    if parent is not None:
        parent["livekids"] += 1
        if parent["state"] == _PENDING:  # its END is not swept yet, known or not
            if parent["jobm"]:
                _settle(parent, "jobm", True)
            _live(box, parent)


def _die(box, proc, ts, state):
    was = _covering(proc)
    proc["state"] = state
    _track(box, proc, False)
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


def _is_job(proc) -> bool:
    return proc["parent"] is not None and proc["parent"]["sdrv"] and not proc["sdrv"]


def _pend(box, proc):
    """Pending from now: a job's +1 kept as a segment in each ancestor's jobs until it settles."""
    proc["state"] = _PENDING
    if _is_job(proc):
        proc["jobm"] = _marks(box, proc, "jobs")


def _track(box, proc, alive):
    """The makes alive now, for a sandbox row's candidates."""
    if box.ops is not None and (alive or (box.makes and id(proc) in box.makes)):
        box.ops.append((_T, proc["key"], proc["pid"], " ".join(proc["argv"])[:120] if alive else None))
    if alive:
        box.makes = box.makes or {}
        box.makes[id(proc)] = proc
    elif box.makes:
        box.makes.pop(id(proc), None)


def _exec(box, proc, ts):
    """An exec into (or out of) a driver after its START was swept: its live children change role (job or not)."""
    if proc["state"] == _LIVE:
        _track(box, proc, proc["name"] in _MAKES)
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
        if proc["check"] is None:
            _check_at(box, proc, ts)  # as a make it was not read as quiet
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


def _levels(box, proc, kind):
    """`proc`'s non-foreign ancestors' levels of `kind` (an escape counts its strict descendants); a job's also its
    driver parent's own count of slots (UX-1859) and the sandbox's total."""
    if proc["root"]["word"] is None:
        return
    node = proc["up"]
    parent = proc["parent"]
    while node is not None:
        level = node[kind]
        if level is None:
            level = node[kind] = _Level()
        yield level
        node = node["up"]
    if kind == "jobs":
        parent["own"] = parent["own"] or _Level()  # a foreign parent's is never read
        yield parent["own"]
        box.total = box.total or _Total(box)
        yield box.total


def _dirty(box, level):
    if not level.dirty:
        level.dirty = True
        box.dirty.append(level)


def _bump(box, proc, kind, step):
    for level in _levels(box, proc, kind):
        level.level += step
        _dirty(box, level)
        if level is box.total and box.ops is not None:
            box.ops.append((_B, proc["parent"]["key"], step))


def _marks(box, proc, kind):
    out = []
    for level in _levels(box, proc, kind):
        out.append((level, level.mark()))
        _dirty(box, level)
        if level is box.total and box.ops is not None:
            box.ops.append((_M, proc["parent"]["key"], out[-1][1]))
    return out or None


def _settle(proc, field, alive):
    for level, mark in proc[field] or ():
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


def _accounts(box, proc):
    """What a named process takes out of the sandbox's sum: a make only over its relay's width its own jobs, any other
    every job below it; the replay subtracts each slot once, at the instants it ran."""
    if proc["own"] is not None and not proc["fchild"] and _relay_widths(proc, box.pools) is not None:
        return _OWN
    return _SUB


def _link(box, proc, parent, reason):
    """A released parent's place for the replay: its own parent's key and what it accounts, if named."""
    if box.ops is None or not proc["kids"]:  # no ceiling, or a leaf, which is no job's parent
        return
    mode = _accounts(box, proc) if reason else None
    box.named += mode is not None
    box.links[proc["key"]] = (parent["key"] if parent is not None else None, mode)


def _release(box, proc, foreign, reason):
    """Fold a dead, complete subtree into its parent; keep its escape row, if any; the parent's, if no parent left."""
    stats = proc["stats"] or _Stats()
    if reason:
        box.rows.append((_row(proc, reason, stats), proc))
        box.rows[-1][0]["pool_auth"] = proc["root"]["word"]
    pid, parent = proc["pid"], proc["parent"]
    _link(box, proc, parent, reason)
    proc["released"] = True
    box.open -= proc["end"] is None
    if box.current.get(pid) is proc:
        del box.current[pid]
        if proc["kids"]:
            _ghost(box, proc)
    if proc["stats"] is not None or proc["jobs"] is not None:
        proc.update(stats=None, jobs=None, own=None, leaves=None)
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
    _forget(box, proc["pid"])
    if proc["gap"] and proc["end"] is None:
        box.gaps[proc["pid"]] = proc
    ghosts[proc["pid"]] = (proc["pid"], *fields, parent)
    if len(ghosts) > GHOSTS:
        oldest = next(iter(ghosts))
        del ghosts[oldest]
        _forget(box, oldest)


def _longest(leaf):
    """A leaf's span inside each non-foreign ancestor's life (UX-1566): one unended now ENDs after it, or never."""
    node = leaf["up"]
    while node is not None:
        high = leaf["end"] if node["end"] is None else min(leaf["end"], node["end"])
        span = high - max(leaf["start"], node["start"])
        node["lmax"] = span if node["lmax"] is None else max(node["lmax"], span)
        node = node["up"]


def _relay_widths(proc, subpools):
    """The widths of the relay pool a make runs on (its relay's, or the attached row's), None when it runs on none."""
    ident = proc["ident"]
    binding = _inside(proc, ident)
    if ident is not None and ident in (subpools or {}):
        return [subpools[ident], *([binding[2][ident]] if binding else [])]
    if binding is not None:
        return [binding[2][ident]]
    bound = proc["bound"]
    return list(bound[-1][2].values()) if bound and bound[-1][1] is None and bound[-1][4] else None  # fed by a relay


def _reason(proc, foreign, fchild, subpools):
    """`OWN_POOL` for a non-foreign parent of a foreign process, a make with its own width, or a make on a relay whose
    own job slots exceed the relay's width (UX-1859); `NO_CLIENT` for a client-less driver under the root's auth that
    ran a child; else None."""
    if foreign or proc["root"]["word"] is None:
        return None
    if fchild:
        return OWN_POOL
    if proc["name"] in _MAKES:  # UX-2062: a make whose recipe stripped MAKEFLAGS carries no word and is named too
        widths = _relay_widths(proc, subpools)
        if widths is None:
            if is_make(proc["cmd"], proc["framing"]) and width(proc["cmd"], proc["framing"]):
                return OWN_POOL
        else:
            known = [w for w in widths if isinstance(w, int)]
            if known and proc["own"] is not None and (proc["own"].result() or 0) > max(known):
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
    root, ident = proc["root"], proc["ident"]
    if ident is not None and ident in (subpools or {}):
        return False
    binding = _inside(proc, ident)
    if binding is not None:
        if proc["word"].startswith("fifo:"):
            binding[3].add(proc["word"])  # the bound pool's fifo word, for an unresolved one below it
        return False
    if ident is not None and root["ident"] is not None:
        return ident != root["ident"]
    ref, child = proc["parent"], proc
    # UX-2044: an image an attach row binds is the reference, though a later exec in place reads no pool (its fd closed)
    while ref is not None and ref["ident"] is None and ref is not root and not _attached(ref, child):
        ref, child = ref["parent"], ref
    binding = _scope(ref, child) if ref is not None and ident is None else None
    if binding is not None and proc["word"] in binding[3]:
        return False  # UX-1856: an unresolved one on the bound pool's word
    if ref is None or ref is root:
        return proc["word"] != root["word"]
    return _foreign(ref, subpools) or proc["word"] != ref["word"]


def _name(proc):
    """The program's own argv, its basename and whether it is a driver (`make`, a ninja or a samurai: its children
    are the jobs, each one slot), read once per image."""
    argv = proc["argv"] = program_argv(proc["cmd"], proc["framing"])
    proc["name"] = os.path.basename(argv[0]) if argv else ""
    proc["drv"] = proc["name"] in _DRIVERS
