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
tracer feeds it parsed heads and the relays' rows.
"""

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
_SIGNED = re.compile(r"^\+[0-9]")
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


#: make's long options that take the next word as their value, as `wrappers/_common.sh`'s `bga_make_scan` reads them.
_LONG_VALUED = frozenset(
    {
        "--directory",
        "--file",
        "--makefile",
        "--include-dir",
        "--old-file",
        "--assume-old",
        "--new-file",
        "--assume-new",
        "--what-if",
        "--eval",
        "--jobserver-style",
        "--jobserver-auth",
        "--jobserver-fds",
        "--sync-mutex",
    }
)


def _jval(following: str, at: int):
    """A `-j` with no value attached takes the next word when it is all digits (make's own rule), else is unlimited."""
    return (following, at + 1) if _DIGITS.match(following) else (UNLIMITED, at)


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


def jobs_word(args: list) -> str:
    """The last `-j`'s value as make's getopt reads `args` (`bga_make_scan`'s port): clustered short options
    (`-kj4`), a value-taking one eating the next word, `--` ending them; `unlimited` for a bare one, '' for none.
    A decimal width loses its sign and leading zeros (`+04` -> `4`, `00` -> `0`)."""
    found, at = "", 0
    while at < len(args):
        arg, at = args[at], at + 1
        following = args[at] if at < len(args) else ""
        if arg == "--":
            break
        if arg.startswith("--jobs="):
            found = arg[len("--jobs=") :]
        elif arg == "--jobs":
            found, at = _jval(following, at)
        elif arg in _LONG_VALUED:
            at += 1
        elif arg.startswith("-") and not arg.startswith("--"):
            found, at = _cluster(arg[1:], following, at, found)
    found = found[1:] if _SIGNED.match(found) else found
    return (found.lstrip("0") or "0") if _DIGITS.match(found) else found


def width(cmd: str, framing=None):
    """The last `-j`'s N when N > 1 (`jobs_word`), `UNLIMITED` for a bare `-j`/`--jobs`, else None: always None
    (unknown) for a cut or unread argv, whose last `-j` may be past the cut."""
    if framing in PARTIAL:
        return None
    found = jobs_word(program_argv(cmd, framing)[1:])
    if found == UNLIMITED:
        return UNLIMITED
    if not _DIGITS.match(found) or len(found) > len(str(RELAY_MAX)):
        return None  # past the relay, make's own wrap: unknown here
    return int(found) if int(found) > 1 else None


def is_make(cmd: str, framing=None) -> bool:
    argv = program_argv(cmd, framing)
    return bool(argv) and os.path.basename(argv[0]) in _MAKES


def gain_bound(work_us, wall_us, used, idle=None):
    """`(useful width, saving bound us)`: useful width is work over wall, a lower bound with no dependency
    graph; the saving is at most `(min(useful, used + idle) - used) / useful * wall`, idle unbounded when
    unknown. None where an input is."""
    if not work_us or not wall_us or not isinstance(used, int):
        return None, None
    useful = work_us / wall_us
    reach = useful if idle is None else min(useful, used + idle)
    return useful, max(0, round((reach - used) / useful * wall_us))


def is_relay(cmd: str, framing=None) -> bool:
    """UX-1543: the `make` wrapper that became `bga-token relay N` - a static binary the hook never sees, so its pid
    keeps the wrapper's own START (`sh .../wrappers/make -jN`). A wrapper that exec'd make reads as that make.
    A cut wrapper argv (UX-1554) may hold its `-jN` past the cut: one with a new pipe below it is a relay."""
    argv = program_argv(cmd, framing)
    script = argv[1] if len(argv) > 1 else ""
    named = os.path.basename(script) in _MAKES and os.path.basename(os.path.dirname(script)) == "wrappers"
    return named and (framing == "cut" or isinstance(width(cmd, framing), int))


def relay_subpools(rows) -> dict:
    """UX-1543: `{(dev, ino): width}` from the relays' ledger rows - each a sub-pool inside the pool."""
    out: dict = {}
    for row in rows or []:
        dev, _, ino = str(row.get("subpool") or "").partition(":") if isinstance(row, dict) else ("", "", "")
        if dev.isdigit() and ino.isdigit() and isinstance(row.get("width"), int):
            out[(int(dev), int(ino))] = row["width"]
    return out


class Fold:
    """Process heads in log order -> `{element: [escape, ...]}`; one sandbox's pids are one namespace.

    An unended START of a known pid with the same ppid is an exec (a new image); any other is a new
    process. A SIGKILLed process whose pid a sibling reuses reads as that sibling's exec: a known limit."""

    def __init__(self, subpools=None):
        self.subpools = subpools or {}
        self._sandboxes: dict = {}
        self._current: dict = {}
        self.authed = 0

    def start(self, sandbox, head):
        """`head` is `(element, pid, ppid, ts, cmd, jsauth[, framing])`; `jsauth` None when the START carried none,
        `framing` the START's `argv=` (UX-1554), None for a capture before it."""
        element, pid, ppid, ts, cmd, jsauth, *rest = head
        framing = rest[0] if rest else None
        key = (sandbox, pid)
        proc = self._current.get(key)
        word, ident = split_auth(jsauth) if jsauth else (None, None)
        self.authed += word is not None
        if proc is not None and not proc["ended"] and proc["ppid"] == ppid:
            proc.update(cmd=cmd, framing=framing, word=word, ident=ident)
            return
        parent = self._current.get((sandbox, ppid))
        proc = {"pid": pid, "ppid": ppid, "element": element, "cmd": cmd, "framing": framing, "word": word}
        proc["ident"] = ident
        proc.update(parent=parent, children=[], ended=False, cpu_us=None, start=ts, end=None)
        proc["root"] = parent["root"] if parent else proc
        if parent:
            parent["children"].append(proc)
        self._current[key] = proc
        self._sandboxes.setdefault(sandbox, []).append(proc)

    def end(self, sandbox, pid, ts, cpu_us):
        proc = self._current.get((sandbox, pid))
        if proc is not None and not proc["ended"]:
            proc["ended"], proc["end"], proc["cpu_us"] = True, ts, cpu_us

    def escapes(self) -> dict:
        out: dict = {}
        for procs in self._sandboxes.values():
            for escape in _classify(procs, self.subpools):
                out.setdefault(escape.pop("element"), []).append(escape)
        for rows in out.values():
            rows.sort(key=lambda row: row["pid"])
        return out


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


def _no_client(proc) -> bool:
    argv = program_argv(proc["cmd"], proc["framing"])
    return bool(argv) and os.path.basename(argv[0]) in _NO_CLIENT


def _minters(procs: list, subpools=None) -> dict:
    """`{id: (escape, reason)}`: the non-foreign parent of each outermost foreign process, each make with its own
    width, and each client-less driver under the root's auth that ran a child."""
    minted: dict = {}
    for proc in procs:
        if _foreign(proc, subpools):
            minter = proc["parent"]
            if not _foreign(minter, subpools):
                minted[id(minter)] = (minter, OWN_POOL)
            continue
        if proc["root"]["word"] is not None and proc["children"] and _no_client(proc):  # `samu --version` ran none
            minted.setdefault(id(proc), (proc, NO_CLIENT))
        if proc["root"]["word"] is not None and proc["word"] is not None:
            on_relay = proc["ident"] is not None and proc["ident"] in (subpools or {})  # its width is the relay's
            if not on_relay and is_make(proc["cmd"], proc["framing"]) and width(proc["cmd"], proc["framing"]):
                minted[id(proc)] = (proc, OWN_POOL)
    return minted


def _subtree(proc) -> list:
    out, stack = [], list(proc["children"])
    while stack:
        child = stack.pop()
        out.append(child)
        stack.extend(child["children"])
    return out


def _peak(leaves: list, end=lambda p: p["end"]):
    return _spans_peak([(p["start"], end(p)) for p in leaves])


def _spans_peak(spans: list):
    edges = sorted(edge for start, stop in spans if stop is not None for edge in ((start, 1), (stop, -1)))
    level = peak = 0
    for _ts, step in edges:
        level += step
        peak = max(peak, level)
    return peak or None


def _wall_us(minter, ended: list):
    """The escape's own lifetime, which holds its children's exec time; else its ended subtree's span."""
    if minter["end"] is not None:
        return round((minter["end"] - minter["start"]) * 1e6)
    return round((max(p["end"] for p in ended) - min(p["start"] for p in ended)) * 1e6) if ended else None


def _relayed(procs: list) -> dict:
    """`{(dev, ino): width}` of the pipes relays handed their makes, read off the processes: no ledger row needed,
    so a relay that never acquired, or one nested under another (its ledger unset), is inside the pool too."""
    return {
        proc["ident"]: width(proc["parent"]["cmd"], proc["parent"]["framing"])
        for proc in procs
        if proc["parent"] is not None
        and proc["ident"] not in (None, proc["root"]["ident"])
        and is_relay(proc["parent"]["cmd"], proc["parent"]["framing"])
    }


def _is_driver(proc) -> bool:
    """A make, a ninja or a samurai by its program's name: its children are the jobs, each one slot."""
    argv = program_argv(proc["cmd"], proc["framing"])
    return bool(argv) and os.path.basename(argv[0]) in _DRIVERS


def _merge(intervals) -> list:
    """Sorted intervals, overlapping or touching ones joined: `_gaps` reads a union the same as its parts."""
    out: list = []
    for start, stop in sorted(intervals):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], stop))
        else:
            out.append((start, stop))
    return out


def _gaps(start, end, driven: list):
    """`[start, end)` less the driven intervals (each a driver's life: its slot is their implicit token then), and
    the driven part inside it."""
    gaps, at = [], start
    for lo, hi in driven:
        if lo > at:
            gaps.append((at, min(lo, end)))
        at = max(at, hi)
    if at < end:
        gaps.append((at, end))
    return gaps, [(max(lo, start), min(hi, end)) for lo, hi in driven if max(lo, start) < min(hi, end)]


def _clip(spans, cover: list) -> list:
    return [(max(a, lo), min(b, hi)) for a, b in spans for lo, hi in cover if max(a, lo) < min(b, hi)]


def _slot_spans(start, end, fixed: list, open_at, beside) -> list:
    """A non-driver's slot: its life (to its subtree's last END) less its driver descendants', and while one runs,
    its other children's own slots (`+$(MAKE) & tool; wait`: the tool runs beside the sub-make's jobs)."""
    if end is None:
        return []
    driven = _merge([*fixed, (open_at, end)]) if open_at is not None else fixed
    gaps, cover = _gaps(start, end, driven)
    return [*gaps, *_clip(beside, cover)] if cover else gaps


def _slots(procs: list) -> dict:
    """`{id: slot spans}` for every non-driver, bottom-up in one pass (parents START before their children)."""
    last, sub, drv, spans = {}, {}, {}, {}
    for proc in reversed(procs):
        kids = proc["children"]
        below = max((sub[id(k)] for k in kids if sub[id(k)] is not None), default=None)
        sub[id(proc)] = below if proc["end"] is None else max(proc["end"], below if below is not None else proc["end"])
        last[id(proc)] = proc["end"] if proc["end"] is not None else below
        fixed = _merge([iv for k in kids for iv in drv[id(k)][0]])
        open_at = min((drv[id(k)][1] for k in kids if drv[id(k)][1] is not None), default=None)
        if not _is_driver(proc):
            beside = [span for k in kids if id(k) in spans for span in spans[id(k)]]
            spans[id(proc)] = _slot_spans(proc["start"], last[id(proc)], fixed, open_at, beside)
        elif last[id(proc)] is not None:
            fixed = _merge([*fixed, (proc["start"], last[id(proc)])])
        else:
            open_at = proc["start"] if open_at is None else min(open_at, proc["start"])
        drv[id(proc)] = (fixed, open_at)
    return spans


def _jobs_peak(under: list, slots: dict):
    """The most jobs at once: a driver's children that are no driver themselves (`_slot_spans`); else the leaves."""
    jobs = [p for p in under if p["parent"] is not None and _is_driver(p["parent"]) and not _is_driver(p)]
    if not jobs:
        return _peak([p for p in under if not p["children"]])
    return _spans_peak([span for job in jobs for span in slots[id(job)]])


def _classify(procs: list, subpools=None) -> list:
    rows = []
    subpools = {**(subpools or {}), **_relayed(procs)}
    slots = _slots(procs)
    for minter, reason in _minters(procs, subpools).values():
        under = _subtree(minter)
        parent = minter["parent"]
        measured = [p for p in under if p["cpu_us"] is not None]
        heavy = sorted(measured, key=lambda p: (-p["cpu_us"], p["pid"]))[:TOP_DESCENDANTS]
        wall_us = _wall_us(minter, [p for p in under if p["end"] is not None])
        work_us = sum(p["cpu_us"] for p in measured) if len(measured) == len(under) else None
        argv_width = width(minter["cmd"], minter["framing"])
        used = argv_width if isinstance(argv_width, int) else _jobs_peak(under, slots)
        useful, saving = gain_bound(work_us, wall_us, used)
        rows.append(
            {
                "element": minter["element"],
                "pid": minter["pid"],
                "reason": reason,
                "cmd": " ".join(program_argv(minter["cmd"], minter["framing"])),
                "argv": minter["framing"] or "unframed",
                "width": argv_width,
                "parent": {"pid": parent["pid"], "cmd": " ".join(program_argv(parent["cmd"], parent["framing"]))}
                if parent
                else None,
                "pool_auth": minter["root"]["word"],
                "foreign_auths": sorted({p["word"] for p in under if _foreign(p, subpools)}),
                "descendants": len(under),
                "descendant_cpu_us": work_us,
                "descendant_cpu_measured": len(measured),
                "descendants_top": [
                    {
                        "pid": p["pid"],
                        "cmd": " ".join(program_argv(p["cmd"], p["framing"]))[:120],
                        "cpu_us": p["cpu_us"],
                    }
                    for p in heavy
                ],
                "wall_us": wall_us,
                "width_used": used,
                "width_used_source": "argv" if isinstance(argv_width, int) else "observed peak",
                "useful_width": round(useful, 2) if useful is not None else None,
                "idle_tokens": None,
                "saving_bound_us": saving,
            }
        )
    return rows
