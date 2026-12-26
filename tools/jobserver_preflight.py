"""UX-1930: `bga doctor PROJECT --jobserver [-- bst GLOBAL-OPTS build TARGET]`, before the first capture.

Reads one `bst show --deps all` (name, kind, config, env, public) over the capture's own bst global options and
target, and the host; names each pilot hazard once per element with its row and workaround. No token, no build. A project with no finding is never "clear": the last line says what it read
and lists what it did not (Makefiles and generated code, drivers another program starts, the unread counts).
"""

import os
import re
import resource
import subprocess
from pathlib import Path
from typing import Optional

from .bst_extract_run import project_conf_variables
from .bst_native_build_tracer import (
    SPARE_FDS,
    _cmd_targets,
    _public_auth_style,
    admission_refusal,
    read_build_memory,
    read_host_samples,
    subpool_fd,
    usable_cpus,
)
from .bst_run_wrapped import _bst_global_options
from .bst_show_to_graph import FIELD_SEP, RECORD_SEP, _parse_yaml_mapping
from .native_trace.pool_escapes import is_make

OK, FAIL, WARN, SKIP = "ok", "fail", "warn", "skip"
SHOW_FORMAT = FIELD_SEP.join(["%{name}", "%{kind}", "%{config}", "%{env}", "%{public}"]) + RECORD_SEP
#: id -> (status, owning rows, what it is, workaround; `{el}` is the element)
HAZARDS = {
    "jobserver-abs-make": (
        WARN,
        "UX-3766",
        "a make by absolute path: one before 4.4 that is static, renamed or under an LD_PRELOAD reset still stops "
        "on `fifo:` (rc 2)",
        "--jobserver-auth-override fd:{el}",
    ),
}
_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)(\w+)\1")
_ASSIGN = re.compile(r"[A-Za-z_]\w*(\+|:{1,3})?=")
_VAR = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
_KEYWORDS = frozenset({"then", "do", "else", "elif", "if", "while", "until", "!", "{", "}"})
_PREFIX = frozenset({"env", "time", "exec", "nice", "command", "export", "nohup"})
_SHELLS = frozenset({"sh", "bash", "dash", "zsh"})
UNREAD_ALWAYS = (
    "Makefiles and generated code",
    "drivers another program starts (cmake --build, ninja, samu)",
    "each sandbox's make count and version",
    "command-line overrides",
)
#: A shell word: its text, or None when it holds an expansion the reader cannot resolve.
Word = Optional[str]


def _expansion(text: str, at: int, env: dict) -> tuple[Word, int]:
    """`(value or None, index past it)` for the `$` at `text[at]`: `${X}` and `$X` from `env` only."""
    if text[at + 1 : at + 2] == "(":
        depth, end = 0, at + 1
        while end < len(text):
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            end += 1
            if depth == 0:
                break
        return None, end
    hit = _VAR.match(text, at)
    if not hit:
        close = text.find("}", at)
        return (None, close + 1) if text[at + 1 : at + 2] == "{" and close > 0 else ("$", at + 1)
    name = hit[1] or hit[2]
    return (str(env[name]), hit.end()) if name in env else (None, hit.end())


class _Words:
    """One command string's words, split into segments at `; & | ( )` and newlines, quotes and expansions read."""

    def __init__(self, env: dict):
        self.env, self.segments, self.seg = env, [], []
        self.buf, self.has, self.dyn, self.quote = "", False, False, None

    def word(self) -> None:
        if self.has:
            self.seg.append(None if self.dyn else self.buf)
        self.buf, self.has, self.dyn = "", False, False

    def end_segment(self) -> None:
        self.word()
        self.segments.append(self.seg)
        self.seg = []

    def add(self, text: str) -> None:
        self.buf, self.has = self.buf + text, True

    def expand(self, value: Word) -> None:
        if value is None:
            self.dyn, self.has = True, True
        elif self.quote:
            self.add(value)
        else:
            for piece in re.split(r"(\s+)", value):
                if piece.isspace():
                    self.word()
                elif piece:
                    self.add(piece)

    def quoted(self, text: str, at: int) -> Optional[int]:
        """The index to go on from after a quote, escape, backtick or `$` at `text[at]`; None for neither."""
        ch = text[at]
        if self.quote == "'":
            self.quote = None if ch == "'" else "'"
            self.add("" if ch == "'" else ch)
        elif ch == "\\" and at + 1 < len(text) and (self.quote is None or text[at + 1] in '"\\$`'):
            self.add(text[at + 1])
            return at + 2
        elif ch == "`":
            end = text.find("`", at + 1)
            self.expand(None)
            return len(text) if end < 0 else end + 1
        elif ch == "$":
            value, end = _expansion(text, at, self.env)
            self.expand(value)
            return end
        elif ch == '"':
            self.quote = None if self.quote else '"'
            self.has = True
        elif ch == "'" and self.quote is None:
            self.quote, self.has = "'", True
        else:
            return None
        return at + 1

    def plain(self, text: str, at: int) -> int:
        ch = text[at]
        if self.quote is None and ch in ";&|()\n":
            self.end_segment()
        elif self.quote is None and ch in " \t":
            self.word()
        elif self.quote is None and ch == "#" and not self.has:
            end = text.find("\n", at)
            return len(text) if end < 0 else end
        else:
            self.add(ch)
        return at + 1


def scan(text: str, env: dict) -> tuple[list, int]:
    """`(segments, here-docs)`: one command string as segments of words; here-doc bodies are skipped, not read."""
    heredocs, kept, skipping = 0, [], None
    for line in text.replace("\\\n", "").split("\n"):
        if skipping is not None:
            skipping = None if line.strip() == skipping else skipping
            continue
        hit = _HEREDOC.search(line)
        skipping, heredocs = (hit[2], heredocs + 1) if hit else (None, heredocs)
        kept.append(line)
    text, words, at = "\n".join(kept), _Words(env), 0
    while at < len(text):
        step = words.quoted(text, at)
        at = words.plain(text, at) if step is None else step
    words.end_segment()
    return words.segments, heredocs


def _strip(seg: list) -> tuple[list, Word, list]:
    """`(leading assignment words, program word, its args)` of one segment, keywords and prefix programs skipped."""
    at = 0
    while at < len(seg) and seg[at] in _KEYWORDS:
        at += 1
    assigns = []
    while at < len(seg) and seg[at] is not None:
        word = seg[at]
        if word in _PREFIX:
            at += 1
            while at < len(seg) and (seg[at] or "").startswith("-"):
                at += 2 if seg[at] == "-n" else 1
        elif _ASSIGN.match(word):
            assigns.append(word)
            at += 1
        else:
            break
    return assigns, (seg[at] if at < len(seg) else ""), seg[at + 1 :]


def _leaves(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, (dict, list)):
        for value in node.values() if isinstance(node, dict) else node:
            yield from _leaves(value)


def _segment(seg: list, hit, unread: dict) -> None:
    _, program, args = _strip(seg)
    base = os.path.basename(program) if program else ""
    if program is None and seg:
        unread["unexpandable words"] += 1
    elif base == "eval" or (base in _SHELLS and any(re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", a or "") for a in args)):
        unread["sh -c/eval"] += 1
    elif base in ("bmake", "xargs"):
        unread["bmake/xargs"] += 1
    if program and is_make(program):
        unread["unexpandable words"] += None in args
        if program.startswith("/"):
            hit("jobserver-abs-make", " ".join(w for w in seg if w is not None)[:80])


def scan_element(element: dict) -> tuple[dict, dict]:
    """`({hazard id: [examples]}, {unread kind: count})` of one element's config strings."""
    found: dict = {}
    unread = {"here-docs": 0, "sh -c/eval": 0, "unexpandable words": 0, "bmake/xargs": 0}

    def hit(hazard, example):
        if hazard in HAZARDS:  # a retired finding is one deleted HAZARDS line
            found.setdefault(hazard, []).append(example)

    for string in _leaves(element["config"]):
        segments, heredocs = scan(string, element["env"])
        unread["here-docs"] += heredocs
        for seg in segments:
            _segment(seg, hit, unread)
    return found, unread


def _all_elements(project_dir: str) -> list:
    from .bga_doctor import discover_elements

    return discover_elements(project_dir)


def read_show(project_dir: str, cmd: Optional[list], run=subprocess.run):
    """`(elements, error)`: `bst show --deps all` over the capture's own global options and targets."""
    cmd = cmd or ["bst"]
    opts = _bst_global_options(cmd)[0] if len(cmd) > 1 else []
    targets = _cmd_targets(cmd) or _all_elements(project_dir)
    argv = [cmd[0], *opts, "show", "--deps", "all", "--format", SHOW_FORMAT, *targets]
    try:
        done = run(argv, cwd=project_dir, capture_output=True, text=True, check=False, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, f"{' '.join(argv[:3])}: {error}"
    if done.returncode != 0:
        return None, f"`bst show` exited {done.returncode}: {done.stderr.strip()[-400:]}"
    elements = []
    for record in done.stdout.split(RECORD_SEP):
        parts = record.strip("\n").split(FIELD_SEP)
        if len(parts) == 5:
            name, kind, config, env, public = parts
            elements.append(
                {
                    "name": name,
                    "kind": kind,
                    "config": _parse_yaml_mapping(config),
                    "env": _parse_yaml_mapping(env),
                    "public": public,
                }
            )
    return (elements, None) if elements else (None, "`bst show` listed no element")


def baseline_peak(run_dir: str) -> Optional[int]:
    """The most memory in use at any host sample of the run: `MemTotal - MemAvailable`, page cache not counted."""
    for directory in (Path(run_dir).parent, Path(run_dir)):
        path = directory / "host-samples.jsonl"
        if path.is_file():
            series = read_host_samples(str(path))  # an interrupted run's torn last line is skipped
            rows = [series["header"], *series["samples"]]
            total = next((r["mem_total_kb"] for r in rows if r.get("mem_total_kb")), None)
            used = [total - r["mem_available_kb"] for r in rows if total and r.get("mem_available_kb") is not None]
            return max(used) * 1024 if used else None
    return None


def read_host() -> dict:
    memory, bound_by = read_build_memory()
    return {
        "cpus": usable_cpus(),
        "host_cpus": os.cpu_count() or 1,
        "nofile_soft": resource.getrlimit(resource.RLIMIT_NOFILE)[0],
        "nofile_hard": resource.getrlimit(resource.RLIMIT_NOFILE)[1],
        "memory": memory,
        "bound_by": bound_by,
    }


def _check(id, status, summary, remedy=None, detail=None, **extra) -> dict:
    return {
        "id": id,
        "status": status,
        "summary": summary,
        "remedy": remedy,
        "detail": detail or [],
        "element": None,
        "row": None,
        **extra,
    }


def _memory_check(host: dict, baseline: Optional[str]) -> dict:
    if baseline is None:
        return _check("jobserver-memory", SKIP, "no --baseline RUN: the memory check needs a baseline's peak")
    peak = baseline_peak(baseline)
    if peak is None or host["memory"] is None:
        return _check("jobserver-memory", SKIP, f"no peak in {baseline}'s host samples, or no memory read")
    free = f"{host['memory'] >> 20} MiB free"
    if host["memory"] >= 3 * peak:
        return _check("jobserver-memory", OK, f"{free} >= 3x the baseline's peak {peak >> 20} MiB in use")
    own = "this process's own cgroup (the job's may differ)"
    bound = own if host["bound_by"] == "cgroup" else "MemAvailable (counts page cache)"
    return _check(
        "jobserver-memory",
        WARN,
        f"{free} by {bound} < 3x the baseline's peak {peak >> 20} MiB in use",
        "free memory, or a smaller --jobserver-capacity",
    )


def host_checks(count: int, max_jobs: int, host: dict, baseline: Optional[str]) -> list:
    checks = []
    if host["cpus"] < max_jobs:
        said = f"{host['cpus']} usable CPUs (affinity and cgroup quota) < max-jobs {max_jobs}"
        checks.append(
            _check("jobserver-cpus", WARN, said, "--jobserver-capacity N, N at most the usable CPUs", row="UX-1662")
        )
    hard = host["nofile_hard"]
    plan = count + SPARE_FDS
    if hard != resource.RLIM_INFINITY and plan > hard:
        said = (
            f"{count} elements need at least {plan} open files under --plan "
            f"(a lower bound, the doctor's own descriptors uncounted); the hard limit is {hard}"
        )
        remedy = "raise the hard limit (`ulimit -Hn`) or capture fewer elements"
        checks.append(_check("jobserver-fds", FAIL, said, remedy, row="UX-1464"))
    return [*checks, *_subpool_check(host), _memory_check(host, baseline)]


def _subpool_check(host: dict) -> list:
    """UX-1942: a relay's `fifo:` sub-pool needs fd SUBPOOL_FD under the soft limit."""
    fd, why = subpool_fd()
    if fd is None:
        return [_check("jobserver-fds", SKIP, f"the sub-pool's fd is unread: {why}", row="UX-1942")]
    inf = resource.RLIM_INFINITY
    hard = host["nofile_hard"]
    soft = host["nofile_soft"]
    if soft == inf or soft > fd:
        return []
    binds = hard != inf and hard <= fd
    said = (
        f"the capture runs under a soft open-file limit of {soft} (hard {hard}), at or under fd {fd}: a relay's "
        "sub-pool falls back to the pair and a make's plain lines get no pool"
    )
    remedy = (
        f"raise the hard limit past {fd} (`ulimit -Hn`)" if binds else f"raise the soft limit past {fd} (`ulimit -n`)"
    )
    return [_check("jobserver-fds", WARN, said, remedy, row="UX-1942")]


def _max_jobs(cmd: Optional[list]) -> Optional[int]:
    opts = _bst_global_options(cmd)[0] if cmd and len(cmd) > 1 else []
    given = ""
    for at, opt in enumerate(opts):  # UX-1944: both of click's spellings; the last one wins, as in click
        if opt == "--max-jobs" and at + 1 < len(opts):
            given = opts[at + 1]
        elif opt.startswith("--max-jobs="):
            given = opt.partition("=")[2]
    return int(given) if given.isdigit() else None


def _element_checks(elements: list, unread: dict) -> list:
    checks = []
    for element in elements:
        name, style = element["name"], _public_auth_style(element["public"])
        if style:
            checks.append(_check("jobserver-overridden", OK, f"{name}: already overridden ({style})", element=name))
            continue
        found, counts = scan_element(element)
        for kind, number in counts.items():
            unread[kind] = unread.get(kind, 0) + number
        for hazard, examples in found.items():
            status, rows, what, flag = HAZARDS[hazard]
            said = f"{name}: {what} x{len(examples)} ({rows})"
            checks.append(
                _check(hazard, status, said, flag.format(el=name), sorted(set(examples))[:3], element=name, row=rows)
            )
    return checks


def preflight(
    project_dir: str, cmd: Optional[list] = None, baseline: Optional[str] = None, show=None, host=None
) -> list:
    removed = admission_refusal("auto")
    refused = [_check("jobserver-admission", FAIL, removed, "unset BGA_ADMISSION", row="UX-2611")] if removed else []
    elements, error = (show or read_show)(project_dir, cmd)
    if elements is None:
        said = f"the project did not load: {error}"
        return [*refused, _check("jobserver-show", FAIL, said, "fix the project first: `bga doctor PROJECT`")]
    reading, given, unread = (host or read_host)(), _max_jobs(cmd), {}
    max_jobs = given or reading["host_cpus"]
    checks = refused + _element_checks(elements, unread)
    unreadable = project_conf_variables(project_dir)[1] if max_jobs > 1 else None
    if unreadable:  # UX-2014: the declaration reads as absent, and the reader is told why
        said = f"could not read project.conf, so no `bga-jobserver-env` is declared: {unreadable}"
        checks.append(_check("jobserver-conf", WARN, said, "make project.conf a mapping with `variables:` a mapping"))
    checks += host_checks(len(elements), max_jobs, reading, baseline)
    scope = f"max-jobs {max_jobs}" + (
        " (the capture's)" if given else " (the default, host CPUs; per-element values unread)"
    )
    counted = ", ".join(f"{n} {k}" for k, n in unread.items() if n) or "none"
    named = sum(c["id"] in HAZARDS for c in checks)
    lead = f"{named} hazards named" if named else f"no hazard in {len(elements)} elements' command text"
    unread_line = f"Unread: {'; '.join(UNREAD_ALWAYS)}; counted unread: {counted}"
    checks.append(_check("jobserver-summary", WARN, f"{lead}, at {scope}; this is not a clear. {unread_line}"))
    return checks
