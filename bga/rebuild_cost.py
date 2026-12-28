"""`UX-1801`: what each element's changes cost over the window, `churn/v1`'s `rebuild_cost`.

A commit costs the measured build time of the union of elements it re-keyed, counted under its widest
keyed element. Only elements the run built are priced; the rest are counted and named, never 0 s.
"""

import re
import signal
import threading
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from .blast import _tasks_of
from .cache_effectiveness import built_elements
from .graph.edg import _popcount, compute_element_durations
from .plural import plural
from .project_graph import ProjectError, printable
from .run_store import as_typed

CLASSES_KEY = "bga-cause-classes"
#: The prototype's name rules in its order: the first that matches names the class.
DEFAULT_CLASSES = (
    ("interface", r"linux-headers|glibc|headers\.bst|libxcrypt"),
    ("toolchain", r"gcc|binutils|binary-seed|llvm|clang"),
    (
        "build tools",
        r"python3|meson|cmake|pkg-config|rsync|perl|m4|autoconf|automake|libtool|bison|flex|git-minimal|ninja|"
        r"gettext|texinfo|help2man|gnu-config|bash|gawk|sed|grep|coreutils|make\.bst|buildsystem|bpf|xz|tar|gzip|"
        r"bzip2|zstd|diffutils|findutils|patch",
    ),
)
REST = "other"  # reserved: a declared project's names that no rule matches
MATCH_BUDGET_S = 5.0  # a declared pattern is the project's: one that backtracks without end is refused
_TOP = 10


class _Expired(Exception):
    pass


@contextmanager
def _within(seconds: float):
    """Raise `_Expired` in the block after `seconds`; `re` checks for signals while it backtracks."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def expire(signum, frame):
        raise _Expired()

    handler = signal.signal(signal.SIGALRM, expire)
    timer = signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, *timer)
        signal.signal(signal.SIGALRM, handler or signal.SIG_DFL)


def cause_classes(variables: dict) -> tuple[list, str, str]:
    """`(rules, the class of a name no rule matches, "default" or "project.conf")`, of the composed variables."""
    declared = variables.get(CLASSES_KEY)
    if declared in (None, ""):
        return [(name, re.compile(rule)) for name, rule in DEFAULT_CLASSES], "libraries", "default"
    if not isinstance(declared, str):
        raise ProjectError(f"{CLASSES_KEY} in project.conf is not a string of `name=regex;name=regex`.")
    rules = []
    for entry in filter(None, (part.strip() for part in declared.split(";"))):
        name, _, rule = (part.strip() for part in entry.partition("="))
        if not name or not rule:
            raise ProjectError(f"{CLASSES_KEY} entry '{printable(entry)}' in project.conf is not `name=regex`.")
        if name == REST:
            raise ProjectError(
                f"{CLASSES_KEY} entry '{printable(entry)}' in project.conf declares `{REST}`, the class of the "
                "names no rule matches."
            )
        try:
            rules.append((name, re.compile(rule)))
        except (re.error, OverflowError, RecursionError, ValueError) as error:
            raise ProjectError(
                f"{CLASSES_KEY} entry '{printable(entry)}' in project.conf is not a pattern ({printable(str(error))})."
            ) from None
    return rules, REST, "project.conf"


def classify(names, rules: list, rest: str, budget_s: float = MATCH_BUDGET_S) -> dict:
    """Each name's class: the first rule found in it, else `rest`."""
    classes, running = {}, ("", "", "")
    try:
        with _within(budget_s):
            for name in names:
                classes[name] = rest
                for label, rule in rules:
                    running = (label, rule.pattern, name)
                    if rule.search(name):
                        classes[name] = label
                        break
    except _Expired:
        label, pattern, name = (printable(part) for part in running)
        name = name if len(name) <= 80 else f"{name[:79]}…"
        raise ProjectError(
            f"{CLASSES_KEY} entry '{label}={pattern}' in project.conf took over {budget_s:g} s on the element "
            f"names (at {name}): simplify the pattern."
        ) from None
    return classes


def run_times(run_dir: str) -> tuple[dict, set]:
    """The measured build time of each element the run built, and every element it ran a task for."""
    try:
        tasks = _tasks_of(Path(run_dir))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as error:
        said = (str(error).splitlines() or [type(error).__name__])[0]
        raise ProjectError(
            f"{run_dir} is not a run directory ({printable(said)}). A snapshot's run directory is `<snapshot>/run`."
        ) from None
    # A failed build measured no build, and a fetch longer than the build is not its price.
    built = [task for task in tasks if not task.failed and built_elements([task])]
    return compute_element_durations(built), {task.task_key.element_uid for task in tasks}


def _rank(row: dict) -> tuple:
    """By measured time; the rows without one after, by re-keyed builds; then by name."""
    time_us = row.get("build_us")
    return (time_us is None, -(row["rekeyed_builds"] if time_us is None else time_us), row["name"])


def _row(fields: dict, tally: Counter, with_run: bool) -> dict:
    row = {**fields, "commits": tally["commits"], "rekeyed_builds": tally["rekeyed_builds"]}
    if with_run:
        row["priced_builds"] = tally["priced_builds"]
    if tally["priced_builds"]:  # no measured build is no figure, not 0 s
        row["build_us"] = tally["build_us"]
    return row


def _why_not(run_dir: Optional[str], built: dict, priced: dict, priced_builds: int) -> Optional[str]:
    """Why there is no time to show, or None."""
    if run_dir is None:
        return "no run given"
    if not built:
        return "the run built no element"
    if not priced:
        return f"none of the {plural(len(built), 'element')} the run built is counted in this checkout"
    return None if priced_builds else "no re-keyed element has a measured build"


def _tallies(landings: list, masks: list, closure, priced: dict, label: dict) -> tuple[dict, dict, Counter]:
    """Per widest element, per its class, and in all: each commit's union priced once."""
    priced_mask = 0
    for uid in priced:
        priced_mask |= closure.bit(uid)
    causes: dict[str, Counter] = {}
    classes: dict[str, Counter] = {}
    total: Counter = Counter()
    prices: dict[int, tuple] = {}
    for landing, mask in zip(landings, masks):
        if mask not in prices:
            prices[mask] = (_popcount(mask & priced_mask), closure.mask_sum(mask, priced))
        builds, time_us = prices[mask]
        tally = {"commits": 1, "rekeyed_builds": landing["rekeyed"], "priced_builds": builds, "build_us": time_us}
        widest = landing["widest"]
        for into in (causes.setdefault(widest, Counter()), classes.setdefault(label[widest], Counter()), total):
            into.update(tally)
    return causes, classes, total


def rebuild_cost(document: dict, masks: list, closure, variables: dict, run_dir: Optional[str] = None) -> dict:
    """The block for a history document; `masks` are its landings' re-keyed sets."""
    rules, rest, source = cause_classes(variables)
    landings = document["landings"]
    label = classify(sorted({landing["widest"] for landing in landings}), rules, rest)
    names = {element["name"] for element in document["elements"]}
    built, ran = run_times(run_dir) if run_dir is not None else ({}, set())
    priced = {uid: time_us for uid, time_us in built.items() if uid in names}  # exact uid: no prefix is stripped
    causes, classes, total = _tallies(landings, masks, closure, priced, label)
    with_run = run_dir is not None
    block = {
        "classes_from": source,
        "classes": sorted((_row({"name": n}, t, with_run) for n, t in classes.items()), key=_rank),
    }
    reason = _why_not(run_dir, built, priced, total["priced_builds"])
    if reason:
        block["not_priced"] = reason
    if not with_run:
        return block

    rekeyed = {element["name"]: element["rekeyed_commits"] for element in document["elements"]}
    block["run"] = as_typed(str(run_dir))
    block["priced_elements"] = len(priced)
    block["priced_builds"] = total["priced_builds"]
    if total["priced_builds"]:
        block["build_us"] = total["build_us"]
    block["causes"] = sorted((_row({"name": n, "class": label[n]}, t, with_run) for n, t in causes.items()), key=_rank)
    block["unpriced"] = sorted(names - set(priced), key=lambda name: (-rekeyed[name], name))
    block["absent"] = sorted(uid for uid in ran if not closure.bit(uid))
    return block


def _share(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "-"


def _time(time_us: Optional[int]) -> str:
    if time_us is None:
        return "-"
    return f"{time_us / 3.6e9:,.1f} h" if time_us >= 3.6e9 else f"{time_us / 1e6:,.1f} s"


def _rules(block: dict) -> str:
    return "default name rules" if block["classes_from"] == "default" else f"{CLASSES_KEY} in project.conf"


def render_classes(document: dict) -> list:
    """Without a run: each class's share of the re-keyed builds."""
    block, total = document["rebuild_cost"], document["commits"]["rekeyed_builds"]
    shares = ", ".join(f"{printable(c['name'])} {_share(c['rekeyed_builds'], total)}" for c in block["classes"])
    lines = [f"Re-keyed builds by cause class ({_rules(block)}): {shares}."] if shares else []
    return lines + [f"not priced: {block['not_priced']} (--run RUN prices them in measured build time)."]


def _left_out(causes: list) -> list:
    """The causes that re-key most and that the table, ranked by measured time, does not show."""
    most = sorted(causes, key=lambda c: (-c["rekeyed_builds"], c["name"]))[:_TOP]
    shown = {c["name"] for c in causes[:_TOP]}
    missing = [c for c in most if c["name"] not in shown and c["priced_builds"] < c["rekeyed_builds"]]
    if not missing:
        return []
    first = missing[0]
    return [
        f"{len(missing)} of the {len(most)} causes with the most re-keyed builds are not above and have unpriced "
        f"builds; the largest is {printable(first['name'])} ({first['rekeyed_builds']:,} builds, "
        f"{_share(first['priced_builds'], first['rekeyed_builds'])} priced)."
    ]


def render_cost(document: dict) -> list:
    """With a run: how much of the window it prices first, then what costs most."""
    block, total = document["rebuild_cost"], document["commits"]["rekeyed_builds"]
    elements = document["graph"]["element_count"]
    days = plural(document["window"]["days"], "day")
    priced = block["priced_builds"]
    covered = f"{block['priced_elements']:,} of {elements:,} elements"
    unjudged = document["commits"]["not_judged"]
    left_out = f"{plural(unjudged, 'commit')} not judged"
    run = printable(block["run"])
    if "not_priced" in block:
        first = (
            f"Not priced at the times of {run}: {block['not_priced']}. {total:,} element builds re-keyed over "
            f"{days} have no time; {left_out}."
        )
    else:
        which = (
            f"every re-keyed build ({total:,}; {covered})"
            if priced == total
            else f"{_share(priced, total)} of re-keyed builds ({priced:,} of {total:,}; {covered})"
        )
        whole = "not hours spent" if priced == total else "not hours spent nor the project's cost"
        first = (
            f"Priced {which}: replayed at the times of {run} they would take {_time(block['build_us'])} over "
            f"{days}, {whole}; {left_out}."
        )
    lines = [first]
    causes = block["causes"]
    if causes:
        order = "by priced build time" if block.get("build_us") is not None else "by re-keyed builds"
        lines += [
            "",
            f"Costliest changes {order} (top {min(_TOP, len(causes))} of {len(causes):,}; a commit counts under "
            "its widest element; all in -f json):",
            f"{'time':>10} {'priced':>7} {'re-keyed builds':>15} {'commits':>8}  {'class':<12} element",
        ]
        lines += [
            f"{_time(c.get('build_us')):>10} {_share(c['priced_builds'], c['rekeyed_builds']):>7} "
            f"{c['rekeyed_builds']:>15,} {c['commits']:>8,}  {printable(c['class']):<12} {printable(c['name'])}"
            for c in causes[:_TOP]
        ]
        lines += _left_out(causes)
        of_priced = "time" if "not_priced" in block else f"time, of the priced {_share(priced, total)}"
        lines += [
            "",
            f"Cause classes ({_rules(block)}):",
            f"{'re-keyed builds':>15}  {of_priced:>26}  class",
        ]
        lines += [
            f"{_share(c['rekeyed_builds'], total):>15}  "
            f"{_share(c.get('build_us', 0), block.get('build_us', 0)) if 'build_us' in c else '-':>26}  "
            f"{printable(c['name'])}"
            for c in block["classes"]
        ]
    if block["unpriced"]:
        rekeyed = {element["name"]: element["rekeyed_commits"] for element in document["elements"]}
        shown = block["unpriced"][:_TOP]
        lines += [
            "",
            f"Unpriced: {len(block['unpriced']):,} of {elements:,} elements have no measured build in this run. "
            f"Re-keyed most ({len(shown)} shown):",
        ]
        lines += [f"{rekeyed[name]:>8,} commits  {printable(name)}" for name in shown]
    if block["absent"]:
        more = len(block["absent"]) - _TOP
        named = ", ".join(printable(uid) for uid in block["absent"][:_TOP])
        lines += [
            "",
            f"Not in this checkout: {plural(len(block['absent']), 'element')} the run has tasks for: {named}"
            + (f", and {more:,} more (all in -f json)." if more > 0 else "."),
        ]
    return lines
