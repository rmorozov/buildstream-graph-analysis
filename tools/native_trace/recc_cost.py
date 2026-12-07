"""UX-1808: what recc did per element, read from the process tree and from recc's own statsd file.

Tree half: a recc is the exec target after `ld*.so [--library-path|--argv0|--preload|--audit X]...` is unwrapped.
Every direct child of a recc inside its window is a run, whatever the driver's name; a run's CPU is the whole
subtree under it. An invocation is classed by its children: a run holding a cc1/cc1plus/`clang -cc1` with `-E`
(and `-M`, or an argv cut before it), or a process whose argv ends in recc's appended `-M`/`-MM`, is a deps run;
the other runs are compile runs; one child and no deps run is a passthrough (a link, a conftest). A recc whose
child is a recc is a wrapper: its CPU joins `recc_cpu_us`, its invocation is the inner one. Ancestry resolves in
`finish`, so pid shards that split a recc from its children merge to the one-pass answer. A recc window ends at
its record's end, else the pid's next START.
Metrics half: `parse_statsd` reads `name[,tags]:value|type` iteratively, resyncing a glued line on the rightmost
known `recc.<metric>` that parses and counting a torn line in `unparsed_lines`; a file is named for the shim's
per-sandbox nonce, never a pid alone, and read to a bound.
Per element `deps + compile + passthrough + recc + outside == family CPU` and `invocations == m_only +
with_compile + neither` (`invariant_holds`).
"""

import collections
import contextlib
import glob
import json
import os
import re
from typing import Optional

RECC, CC, AS, OTHER = "recc", "cc", "as", "other"
_E, _M, _CUT, _TAIL = 1, 2, 4, 8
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
_NONCE = re.compile(r"^recc-(\d+-\d+)\.statsd$")
#: `name[,tags]:value|type[|...]`: the tags may hold `:` (`srv=cas:8980`) and `recc.` (`host=recc.ci`).
_METRIC = re.compile(
    r"(?P<name>[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)(?P<tags>,[^|]*?)?:(?P<value>-?\d+(?:\.\d+)?)\|(?:c|ms|g|h|s)(?:\|.*)?$"
)
#: Where a glued line may be cut: a `recc.` that begins one of recc's metric names, never a tag's value.
_KNOWN = re.compile(
    r"(?=recc\.(?:action_cache_(?:hit|miss)|compiler_deps|execute_[a-z_]+|query_action_cache|input_size_bytes"
    r"|build_merkle_tree|find_missing_blobs|download_blobs|upload_[a-z_]+))"
)
MAX_LINE = 4096
#: A counter beyond a double's exact integers is a hostile line, unparsed, never an OverflowError out of the copy-out.
MAX_VALUE = 2**53
#: A statsd file is read to this many characters; the rest is one unparsed line and `read_cut` on its row.
MAX_STATSD_CHARS = 16 * 1024 * 1024
_COUNTERS = {
    "recc.action_cache_hit": "hits",
    "recc.action_cache_miss": "misses",
    "recc.execute_local_with_action_result": "execute_local",
    "recc.execute_remote_with_action_result": "execute_remote",
    "recc.compiler_deps": "compiler_deps_ms",
}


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
    out = dict.fromkeys(
        ("hits", "misses", "execute_local", "execute_remote", "compiler_deps_ms", "unparsed_lines", "_counted"), 0
    )  # `_counted`: lines that named a recc counter; `write_sidecar` drops it, and a file with none is no row
    for line in lines:
        _parse_line(line.rstrip("\r\n"), out)
    return out


def _last_metric(line: str):
    """The metric a line ends in: the rightmost known `recc.<name>` that parses to its end, else the whole line."""
    for at in reversed([m.start() for m in _KNOWN.finditer(line)]):
        found = _METRIC.match(line, at)
        if found:
            return found
    return _METRIC.match(line)


def _parse_line(line: str, out: dict) -> None:
    line = line.rstrip("\r\n")
    if len(line) > MAX_LINE:
        out["unparsed_lines"] += 1
        return
    while line.strip():
        found = _last_metric(line)
        if found is None:
            out["unparsed_lines"] += 1  # a torn line, or text no metric begins
            return
        key = _COUNTERS.get(found.group("name"))
        whole = found.group("value").split(".", 1)[0].lstrip("-").lstrip("0") or "0"  # UX-1992: significant digits
        if len(whole) > len(str(MAX_VALUE)) or int(whole) > MAX_VALUE:  # UX-1985: the text, never its rounded float
            out["unparsed_lines"] += 1
        elif key in ("hits", "misses", "compiler_deps_ms"):
            out[key] += int(float(found.group("value")))
            out["_counted"] += 1
        elif key:
            out[key] += 1
            out["_counted"] += 1
        line = line[: found.start()]  # what is left is a cut block glued to this one: its own line, whole or torn


def set_redirect(env: dict, mode: str) -> None:
    """`--recc-metrics redirect` reaches the shim as `BST_TRACE_RECC_METRICS`; anything else leaves the build alone."""
    if mode == "redirect":
        env["BST_TRACE_RECC_METRICS"] = "redirect"
    else:
        env.pop("BST_TRACE_RECC_METRICS", None)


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


def write_sidecar(bind_dir: str, invocation_log_path: str, opener) -> int:
    """The bind dir's `recc-<nonce>.statsd` files, parsed, one JSON row each, beside the copied invocation log.

    `opener` is the tracer's regular-file opener: the sandbox owns the directory, and only the tracer imports the jobserver."""
    rows = []
    for path in sorted(glob.glob(os.path.join(glob.escape(bind_dir), "recc-*.statsd"))):
        found = _NONCE.match(os.path.basename(path))
        if found is None:
            continue
        read = {"chars": 0, "cut": False}
        try:  # the sandbox owns this directory: a link or a FIFO in a file's place is skipped, never followed or awaited
            with open(path, encoding="utf-8", errors="replace", opener=opener) as handle:
                row = {"nonce": found.group(1), **parse_statsd(_bounded_lines(handle, read))}
        except OSError:
            continue
        if not row.pop("_counted"):
            continue  # UX-1979/UX-1986: a file no recc counter parsed from is missing, never measured zeros
        if read["cut"]:
            row["unparsed_lines"] += 1
            row["read_cut"] = True
        rows.append(row)
    target = sidecar_path(invocation_log_path)
    if not rows:
        if os.path.exists(target):
            os.unlink(target)  # a capture that wrote none must not inherit the last one's
        return 0
    with open(target + ".tmp", "w", encoding="utf-8") as out:
        out.writelines(json.dumps(row, sort_keys=True) + "\n" for row in rows)
    os.replace(target + ".tmp", target)  # a reader sees the whole sidecar or the last one's
    return len(rows)


def read_sidecar(invocation_log_path: Optional[str]) -> list:
    """The sidecar's rows; a torn or foreign line is skipped, an absent file is no rows."""
    if not invocation_log_path or not os.path.exists(sidecar_path(invocation_log_path)):
        return []
    rows = []
    with open(sidecar_path(invocation_log_path), errors="replace") as handle:
        for line in handle:
            with contextlib.suppress(ValueError):  # a torn line is skipped, the rows before it stay
                row = json.loads(line)
                if isinstance(row, dict):
                    rows.append(row)
    return rows


def _flags(words: list, record: dict) -> int:
    cut = bool(record.get("argv_cut"))
    return (
        (_E if "-E" in words else 0)
        | (_M if "-M" in words or "-MM" in words else 0)
        | (_CUT if cut else 0)
        | (_TAIL if len(words) > 1 and words[-1] in ("-M", "-MM") and not cut else 0)
    )


def _blank() -> dict:
    return dict.fromkeys(
        (
            "invocations", "deps_runs", "compile_runs", "m_only", "with_compile", "neither", "deps_cpu_us",
            "compile_cpu_us", "recc_cpu_us", "passthrough", "passthrough_cpu_us", "outside_cpu_us", "family_cpu_us",
        ),
        0,
    )  # fmt: skip


class ReccCost:
    """The fold's accumulator: compact tuples `(sandbox, pid, ppid, start, end, element, kind, cpu, flags)`."""

    def __init__(self):
        self.procs: list = []
        self.reccs: set = set()  # (sandbox, pid) of each recc seen: an odd-named child is kept when its parent is one
        self.sandboxes: list = []
        self.files: list = []
        self.resolved: dict = {}

    def add(self, record: dict, binary: str = "") -> None:
        element = record.get("element")
        if not element:
            return
        words = record.get("argv_words") or (record.get("cmd") or "").split()  # UX-1771
        sandbox = record.get("invocation") or element
        flat = unwrap(words)
        name = os.path.basename(flat[0]) if flat else ""
        if is_recc(words):
            kind = RECC
            self.reccs.add((sandbox, record.get("pid")))
        elif name in _COMPILER_PROPER or (_CLANG.match(name) and len(flat) > 1 and flat[1] == "-cc1"):
            kind = CC
        elif name == "as":
            kind = AS
        elif _FAMILY.match(name) or (sandbox, record.get("ppid")) in self.reccs:
            kind = OTHER
        else:
            return
        end = record.get("end_ts")
        end = record.get("end_bound_ts") if end is None else end
        self.procs.append(
            (sandbox, record.get("pid"), record.get("ppid"), record["start_ts"], end, element, kind,
             record.get("cpu_us") or 0, _flags(flat, record))
        )  # fmt: skip

    def absorb(self, other: "ReccCost") -> None:
        self.procs.extend(other.procs)
        self.reccs |= other.reccs

    def attach(self, sandboxes: list, files: list, resolved: Optional[dict] = None) -> None:
        """The shim's invocation rows, the sidecar's statsd rows and `resolved`, which `finish` joins to elements."""
        self.sandboxes, self.files, self.resolved = sandboxes or [], files or [], resolved or {}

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
        parent = self._links()
        roots, out = self._roots(parent), {}
        wrappers = {up for i, up in parent.items() if up is not None and self.procs[i][6] == self.procs[up][6] == RECC}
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
            if proc[6] == RECC and index not in wrappers:
                _classify(out[proc[5]], by_recc.get(index, []))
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
        unattributed = None
        by_nonce = {row["recc_nonce"]: row for row in self.sandboxes if row.get("recc_nonce")}
        for file in self.files:
            row = by_nonce.get(file.get("nonce"))
            element = owner(row) if row else None
            if element is None:
                unattributed = _sum_counters(unattributed or {}, file)
            else:
                metrics[element] = _sum_counters(metrics.get(element, {}), file)
        blocks = {}
        ran = {element for element, entry in stats.items() if entry["invocations"]}
        for element in sorted(ran | set(metrics)):  # absent, not zero, where recc did not run
            blocks[element] = _block(stats.get(element) or _blank(), metrics.get(element), modes.get(element, []))
        return {"blocks": blocks, "unattributed": unattributed}

    def report_keys(self) -> dict:
        """`recc` `{element: block}` and `recc_metrics_unattributed` (counters), each only where recc left one."""
        found = self.finish()
        keys = {"recc": found["blocks"], "recc_metrics_unattributed": found["unattributed"]}
        return {key: value for key, value in keys.items() if value}

    def _row_owner(self):
        """`row -> element`: `resolved`, else the fold's own records; a shim pid two rows share names no element
        through the fold, so each such row answers by the element its own sandbox recorded."""
        owners = {str(proc[0]): proc[5] for proc in self.procs}
        owners.update({str(key): value for key, value in self.resolved.items()})
        ids = collections.Counter(str(row.get("invocation_id")) for row in self.sandboxes)

        def owner(row: dict) -> Optional[str]:
            key = str(row.get("invocation_id"))
            return row.get("dir_tag") if ids[key] > 1 else owners.get(key)

        return owner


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
    keys = ("hits", "misses", "execute_local", "execute_remote", "compiler_deps_ms", "unparsed_lines")
    return {key: into.get(key, 0) + (file.get(key) or 0) for key in keys}


def _null_reason(rows: list) -> str:
    """Why an element read no metrics: what its sandboxes' env said; `missing` when the capture redirected the
    file and none arrived, `not-collected` when it did not redirect or no sandbox row says."""
    modes = {row.get("recc_metrics") for row in rows}
    if "udp" in modes or "stderr" in modes:
        return "udp" if "udp" in modes else "stderr"
    if any(row.get("recc_nonce") for row in rows):
        return "missing"
    return "off" if modes == {"off"} else "not-collected"


def _block(entry: dict, metrics: Optional[dict], rows: list) -> dict:
    reason, avoided = None, None
    if metrics is None:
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
        "metrics": metrics,
        "metrics_reason": reason,
    }
    return block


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
