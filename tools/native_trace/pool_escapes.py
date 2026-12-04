"""UX-1542: the processes that left their sandbox's jobserver pool, read off the hook's START `jsauth=`.

The injected auth is a process tree's root's own (bwrap's `--setenv` hands it to every process); a root
with none was injected nothing, and nothing under it escapes. A process is under a **foreign** auth when
its `dev:ino` differs from the root's (both resolved), else when its word differs from its nearest
ancestor's that resolved (a plain recipe's fds are closed; a `9,9` re-export is the same pipe). The
**escape** is the process that minted that foreign pool (the parent of the outermost foreign process),
or a make whose argv carries `-jN` (N > 1) or a bare `-j` beside the root's auth: a bare `-j` hands its
children no auth. Its descendants are its whole subtree. A relay's pipe (UX-1543: its ledger rows'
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
_DRIVERS = _MAKES | {"ninja"}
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
    """A `-j` with no value attached takes the next word when it is all digits, or empty (make 4.4.1's own rule), else
    is unlimited; `following` is NUL past the last word, which no argv word can be."""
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


def jobs_word(args: list) -> str:
    """The last `-j`'s value as make 4.4.1 reads `args` (`bga_make_scan`'s port): clustered short options (`-kj4`),
    a value-taking one eating the next word, a long option by its exact name or unambiguous prefix, `--` ending them;
    `unlimited` for a bare one, '' for none. A value reads as strtoul: whitespace, a sign, digits (`+04` -> `4`), a
    negative wrapped mod 2^32 (UINT_MAX past 2^64); one make refuses (empty, 0, no number) ends the read as written."""
    # make 4.4.1's long options, `_common.sh`'s `bga_make_longs`: name -> its option (`:r`: takes the next word).
    longs = dict(
        re.findall(
            r"([a-z-]+):(\S*)",
            """always-make:B: assume-new:W:r assume-old:o:r check-symlink-times:L: debug:D: directory:C:r
            dry-run:n: environment-overrides:e: eval:E:r file:f:r help:h: ignore-errors:i: include-dir:I:r jobs:j:
            jobserver-auth:A:r jobserver-fds:F:r jobserver-style:Y:r just-print:n: keep-going:k: load-average:l:
            makefile:f:r max-load:l: new-file:W:r no-builtin-rules:r: no-builtin-variables:R: no-keep-going:S:
            no-print-directory:P: no-silent:Q: old-file:o:r output-sync:O: print-data-base:p: print-directory:w:
            question:q: quiet:s: recon:n: shuffle:U: silent:s: stop:S: sync-mutex:M:r touch:t: trace:T: version:v:
            warn-undefined-variables:V: what-if:W:r""",
        )
    )

    def option(name):
        named = {longs[n] for n in longs if n.startswith(name)}
        return longs.get(name) or (named.pop() if len(named) == 1 else "")

    def strtoul(value):
        read = re.fullmatch(r"[ \t\n\v\f\r]*([+-]?)([0-9]+)", value)
        if not read:
            return value, True
        digits = read[2].lstrip("0") or "0"
        wrapped = str(-int(digits) % 2**32) if len(digits) <= 20 and int(digits) < 2**64 else "4294967295"
        digits = wrapped if read[1] == "-" and digits != "0" else digits
        return digits, digits == "0"

    found, at = "", 0
    while at < len(args) and args[at] != "--":
        arg, at = args[at], at + 1
        following, value, bare = args[at] if at < len(args) else "\0", "\0", False
        if arg.startswith("--"):
            name, eq, attached = arg[2:].partition("=")
            meant, bare = option(name), not eq
            jval = (attached, at) if eq else _jval(following, at)
            value, at = jval if meant == "j:" else (value, at + (meant.endswith(":r") and not eq))
        elif arg.startswith("-"):
            value, at = _cluster(arg[1:], following, at, value)
            bare = arg.endswith("j")
        unread = value == "\0"
        found, refused = (
            (found, False) if unread else (UNLIMITED, False) if bare and value == UNLIMITED else strtoul(value)
        )
        if refused:
            return found
    return found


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


def _minters(procs: list, subpools=None) -> dict:
    minted: dict = {}
    for proc in procs:
        if _foreign(proc, subpools):
            top = proc
            while _foreign(top["parent"], subpools):
                top = top["parent"]
            minter = top["parent"] or top
            minted[id(minter)] = minter
        elif proc["root"]["word"] is not None and proc["word"] is not None:
            on_relay = proc["ident"] is not None and proc["ident"] in (subpools or {})  # its width is the relay's
            if not on_relay and is_make(proc["cmd"], proc["framing"]) and width(proc["cmd"], proc["framing"]):
                minted[id(proc)] = proc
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


def _last_end(proc):
    """Its own END, else its subtree's last: a wrapper that exec'd static `bga-token` writes none."""
    ends = [p["end"] for p in (proc, *_subtree(proc)) if p["end"] is not None]
    return proc["end"] if proc["end"] is not None else max(ends, default=None)


def _is_driver(proc) -> bool:
    """A make or a ninja: its children are the jobs, each one slot."""
    argv = program_argv(proc["cmd"], proc["framing"])
    return bool(argv) and os.path.basename(argv[0]) in _DRIVERS


def _job_spans(job) -> list:
    """The job's life less its driver descendants' (`sh -c "cd sub && make"`): its slot is their implicit token then."""
    end = _last_end(job)
    spans, at = [], job["start"]
    if end is None:
        return spans
    driven = sorted((q["start"], _last_end(q) or end) for q in _subtree(job) if _is_driver(q))
    for start, stop in driven:
        if start > at:
            spans.append((at, min(start, end)))
        at = max(at, stop)
    return [*spans, (at, end)] if at < end else spans


def _jobs_peak(under: list):
    """The most jobs at once: a driver's children that are no driver themselves (`_job_spans`); else the leaves."""
    jobs = [p for p in under if p["parent"] is not None and _is_driver(p["parent"]) and not _is_driver(p)]
    if not jobs:
        return _peak([p for p in under if not p["children"]])
    return _spans_peak([span for job in jobs for span in _job_spans(job)])


def _classify(procs: list, subpools=None) -> list:
    rows = []
    subpools = {**(subpools or {}), **_relayed(procs)}
    for minter in _minters(procs, subpools).values():
        under = _subtree(minter)
        parent = minter["parent"]
        measured = [p for p in under if p["cpu_us"] is not None]
        heavy = sorted(measured, key=lambda p: (-p["cpu_us"], p["pid"]))[:TOP_DESCENDANTS]
        wall_us = _wall_us(minter, [p for p in under if p["end"] is not None])
        work_us = sum(p["cpu_us"] for p in measured) if len(measured) == len(under) else None
        argv_width = width(minter["cmd"], minter["framing"])
        used = argv_width if isinstance(argv_width, int) else _jobs_peak(under)
        useful, saving = gain_bound(work_us, wall_us, used)
        rows.append(
            {
                "element": minter["element"],
                "pid": minter["pid"],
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
