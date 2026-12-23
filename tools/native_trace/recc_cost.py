"""UX-1808: what recc did per element, read from the process tree and from recc's own statsd file.

Tree half: a recc is the exec target after `ld*.so [--library-path|--argv0|--preload|--audit X]...` is unwrapped.
Every direct child of a recc inside its window is a run, whatever the driver's name; a run's CPU is the whole
subtree under it. An invocation is classed by its children: a run holding a cc1/cc1plus/`clang -cc1` with `-E`
(and `-M`, or an argv cut before it), or a process whose argv ends in recc's appended `-M`/`-MM`, is a deps run;
the other runs are compile runs; one child and no deps run is a passthrough (a link, a conftest). A recc whose
child is a recc is a wrapper: its CPU joins `recc_cpu_us`, its invocation is the inner one. Ancestry resolves in
`finish`, so pid shards that split a recc from its children merge to the one-pass answer. A recc window ends at
its record's end, else the pid's next START.
Metrics half: `parse_statsd` reads `name[,tags]:value|type` left to right; a metric ends at the first `:value|type`
the line or another name follows, so a tag that names a metric moves nothing (UX-1972), and a torn or odd one is
counted in `unparsed_lines`. A sandbox's file is its own directory's, named for the shim's nonce, never a pid alone,
and read to a bound; one with fewer blocks than its reccs wrote is `partial` (UX-1988).
Per element `deps + compile + passthrough + recc + outside == family CPU` and `invocations == m_only +
with_compile + neither` (`invariant_holds`).
"""

import bisect
import collections
import contextlib
import json
import os
import re
import sys
from typing import Optional

RECC, CC, AS, OTHER = "recc", "cc", "as", "other"
_E, _M, _CUT, _TAIL, _BLOCK, _COMPILER = 1, 2, 4, 8, 16, 32
_COMPILER_PROPER = frozenset(("cc1", "cc1plus"))
_CLANG = re.compile(r"^(?:[\w.+]+-)*clang(?:\+\+)?(?:-[\d.]+)?$")
_FAMILY = re.compile(
    r"^(?:as|collect2|lto-wrapper|lto1|lld|ld(?:\.\w+)?|(?:[\w.+]+-)*(?:gcc|g\+\+|cc|c\+\+|cpp|clang|clang\+\+)(?:-[\d.]+)?)$"
)
_LOADER = re.compile(r"^ld(?:-[\w.+-]+)?\.so(?:\.\d+)*$")
_LOADER_VALUED = frozenset(
    (
        "--library-path", "--argv0", "--preload", "--audit", "--inhibit-rpath",
        "--glibc-hwcaps-prepend", "--glibc-hwcaps-mask", "--glibc-hwcaps-prefix",
    )
)  # fmt: skip
_SHELLS = frozenset(("sh", "bash", "dash"))
_INF = float("inf")
#: How far a ppid chain is climbed before it is called outside: a ppid cycle cannot loop the fold.
_CLIMB = 64
SIDECAR_SUFFIX = ".recc-metrics.jsonl"
METRICS_FILE = "recc.statsd"
_NONCE = re.compile(r"^\d+-\d+$")
#: A metric's name, then `:value|type` or a tag run; ASCII digits alone are a count (UX-1981).
_NAME = re.compile(r"([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)(?:,|:(-?[0-9]+(?:\.[0-9]+)?)\|(c|ms|g|h|s))")
#: Where a tag run ends: the first `:value|type` the line, or another metric's name, follows (UX-1972).
_TAGS_END = re.compile(r":(-?[0-9]+(?:\.[0-9]+)?)\|(c|ms|g|h|s)(?=$|[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+[,:])")
#: Where a glued line may be cut: a `recc.` that begins one of recc's metric names.
_KNOWN = re.compile(
    r"(?=recc\.(?:action_cache_(?:hit|miss)|compiler_deps|execute_[a-z]|query_action_cache|input_size_bytes"
    r"|unsupported_command|build_merkle_tree|find_missing_blobs|download_blobs|upload_[a-z]))"
)
MAX_LINE = 4096
#: A counter beyond a double's exact integers is a hostile line, unparsed, never an OverflowError out of the copy-out.
MAX_VALUE = 2**53
#: A statsd file is read to this many characters; the rest is one unparsed line and `read_cut` on its row.
MAX_STATSD_CHARS = 16 * 1024 * 1024
#: metric -> (counter, the statsd type it is written with); recc writes a `blocks` metric once per command (UX-1988).
_COUNTERS = {
    "recc.action_cache_hit": ("hits", "c"),
    "recc.action_cache_miss": ("misses", "c"),
    "recc.execute_local_with_action_result": ("execute_local", "ms"),
    "recc.execute_remote_with_action_result": ("execute_remote", "ms"),
    "recc.compiler_deps": ("compiler_deps_ms", "ms"),
    "recc.input_size_bytes": ("blocks", "c"),
    "recc.unsupported_command": ("blocks", "c"),
}
#: The counters a report publishes, and each a row must carry to be one (UX-1976).
PUBLISHED = ("hits", "misses", "execute_local", "execute_remote", "compiler_deps_ms", "unparsed_lines")
_SUMMED = frozenset(("hits", "misses", "compiler_deps_ms"))  # the others count lines, whatever their value


def unwrap(words: list) -> list:
    """The words of the program a loader invocation runs: `ld.so --argv0 recc /bin/recc gcc` is `/bin/recc gcc`."""
    if not words or not _LOADER.match(os.path.basename(words[0])):
        return words
    i, argv0 = 1, None
    while i < len(words) and words[i].startswith("--"):
        if words[i] == "--argv0" and i + 1 < len(words):
            argv0 = words[i + 1]
        i += 2 if words[i] in _LOADER_VALUED else 1
    return words[i:] or ([argv0] if argv0 else words)  # a cut inside the options still names its argv0


def is_recc(words: list) -> bool:
    words = unwrap(words)
    name = os.path.basename(words[0]) if words else ""
    return name == "recc" or (name in _SHELLS and len(words) > 1 and os.path.basename(words[1]) == "recc")


def parse_statsd(lines) -> dict:
    """The summed counters of a statsd stream. `lines` yields str lines, newline or not."""
    out = dict.fromkeys((*PUBLISHED, "blocks", "_counted"), 0)
    # `_counted`: lines that named a recc counter; `write_sidecar` drops it, and a file with none is no row
    for line in lines:
        _parse_line(line.rstrip("\r\n"), out)
    return out


def _parse_line(line: str, out: dict) -> None:
    """`line`'s metrics into `out`, left to right: each step ends past all it read (UX-1975, UX-1993)."""
    if len(line) > MAX_LINE:
        out["unparsed_lines"] += 1
        return
    line = line.rstrip()
    at = 0
    starts = [m.start() for m in _KNOWN.finditer(line)]
    while at < len(line):
        found = _NAME.match(line, at)
        cut = _next(starts, at)
        if found and (cut is None or cut >= found.end(1)):  # a name with a known one inside it was cut there
            value, kind, end = found[2], found[3], found.end()
            if value is None:
                tail = _TAGS_END.search(line, end)
                if tail is None:
                    break  # cut in its tags, and no metric ends after them
                value = None if _cut_in_tags(line[end : tail.start()], end, cut) else tail[1]
                kind, end, whole = tail[2], tail.end(), True
            else:
                end = len(line) if line[end : end + 1] == "|" else end  # a sample rate or a dogstatsd tail
                whole = end == len(line) or _NAME.match(line, end)
            if whole:
                if value is None:  # two metrics, one cut: which the value belongs to is not said
                    out["unparsed_lines"] += 1
                else:
                    _count(found[1], value, kind, out)
                at = end
                continue
        if cut is None:
            break
        out["unparsed_lines"] += 1  # what stands before `cut` is a torn metric
        at = cut
    out["unparsed_lines"] += at < len(line)


def _next(starts: list, at: int) -> Optional[int]:
    """The first known name after `at`."""
    index = bisect.bisect_right(starts, at)
    return starts[index] if index < len(starts) else None


def _cut_in_tags(tags: str, at: int, known: Optional[int]) -> bool:
    """Whether a tag run, which begins at `at`, holds a second metric from the name at `known` on. recc writes one tag
    list on each line, so past that name the first key comes again, unless the run was cut before its first `=`. A
    known name with neither is a tag's own value."""
    if known is None or known >= at + len(tags):
        return False
    keys: set = set()
    for piece in tags.split(","):
        key, equals, _value = piece.partition("=")
        if (at > known and key in keys) if equals else (at + len(piece) > known and not keys):
            return True
        if equals:
            keys.add(key)
        at += len(piece) + 1
    return False


def _count(name: str, value: str, kind: str, out: dict) -> None:
    key, wants = _COUNTERS.get(name, (None, None))
    whole = value.split(".", 1)[0].lstrip("0") or "0"  # UX-1992: significant digits
    # UX-1985: the bound reads the text, never its rounded float; UX-1981: a count has no sign
    if key and (kind != wants or value.startswith("-") or len(whole) > len(str(MAX_VALUE)) or int(whole) > MAX_VALUE):
        out["unparsed_lines"] += 1
    elif key:
        out[key] += int(whole) if key in _SUMMED else 1
        out["_counted"] += 1


def set_redirect(env: dict, mode: str, directory: str) -> None:
    """`--recc-metrics redirect` reaches the shim as `BST_TRACE_RECC_METRICS`, the host directory it makes each
    sandbox's own in (UX-1987: no sandbox is given it whole); anything else leaves the build alone."""
    env.pop("BST_TRACE_RECC_METRICS", None)
    if mode == "redirect":
        with contextlib.suppress(OSError):  # no directory: the shim's own probe refuses, and the build keeps its path
            os.mkdir(directory)
        env["BST_TRACE_RECC_METRICS"] = directory


def sidecar_path(invocation_log_path: str) -> str:
    return invocation_log_path + SIDECAR_SUFFIX


def _bounded_lines(handle, read: dict):
    """UX-1984: a file's lines, streamed, none held past `MAX_LINE + 1` chars, the file to `MAX_STATSD_CHARS`."""
    while read["chars"] < MAX_STATSD_CHARS:
        piece = handle.readline(MAX_LINE + 1)
        if not piece:
            return
        read["chars"] += len(piece)
        yield piece  # a piece over MAX_LINE is one unparsed line; the rest of its line is drained below
        while len(piece) > MAX_LINE and not piece.endswith("\n") and read["chars"] < MAX_STATSD_CHARS:
            piece = handle.readline(MAX_LINE + 1)
            read["chars"] += len(piece)
            if not piece:
                return
    read["cut"] = bool(handle.read(1))


def forget_sidecar(invocation_log_path: str) -> None:
    """UX-1974: an earlier capture's sidecar, gone before this one's copy-out can fail; emptied where the directory
    lets no name go."""
    try:
        os.unlink(sidecar_path(invocation_log_path))
    except FileNotFoundError:
        pass
    except OSError:
        with contextlib.suppress(OSError):
            os.truncate(sidecar_path(invocation_log_path), 0)


def write_sidecar(metrics_dir: str, invocation_log_path: str, opener) -> int:
    """`metrics_dir`'s `<nonce>/recc.statsd` files, parsed, one JSON row each, beside the copied invocation log.

    `opener` is the tracer's regular-file opener: a sandbox owns its own directory, so a link or a FIFO in the file's
    place is skipped, never followed or awaited."""
    forget_sidecar(invocation_log_path)  # a capture that wrote none, or failed to, must not inherit the last one's
    rows = []
    for nonce in sorted(filter(_NONCE.match, os.listdir(metrics_dir) if os.path.isdir(metrics_dir) else ())):
        read = {"chars": 0, "cut": False}
        try:
            with open(
                os.path.join(metrics_dir, nonce, METRICS_FILE), encoding="utf-8", errors="replace", opener=opener
            ) as handle:
                row = {"nonce": nonce, **parse_statsd(_bounded_lines(handle, read))}
        except OSError:
            continue
        if not row.pop("_counted"):
            continue  # UX-1979/UX-1986: a file no recc counter parsed from is missing, never measured zeros
        if read["cut"]:
            row["unparsed_lines"] += 1
            row["read_cut"] = True
        rows.append(row)
    if not rows:
        return 0
    target = sidecar_path(invocation_log_path)
    try:
        with open(target + ".tmp", "w", encoding="utf-8") as out:
            out.writelines(json.dumps(row, sort_keys=True) + "\n" for row in rows)
        os.replace(target + ".tmp", target)  # a reader sees the whole sidecar or none
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(target + ".tmp")  # UX-1980
        raise
    return len(rows)


def _is_count(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_row(row) -> bool:
    """UX-1976: a sidecar row this module could have written; `blocks` is absent before UX-1988."""
    return (
        isinstance(row, dict)
        and isinstance(row.get("nonce"), str)
        and all(_is_count(row.get(key)) for key in PUBLISHED)
        and _is_count(row.get("blocks", 0))
    )


def read_sidecar(invocation_log_path: Optional[str]) -> list:
    """The sidecar's rows, an absent file no rows; torn and foreign lines are one last row of no nonce that counts them."""
    if not invocation_log_path or not os.path.isfile(sidecar_path(invocation_log_path)):
        return []
    rows, foreign = [], 0
    with open(sidecar_path(invocation_log_path), encoding="utf-8", errors="replace") as handle:
        for line in handle:
            row = None
            with contextlib.suppress(ValueError, RecursionError):
                row = json.loads(line)
            if _is_row(row):
                rows.append(row)
            elif line.strip():
                foreign += 1
    return [*rows, {"nonce": None, "unparsed_lines": foreign}] if foreign else rows


def _writes_a_block(words: list, record: dict) -> bool:
    """UX-1988: a recc given a command writes its block at its own end; the shell one is a wrapper, and writes none."""
    ended = record.get("end_ts") is not None and not str(record.get("exit_status") or "").startswith("signal")
    return ended and len(words) > 1 and os.path.basename(words[0]) == "recc" and not words[1].startswith("-")


def _flags(words: list, record: dict) -> int:
    cut = bool(record.get("argv_cut"))
    return (
        (_E if "-E" in words else 0)
        | (_M if "-M" in words or "-MM" in words else 0)
        | (_CUT if cut else 0)
        | (_TAIL if len(words) > 1 and words[-1] in ("-M", "-MM") and not cut else 0)
        | (_BLOCK if _writes_a_block(words, record) else 0)
    )


def _blank() -> dict:
    return dict.fromkeys(
        (
            "invocations", "deps_runs", "compile_runs", "m_only", "with_compile", "neither", "deps_cpu_us",
            "compile_cpu_us", "recc_cpu_us", "passthrough", "passthrough_cpu_us", "outside_cpu_us", "family_cpu_us",
            "blocks_due",
        ),
        0,
    )  # fmt: skip


class ReccCost:
    """The fold's accumulator: compact tuples `(sandbox, pid, ppid, start, end, element, kind, cpu, flags, name)`,
    `name` the program's, or for a recc its command's."""

    def __init__(self, start_order: bool = False):
        self.procs: list = []
        self.reccs: set = set()  # (sandbox, pid) of each recc seen: an odd-named child is kept when its parent is one
        self.start_order = start_order  # UX-1982: whole sandboxes in start order, where a parent comes first
        self.odd: list = []  # else the records whose parent is no recc seen yet, for `finish` to decide
        self.sandboxes: list = []
        self.files: list = []
        self.resolved: dict = {}
        self.reused: dict = {}
        self.window_of: dict = {}  # id(row) -> its sandbox's key
        self.elements: set = set()

    def add(self, record: dict, binary: str = "") -> None:
        element = record.get("element")
        if not element:
            return
        words = record.get("argv_words") or (record.get("cmd") or "").split()  # UX-1771
        sandbox = record.get("invocation") or element
        flat = unwrap(words)
        name = os.path.basename(flat[0]) if flat else ""
        into = self.procs
        if is_recc(words):
            kind = RECC
            self.reccs.add((sandbox, record.get("pid")))
        elif name in _COMPILER_PROPER or (_CLANG.match(name) and len(flat) > 1 and flat[1] == "-cc1"):
            kind = CC
        elif name == "as":
            kind = AS
        elif _FAMILY.match(name) or (self.start_order and (sandbox, record.get("ppid")) in self.reccs):
            kind = OTHER
        elif self.start_order:
            return
        else:
            kind, into = OTHER, self.odd
        end = record.get("end_ts")
        end = record.get("end_bound_ts") if end is None else end
        into.append(
            (sandbox, record.get("pid"), record.get("ppid"), record["start_ts"], end, element, kind,
             record.get("cpu_us") or 0, _flags(flat, record) | (_COMPILER if kind != OTHER or _FAMILY.match(name) else 0),
             sys.intern(os.path.basename(flat[1]) if kind == RECC and len(flat) > 1 else name))
        )  # fmt: skip

    def absorb(self, other: "ReccCost") -> None:
        self.procs.extend(other.procs)
        self.reccs |= other.reccs
        self.odd.extend(other.odd)

    def attach(
        self, sandboxes: list, files: list, resolved: Optional[dict] = None, reused: Optional[dict] = None, elements=()
    ) -> None:
        """The shim's invocation rows, the sidecar's statsd rows and `resolved`, which `finish` joins to elements.

        `reused`: per shim pid two sandboxes had, `reused_windows`' `[since, row, the element that row names]`;
        `elements`: the run's own, where Plane 1 names them."""
        self.sandboxes = sandboxes or []
        self.files, self.resolved, self.elements = files or [], resolved or {}, set(elements)
        self.reused = {
            key: ([since for since, _row, _el in rows], [el for _since, _row, el in rows])
            for key, rows in (reused or {}).items()
        }
        self.window_of = {
            id(row): (key, at) for key, rows in (reused or {}).items() for at, (_since, row, _el) in enumerate(rows)
        }

    def _settle(self) -> None:
        """UX-1982, UX-1973: the odd-named children a recc started before, then each reused shim pid's sandboxes apart."""
        if self.odd:
            first: dict = {}
            for proc in self.procs:
                if proc[6] == RECC:
                    first[proc[:2]] = min(proc[3], first.get(proc[:2], _INF))
            self.procs.extend(proc for proc in self.odd if first.get((proc[0], proc[2]), _INF) <= proc[3])
            self.odd = []
        for index, proc in enumerate(self.procs):
            windows = self.reused.get(proc[0] if isinstance(proc[0], str) else str(proc[0]))
            if windows:
                at = max(0, bisect.bisect_right(windows[0], proc[3]) - 1)
                self.procs[index] = ((str(proc[0]), at), *proc[1:5], windows[1][at] or proc[5], *proc[6:])

    def _parents(self) -> dict:
        by_pid: dict = {}
        for index, proc in enumerate(self.procs):
            by_pid.setdefault((proc[0], proc[1]), []).append(index)
        for indexes in by_pid.values():
            indexes.sort(key=lambda i: self.procs[i][3])
        return by_pid

    def _parent_of(self, by_pid: dict, index: int) -> Optional[int]:
        sandbox, _pid, ppid, start = self.procs[index][:4]
        holder = None
        for candidate in by_pid.get((sandbox, ppid), ()):
            proc = self.procs[candidate]
            if candidate != index and proc[3] <= start <= (_INF if proc[4] is None else proc[4]):
                holder = candidate  # the latest holder of the pid that started before this one and had not ended
        return holder

    def _links(self) -> dict:
        by_pid = self._parents()
        return {i: self._parent_of(by_pid, i) for i in range(len(self.procs))}

    def _roots(self, parent: dict) -> dict:
        """`{index: (recc index, run root index)}` for every kept process under a recc inside its window."""
        roots: dict = {}
        for index, proc in enumerate(self.procs):
            if proc[6] == RECC:
                continue
            cur, steps = index, 0
            while cur is not None and steps < _CLIMB:
                up = parent[cur]
                if up is not None and self.procs[up][6] == RECC:
                    roots[index] = (up, cur)
                    break
                cur, steps = up, steps + 1
        return roots

    def stats(self) -> dict:
        """`{element: counts}`, the integers `finish` publishes and `invariant_holds` checks."""
        self._settle()
        self.due: dict = {}  # UX-1988: `{element: {sandbox: blocks its reccs wrote}}`
        parent = self._links()
        roots, out = self._roots(parent), {}
        wrappers = {up for i, up in parent.items() if up is not None and self.procs[i][6] == self.procs[up][6] == RECC}
        # The reccs whose command ran: a compiler under it, a recc, or a child of the command's own name. What a shell ran
        # before it exec'd the recc is none of them.
        ran = {recc for index, (recc, _root) in roots.items() if self.procs[index][8] & _COMPILER} | wrappers
        ran |= {up for i, up in parent.items() if up is not None and self.procs[i][9] == self.procs[up][9]}
        runs: dict = {}  # (recc, root) -> [cpu, deps]
        for index, proc in enumerate(self.procs):
            element, kind, cpu = proc[5], proc[6], proc[7]
            if index in roots:
                element = self.procs[roots[index][0]][5]  # a run's CPU is its recc's element's, whatever the child says
            entry = out.setdefault(element, _blank())
            entry["family_cpu_us"] += cpu
            if kind == RECC:
                entry["recc_cpu_us"] += cpu
                entry["invocations"] += index not in wrappers
            elif index in roots:
                run = runs.setdefault(roots[index], [0, False])
                run[0] += cpu
                flags = proc[8]
                proper = kind == CC and bool(flags & _E) and bool(flags & _M or flags & _CUT)
                run[1] = run[1] or proper or bool(flags & _TAIL)
            else:
                entry["outside_cpu_us"] += cpu
        by_recc: dict = {}
        for (recc, _root), run in runs.items():
            by_recc.setdefault(recc, []).append(run)
        for index, proc in enumerate(self.procs):
            if proc[6] != RECC:
                continue
            if index not in wrappers:
                _classify(out[proc[5]], by_recc.get(index, []))
            if proc[8] & _BLOCK and index in ran:  # one that ran nothing writes none
                out[proc[5]]["blocks_due"] += 1
                sandbox = proc[0] if isinstance(proc[0], tuple) else str(proc[0])
                due = self.due.setdefault(proc[5], {})
                due[sandbox] = due.get(sandbox, 0) + 1
        return out

    def finish(self) -> dict:
        """`{element: block}` and the metrics no sandbox row claims, as `{"blocks", "unattributed"}`."""
        stats = self.stats()
        owner = self._row_owner()
        modes: dict = {}
        for row in self.sandboxes:
            element = owner(row)
            if element:
                modes.setdefault(element, []).append(row)
        metrics: dict = {}
        wrote: dict = {}  # per sandbox, its files' counters; None where they cannot say how many blocks they hold
        unattributed = None
        by_nonce = {row["recc_nonce"]: row for row in self.sandboxes if row.get("recc_nonce")}
        for file in self.files:
            row = by_nonce.get(file.get("nonce"))
            element = owner(row) if row else None
            if row is None or element is None:
                unattributed = _sum_counters(unattributed or {}, file)
            else:
                metrics[element] = _sum_counters(metrics.get(element, {}), file)
                box, blocks = self._sandbox_of(row), _blocks(file)
                before = wrote.get(box, 0)  # rows of one pid with no window share the key
                wrote[box] = None if blocks is None or before is None else before + blocks
        out = {}
        ran = {element for element, entry in stats.items() if entry["invocations"]}
        for element in sorted(ran | set(metrics)):  # absent, not zero, where recc did not run
            due = {box: n for box, n in self.due.get(element, {}).items() if wrote.get(box, 0) is not None}
            short = any(wrote.get(box, 0) < n for box, n in due.items())
            entry = stats.get(element) or _blank()
            out[element] = _block(entry, metrics.get(element), modes.get(element, []), short)
        return {"blocks": out, "unattributed": unattributed and _published(unattributed)}

    def report_keys(self) -> dict:
        """`recc` `{element: block}` and `recc_metrics_unattributed` (counters), each only where recc left one."""
        found = self.finish()
        keys = {"recc": found["blocks"], "recc_metrics_unattributed": found["unattributed"]}
        return {key: value for key, value in keys.items() if value}

    def _sandbox_of(self, row: dict):
        """The key `procs` hold a row's sandbox under."""
        return self.window_of.get(id(row)) or str(row.get("invocation_id"))

    def _row_owner(self):
        """`row -> element`: `resolved`, else the fold's own records. Where rows of several elements share a shim pid, each
        answers by its own window: the element its commands or project name, else its `dir_tag`, which its records carry too, when that is
        an element of the run, else none (UX-1973)."""
        owners = {str(proc[0]): proc[5] for proc in self.procs if not isinstance(proc[0], tuple)}
        ids = collections.Counter(str(row.get("invocation_id")) for row in self.sandboxes)
        known = self.elements or {proc[5] for proc in self.procs}

        def owner(row: dict) -> Optional[str]:
            key, sandbox = str(row.get("invocation_id")), self._sandbox_of(row)
            if ids[key] == 1 or key in self.resolved:
                return self.resolved.get(key) or owners.get(key)
            if sandbox != key and self.reused[key][1][sandbox[1]]:
                return self.reused[key][1][sandbox[1]]
            return row.get("dir_tag") if row.get("dir_tag") in known else None

        return owner


def reused_windows(rows: list) -> dict:
    """UX-1973: `{shim pid: [(the first instant of its trace, row), ...]}` for each pid several rows carry.

    The shim reads the row's `started_monotonic` on the hook's clock before it execs, and the pid's last sandbox had
    ended, so a record at or after it is that row's or a later one's. A pid with a row that lacks it has no windows."""
    by_id: dict = {}
    for row in rows:
        by_id.setdefault(str(row.get("invocation_id")), []).append((row.get("started_monotonic"), row))
    return {
        key: sorted(found, key=lambda pair: pair[0])
        for key, found in by_id.items()
        if len(found) > 1 and None not in [since for since, _row in found]
    }


def _classify(entry: dict, runs: list) -> None:
    deps = [run for run in runs if run[1]]
    others = [run for run in runs if not run[1]]
    if not deps and len(others) <= 1:
        if others:
            entry["passthrough"] += 1
            entry["passthrough_cpu_us"] += others[0][0]
        entry["neither"] += 1
        return
    entry["deps_runs"] += len(deps)
    entry["deps_cpu_us"] += sum(run[0] for run in deps)
    entry["compile_runs"] += len(others)
    entry["compile_cpu_us"] += sum(run[0] for run in others)
    entry["with_compile" if others else "m_only"] += 1


def _sum_counters(into: dict, file: dict) -> dict:
    return {key: into.get(key, 0) + (file.get(key) or 0) for key in (*PUBLISHED, "blocks")}


def _blocks(file: dict) -> Optional[int]:
    """The blocks a file holds, None when it cannot say: one read to its bound, a sidecar older than UX-1988, or a recc
    that writes neither name. A block's hit or miss comes before its size, so one cut there alone leaves a counter and no block."""
    blocks = None if file.get("read_cut") else file.get("blocks")
    return None if not blocks and (blocks is None or file["hits"] + file["misses"] > 1) else blocks


def _published(metrics: dict) -> dict:
    return {key: value for key, value in metrics.items() if key in PUBLISHED}


def _null_reason(rows: list) -> str:
    """Why an element read no metrics: what its sandboxes' env said; `missing` when the capture redirected the
    file and none arrived, `not-collected` when it did not redirect or no sandbox row says."""
    modes = {row.get("recc_metrics") for row in rows}
    if "udp" in modes or "stderr" in modes:
        return "udp" if "udp" in modes else "stderr"
    if any(row.get("recc_nonce") for row in rows):
        return "missing"
    return "off" if modes == {"off"} else "not-collected"


def _block(entry: dict, metrics: Optional[dict], rows: list, short: bool = False) -> dict:
    reason, avoided, partial = None, None, None
    if metrics is not None and short:
        partial = {**metrics, "invocations": entry["blocks_due"]}  # UX-1988: a full disk cut a file, or it never came
        metrics, reason = None, "partial"
    elif metrics is None:
        reason = _null_reason(rows)
    else:
        if entry["compile_runs"]:
            avoided = metrics["hits"] * entry["compile_cpu_us"] // entry["compile_runs"]
        reason = _disagreement(entry, metrics, rows)
    block = {
        "invocations": entry["invocations"],
        "deps_runs": entry["deps_runs"],
        "compile_runs": entry["compile_runs"],
        "m_only": entry["m_only"],
        "deps_cpu_us": entry["deps_cpu_us"],
        "compile_cpu_us": entry["compile_cpu_us"],
        "avoided_cpu_us": avoided,
        "recc_cpu_us": entry["recc_cpu_us"],
        "passthrough": entry["passthrough"],
        "passthrough_cpu_us": entry["passthrough_cpu_us"],
        "metrics": metrics and _published(metrics),
        "metrics_reason": reason,
    }
    return {**block, "metrics_partial": partial} if partial else block


def _disagreement(entry: dict, metrics: dict, rows: list) -> Optional[str]:
    remote, local = entry["m_only"] - metrics["hits"], entry["compile_runs"]
    if remote == metrics["execute_remote"] and local == metrics["execute_local"]:
        return None
    keys = sorted({key for row in rows for key in (row.get("recc_keys") or "").split(",") if key})
    return (
        f"tree and metrics disagree: m_only-hits={remote} vs execute_remote={metrics['execute_remote']}, "
        f"compile_runs={local} vs execute_local={metrics['execute_local']}; sandbox env sets {','.join(keys) or 'no RECC_*'}"
    )


def invariant_holds(entry: dict) -> bool:
    """One element's `stats()` row: the CPU is conserved and every invocation is classed once."""
    return (
        entry["deps_cpu_us"] + entry["compile_cpu_us"] + entry["passthrough_cpu_us"] + entry["recc_cpu_us"]
        + entry["outside_cpu_us"] == entry["family_cpu_us"]
        and entry["invocations"] == entry["m_only"] + entry["with_compile"] + entry["neither"]
    )  # fmt: skip
