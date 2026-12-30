"""UX-1573: each element's compiler-proper CPU, keyed by the source file the compiler proper read.

The compiler proper is `cc1`, `cc1plus`, a `clang -cc1`, or a `clang -c`/`-S` driver that spawned no `-cc1` child
(clang compiles in the driver by default): a driver with a child holds ~0 of the CPU and is not counted. Its input
is the first token with a source suffix that is no option's value; a path is normalised (`..`) and keyed by its
directory. At `finish` an element's tree is the top-level component holding the most CPU, its root the common
directory under it, and its directories are summed under that root at depth 1 and 2. A relative path, an
`argv=cut` record, one with no input, one outside the tree and a build system's scratch folder go to the published unkeyed bucket, so for every
element `sum(depth_N) + depth_N_rest + unkeyed == compiler_cpu_us`, exactly (`invariant_holds`). Integer sums and
lists merged by `absorb`, drivers resolved at `finish`: N shards' fold is the one-pass fold.
"""

import os
import re

#: The C-family suffixes a compiler proper reads, gcc(1) "Options Controlling the Kind of Output".
SOURCE_SUFFIXES = frozenset((
    ".c", ".i", ".ii", ".cc", ".cp", ".cxx", ".cpp", ".CPP", ".c++", ".C", ".m", ".mi", ".mm", ".M", ".mii",
    ".h", ".hh", ".H", ".hp", ".hxx", ".hpp", ".HPP", ".h++", ".tcc", ".S", ".sx",
))  # fmt: skip
#: Options whose value is the next token, never the input: macros, include dirs, outputs, dependency targets.
VALUE_OPTIONS = frozenset((
    "-D", "-U", "-I", "-isystem", "-iquote", "-idirafter", "-isysroot", "-iprefix", "-iwithprefix",
    "-iwithprefixbefore", "-internal-isystem", "-internal-externc-isystem", "-resource-dir", "-include",
    "-imacros", "-include-pch", "-x", "-Xclang", "-Xpreprocessor", "-o", "-MF", "-MT", "-MQ", "-MD", "-MMD",
    "-dumpbase", "-dumpbase-ext", "-dumpdir", "-auxbase", "-auxbase-strip", "-main-file-name",
    "-dependency-file",
))  # fmt: skip
#: `cc1`'s `-MD file` takes a value; a driver's `-MD` does not.
_DRIVER_FLAGS = frozenset({"-MD", "-MMD"})
_GCC_PROPER = frozenset({"cc1", "cc1plus"})
_CLANG = re.compile(r"^(?:[\w.]+-)*clang(?:\+\+)?(?:-\d+(?:\.\d+)*)?$")
#: How many subtrees each depth publishes by name; the rest are one summed row.
TOP_SUBTREES = 10
DEPTHS = (1, 2)
RELATIVE, ARGV_CUT, PATHLESS, OUTSIDE = "relative", "argv_cut", "pathless", "outside_tree"
_REASONS = (RELATIVE, ARGV_CUT, PATHLESS, OUTSIDE)


def is_compiler_proper(words) -> bool:
    name = os.path.basename(words[0]) if words else ""
    return name in _GCC_PROPER or (_CLANG.match(name) is not None and len(words) > 1 and words[1] == "-cc1")


def is_compiling_driver(words) -> bool:
    """A clang driver asked to compile: in-process unless a `-cc1` child shows it was not."""
    name = os.path.basename(words[0]) if words else ""
    tool = len(words) > 1 and words[1].startswith("-cc1")  # `-cc1`, `-cc1as`: a frontend, never a driver
    return _CLANG.match(name) is not None and not tool and ("-c" in words or "-S" in words)


def input_path(words, driver: bool = False):
    """The input: the first source-suffixed token that is no option's value, or None."""
    takes_value = VALUE_OPTIONS - _DRIVER_FLAGS if driver else VALUE_OPTIONS
    skip = False
    for word in words[1:]:
        if skip:
            skip = False
        elif word in takes_value:
            skip = True
        elif not word.startswith("-") and os.path.splitext(word)[1] in SOURCE_SUFFIXES:
            return word
    return None


def directory_key(path: str) -> str:
    """An absolute input's directory, `..` resolved; two files of one name in two directories stay apart."""
    return os.path.dirname(os.path.normpath("/" + path.lstrip("/")))


def is_scratch(directory: str) -> bool:
    """UX-4466: a folder made for a probe or a generated file, never a source's: meson's and cmake's own, g-ir-scanner's, and all of /tmp, where BuildStream stages no source.

    `CMakeFiles/<target>.dir` is kept: a target's precompiled header is compiled there."""
    parts = directory.split("/")[1:]
    return (
        parts[0] == "tmp"
        or "meson-private" in parts
        or any(name.startswith("tmp-introspect") for name in parts)
        or any(name == "CMakeFiles" and not after.endswith(".dir") for name, after in zip(parts, [*parts[1:], ""]))
    )


def _empty() -> dict:
    return dict.fromkeys(("cpu_us", "processes", *_REASONS), 0)


class SubtreeCost:
    """The fold's accumulator: `{element: {directory: [cpu_us, processes]}}`, each element's unkeyed bucket, and
    the clang drivers and `-cc1` parents `finish` resolves."""

    def __init__(self):
        self.dirs: dict = {}
        self.unkeyed: dict = {}
        self.drivers: list = []  # (sandbox, pid, start, end, element, key or reason, cpu)
        self.parents: dict = {}  # (sandbox, ppid) -> [a -cc1 child's start, ...]

    def add(self, record: dict, binary: str) -> None:
        if binary not in _GCC_PROPER and "clang" not in binary:
            return
        element = record.get("element")
        words = record.get("argv_words") or (record.get("cmd") or "").split()  # UX-1771
        if not element:
            return
        sandbox = record.get("invocation") or element
        if is_compiler_proper(words):
            if binary not in _GCC_PROPER:
                self.parents.setdefault((sandbox, record.get("ppid")), []).append(record["start_ts"])
            self._count(element, _keyed(record, words, False), record.get("cpu_us") or 0)
        elif is_compiling_driver(words):
            end = record.get("end_ts") or record.get("end_bound_ts")  # UX-1687: a killed one was gone by then
            key = _keyed(record, words, True)
            self.drivers.append(
                (sandbox, record.get("pid"), record["start_ts"], end, element, key, record.get("cpu_us") or 0)
            )

    def _count(self, element, key, cpu, dirs=None, unkeyed=None) -> None:
        if key in _REASONS:
            bucket = (self.unkeyed if unkeyed is None else unkeyed).setdefault(element, _empty())
            bucket["cpu_us"] += cpu
            bucket["processes"] += 1
            bucket[key] += 1
            return
        stat = (self.dirs if dirs is None else dirs).setdefault(element, {}).setdefault(key, [0, 0])
        stat[0] += cpu
        stat[1] += 1

    def absorb(self, other: "SubtreeCost") -> None:
        for element, dirs in other.dirs.items():
            mine = self.dirs.setdefault(element, {})
            for key, (cpu, count) in dirs.items():
                stat = mine.setdefault(key, [0, 0])
                stat[0] += cpu
                stat[1] += count
        for element, theirs in other.unkeyed.items():
            bucket = self.unkeyed.setdefault(element, _empty())
            for name, value in theirs.items():
                bucket[name] += value
        self.drivers.extend(other.drivers)
        for parent, starts in other.parents.items():
            self.parents.setdefault(parent, []).extend(starts)

    def finish(self, top_n: int = TOP_SUBTREES) -> dict:
        """`{element: block}`, heaviest compiler CPU first, then by name: no fold order reaches it."""
        dirs = {element: {key: list(stat) for key, stat in keyed.items()} for element, keyed in self.dirs.items()}
        unkeyed = {element: dict(bucket) for element, bucket in self.unkeyed.items()}
        for sandbox, pid, start, end, element, key, cpu in self.drivers:
            children = self.parents.get((sandbox, pid)) or ()
            if not any(start <= child and (end is None or child <= end) for child in children):
                self._count(element, key, cpu, dirs, unkeyed)
        result = {}
        for element in set(dirs) | set(unkeyed):
            inside, outside = _tree(dirs.get(element) or {})
            bucket = unkeyed.get(element) or _empty()
            bucket["cpu_us"] += outside[0]
            bucket["processes"] += outside[1]
            bucket[OUTSIDE] += outside[1]
            root = os.path.commonpath(list(inside)) if inside else None
            block = {
                "compiler_cpu_us": sum(cpu for cpu, _ in inside.values()) + bucket["cpu_us"],
                "processes": sum(count for _, count in inside.values()) + bucket["processes"],
                "root": root,
                "unkeyed": bucket,
            }
            for depth in DEPTHS:
                rows, rest = _ranked(_at_depth(inside, root, depth), top_n)
                block[f"depth_{depth}"] = rows
                block[f"depth_{depth}_rest"] = rest
            result[element] = block
        return dict(sorted(result.items(), key=lambda kv: (-kv[1]["compiler_cpu_us"], kv[0])))


def _keyed(record: dict, words, driver: bool) -> str:
    """A directory key, or the unkeyed reason."""
    if record.get("argv_cut"):
        return ARGV_CUT
    path = input_path(words, driver)
    if path is None:
        return PATHLESS
    if not os.path.isabs(path):
        return RELATIVE
    directory = directory_key(path)
    return OUTSIDE if is_scratch(directory) else directory


def _top(directory: str) -> str:
    return directory.split("/", 2)[1]


def _tree(dirs: dict) -> tuple:
    """`(the directories under the top-level component holding the most CPU, [cpu_us, processes] of the rest)`."""
    by_top: dict = {}
    for directory, (cpu, count) in dirs.items():
        stat = by_top.setdefault(_top(directory), [0, 0])
        stat[0] += cpu
        stat[1] += count
    if not by_top:
        return {}, [0, 0]
    top = min(by_top, key=lambda name: (-by_top[name][0], -by_top[name][1], name))
    inside = {directory: stat for directory, stat in dirs.items() if _top(directory) == top}
    rest = [sum(stat[i] for name, stat in by_top.items() if name != top) for i in (0, 1)]
    return inside, rest


def _at_depth(dirs: dict, root, depth: int) -> dict:
    """`{subtree: [cpu_us, processes]}`: each directory's first `depth` components under `root`, `.` for root."""
    out: dict = {}
    for directory, (cpu, count) in dirs.items():
        rel = os.path.relpath(directory, root)
        key = "/".join(rel.split("/")[:depth]) if rel != "." else "."
        stat = out.setdefault(key, [0, 0])
        stat[0] += cpu
        stat[1] += count
    return out


def _ranked(subtrees: dict, top_n: int) -> tuple:
    order = sorted(subtrees.items(), key=lambda kv: (-kv[1][0], kv[0]))
    rows = [{"subtree": key, "cpu_us": cpu, "processes": count} for key, (cpu, count) in order[:top_n]]
    tail = order[top_n:]
    return rows, {"cpu_us": sum(cpu for _, (cpu, _c) in tail), "subtrees": len(tail)}


def invariant_holds(block: dict) -> bool:
    """Per depth, the named subtrees, the rest and the unkeyed bucket sum to the element's compiler-proper CPU."""
    whole = block["compiler_cpu_us"]
    return all(
        sum(row["cpu_us"] for row in block[f"depth_{depth}"])
        + block[f"depth_{depth}_rest"]["cpu_us"]
        + block["unkeyed"]["cpu_us"]
        == whole
        for depth in DEPTHS
    )
