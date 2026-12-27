#!/usr/bin/env python3
"""UX-703: `mutmut` over the modules a diff touched, weekly.

`falsify` mutates one guard by hand. This asks the reverse question of
the whole tree in one CI run: which touched module changes with no
guard going red. Not a score - a survivor is a filing, and the run
never blocks (`quality.yml`'s weekly schedule).

Per touched module (`bga/`, `tools/`, `.py`, not a test): the tests
`dev_touching.naming(*dev_touching.select([module]))` names, `mutmut`
run against just that module with those tests, survivors appended as a
ledger row. A guard red in the unmutated copy is left out and counted
(`UX-3380`), and a mutant never run is unread, not a survivor.

`--budget` is the run's own limit, shared out over the modules, the
longest unread first (`UX-3140`); `--merge` writes one section from
the shards and names every module none of them ran.

A module too large for one run is read a part at a time (`UX-3381`):
its row says which lines, and the next run starts after them.

`mutmut` needs a full working copy under `mutants/` to import anything
real - a guard reads paths relative to its own file's parents, so a
copy missing a directory a guard reads fails for a reason that is not
the mutation. `source_paths` below is therefore the whole tree, with
`only_mutate` narrowing what actually gets mutated to the one module.
"""

import argparse
import ast
import contextlib
import datetime
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import dev_mutation_baseline
import dev_touching as dt
import process_tree

LEDGER = REPO / "docs" / "audits" / "mutation.md"
PYPROJECT = REPO / "pyproject.toml"
MUTANTS_DIR = REPO / "mutants"
CACHE = REPO / ".mutmut-cache"

# Everything a copied test run might read via a REPO-relative path -
# `parents[N]` computed from a file now one directory deeper. Cheap:
# the whole tree is 26 MB (`du -sh --exclude=.git .`, this container).
SOURCE_PATHS = (".claude", ".github", "bga", "docs", "examples", "tests", "tools")

_RESULT_RE = re.compile(r"^\s*(\S+): (\S.*\S|\S)\s*$")
#: A mutant `mutmut` calls "killed" is the only status a guard is known
#: to have caught. `timeout` is deliberately *not* included: a browser
#: guard's timeout margin is wide and machine-dependent (`UX-551`), so
#: a slow run's timeout is noise, not a catch - filing it costs
#: nothing, since a survivor is a filing, never a failure.
_CAUGHT = {"killed"}
#: Verdicts that say the mutant never ran to an end: neither caught nor a survivor (`UX-3380`).
_UNREAD = {"not checked", "check was interrupted by user"}
#: What both runs before the mutants take beside the guards. The second only collects: it would run the guards again,
#: 4.7 min for the 51 of `bga/correlate.py`.
_BASELINE = ("--maxfail=0", "--continue-on-collection-errors", "--bga-baseline")
#: The share of a module's time its guards get before the first mutant, and the longest one test may take there.
GUARDS_SHARE = 1 / 3
TEST_S = 60
_ENDED = "out of its"
#: How long `mutmut` has to stop its workers once its time is up.
GRACE_S = 30
#: How often the run's processes are measured: a mutant that loops took 1 GB a second.
LOOK_S = 0.25
#: A module is started with this much left or not at all: its guards all run once before the first mutant.
FLOOR_S = 1200
#: What a run may mutate, in bytes of source times the bytes of the function each is in: `mutmut` writes a whole
#: function for each of its mutants. This much is about 1,100 mutants in a 4 MB file; `bga/findings.py` whole is 732.
PART_WEIGHT = 100_000_000
_NO_GUARD_REACHES = "could not find any test case for any mutant"


def touched_modules(since):
    """`.py` files under `bga/` or `tools/` the diff touched, not a test."""
    changed = dt.changed_files(base=since)
    return sorted(
        p
        for p in changed
        if p.endswith(".py")
        and p.split("/")[0] in ("bga", "tools")
        and not pathlib.Path(p).name.startswith("test_")
        and (REPO / p).exists()
    )


def _verdict_lines(results_text):
    """Yield `(mutant_id, verdict)` for every line `mutmut results` prints."""
    for line in results_text.splitlines():
        match = _RESULT_RE.match(line)
        if match:
            yield match.group(1), match.group(2)


def classify(results_text):
    """`mutmut results --all true`'s text -> counts by verdict.

    `_CAUGHT` and `_UNREAD` decide the three totals, `"caught"`,
    `"unread"` and `"survivors"`, beside each raw verdict's own count
    (`killed`, `survived`, `timeout`, `no tests`, ...). `"no tests"`
    and every other verdict in neither set is a survivor.
    """
    counts = {}
    for _, verdict in _verdict_lines(results_text):
        counts[verdict] = counts.get(verdict, 0) + 1
    total = sum(counts.values())
    counts["caught"] = sum(n for verdict, n in counts.items() if verdict in _CAUGHT)
    counts["unread"] = sum(n for verdict, n in counts.items() if verdict in _UNREAD)
    counts["survivors"] = total - counts["caught"] - counts["unread"]
    return counts


def guards_for(module):
    """The tests naming `module` - the census floor excluded (`UX-645`).

    The census runs the same 11 files under every module; a mutant of
    one module tells nothing about whether those files would catch it
    versus any other module, so they are not "the guard that should
    have caught it" for this one.
    """
    selected, why = dt.select([module])
    return dt.naming(selected, why)


def _quickest_first(guards):
    """`guards` by the seconds CI measured each at, so a run out of time has run the most of them."""
    path = REPO / "tests" / "ci_reference.json"
    seconds = json.loads(path.read_text(encoding="utf-8"))["files"] if path.exists() else {}
    return sorted(guards, key=lambda guard: (seconds.get(guard, 0), guard))


def _root_files():
    """The tracked files of the tree's own root: a guard reads the `Makefile` as it is imported."""
    listed = _run([shutil.which("git") or "git", "ls-files"]).stdout.splitlines()
    return [name for name in listed if "/" not in name and name != PYPROJECT.name]  # `mutmut` copies that one itself


def _mutmut_config(module, guards, workers, seconds=None):
    clock = [] if seconds is None else [f"--bga-seconds={seconds * GUARDS_SHARE:g}"]
    baseline = json.dumps(["-n", str(workers), f"--timeout={TEST_S}", *clock, *_BASELINE])
    return (
        "\n\n[tool.mutmut]\n"
        f"source_paths = {json.dumps(list(SOURCE_PATHS))}\n"
        f"only_mutate = {json.dumps([module])}\n"
        f"pytest_add_cli_args_test_selection = {json.dumps(_quickest_first(guards))}\n"
        f"pytest_add_cli_args = {json.dumps(['-p', 'tools.dev_mutation_baseline'])}\n"
        f"pytest_add_cli_args_stats_run = {baseline}\n"
        f"pytest_add_cli_args_clean_run = {json.dumps(['--collect-only', *_BASELINE])}\n"
        "use_git_change_detection = false\n"
        f"also_copy = {json.dumps(_root_files())}\n"
    )


def _clean():
    shutil.rmtree(MUTANTS_DIR, ignore_errors=True)
    CACHE.unlink(missing_ok=True)


def _memory_each(workers):
    """The bytes one process of a run may hold: all workers at it leave half of this machine to the rest."""
    return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // (2 * workers)


def part_of(source, start=1):
    """`(first, last, of)`: the lines from `start` on that weigh `PART_WEIGHT`, or None when all of `source` does not."""
    sizes = [len(line.encode()) for line in source.splitlines(keepends=True)]
    each = [0] * len(sizes)  # a line's own weight; one in no function is never mutated
    bodies = [ast.parse(source).body]
    while bodies:
        for node in bodies.pop():
            if isinstance(node, ast.ClassDef):
                bodies.append(node.body)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                lines = range(node.lineno - 1, node.end_lineno or node.lineno)
                whole = sum(sizes[n] for n in lines)
                for n in lines:
                    each[n] = sizes[n] * whole
    if sum(each) <= PART_WEIGHT:
        return None
    first = start if start <= len(each) and sum(each[start - 1 :]) else 1
    last, weight = first, each[first - 1]
    while last < len(each) and weight + each[last] <= PART_WEIGHT:
        weight += each[last]
        last += 1
    return first, last, len(each)


def _run(argv, **kw):
    return subprocess.run(argv, cwd=REPO, text=True, capture_output=True, **kw)


def _end_the_grown(rows, members, limit):
    """End each process of the run that holds more than `limit` bytes, and say which: a mutant's loop, or what it started."""
    for member in members(rows):
        with contextlib.suppress(OSError, IndexError):
            held = int(pathlib.Path(f"/proc/{member[0]}/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
            if held > limit:
                said = b" ".join(process_tree.words(member[0])).decode("utf-8", "replace")
                if process_tree.send(member, signal.SIGKILL):
                    print(f"ended at {held >> 20} MB of {limit >> 20}: {said[:160]}", file=sys.stderr, flush=True)


def _mutate(argv, seconds, memory=None):
    """`mutmut run`'s output, ended after `seconds`; what it measured by then is on disk under `mutants/`.

    A process of it past `memory` bytes is ended alone, and the run goes on (`UX-4100`). By its size, not by a limit of its
    own: a browser maps more than any that would hold a mutant.
    """
    me, rows = os.getpid(), process_tree.scan()
    before = process_tree.living(rows, process_tree.below(rows, me))
    adopter = process_tree.adopt_orphans(True)  # what a guard leaves behind stays below this process

    def members(rows):
        return process_tree.living(rows, process_tree.below(rows, me, before), before)

    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as said:
        # A file, not a pipe: a process a guard left behind would hold a pipe open past the end.
        proc = process_tree.started(
            subprocess.Popen, argv, cwd=REPO, stdout=said, stderr=subprocess.STDOUT, start_new_session=True
        )
        ended, end = "", time.monotonic() + (float("inf") if seconds is None else seconds)
        try:
            while proc.poll() is None and time.monotonic() < end:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(timeout=max(0, min(LOOK_S, end - time.monotonic())))
                if memory:
                    _end_the_grown(process_tree.scan(), members, memory)
                process_tree.reap(before)
            if proc.poll() is None:
                ended = f"\n{_ENDED} {(seconds or 0) / 60:.0f} min\n"
                proc.send_signal(signal.SIGINT)  # `mutmut` stops its own workers on it
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(timeout=GRACE_S)
        finally:
            process_tree.kill(members)
            proc.wait()
            process_tree.reap(before)
            process_tree.adopt_orphans(adopter)
        said.seek(0)
        return said.read() + ended


def _measured(said, results, late):
    """What `mutmut run` said and `mutmut results` lists, as `run_module`'s counts.

    With tests in `late`, "no guard calls this" is not known, so such a mutant is unread.
    """
    status = dict(sorted(_verdict_lines(results)))
    if _NO_GUARD_REACHES in said:
        status = dict.fromkeys(status, "no tests")
    if late:
        status = {m: "not checked" if verdict == "no tests" else verdict for m, verdict in status.items()}
    counts = classify("\n".join(f"{mutant}: {verdict}" for mutant, verdict in status.items()))
    why = ""
    if counts["unread"] or not status:
        why = next((line.strip() for line in reversed(said.splitlines()) if line.strip()), "mutmut said nothing")
        if late and not why.startswith(_ENDED):
            why = f"{len(late)} of its tests not reached"
    return {
        "total": len(status),
        "read": len(status) - counts["unread"],
        "survivors": [(mutant, verdict) for mutant, verdict in status.items() if verdict not in _CAUGHT | _UNREAD],
        "counts": counts,
        "why": why,
    }


def run_module(module, max_children, seconds=None, start=1):
    """One module's mutation run: `{module, guards, total, read, survivors, counts, red, late, why, part}`.

    `part`: `part_of`'s lines from `start`, where the module is too large to be read whole.
    `survivors`: `(mutant, status)` for every mutant that ran and no
    guard is known to have killed. When no guard calls the module at
    all `mutmut` stops early with no verdict, and each mutant is then
    a survivor with `no tests`. `red`: the tests left out
    because the unmutated copy fails them, `late` the ones it had no
    time for. `why`: `mutmut`'s last line
    when it left a mutant unread.
    """
    guards = guards_for(module)
    run = {
        "module": module,
        "guards": guards,
        "total": 0,
        "read": 0,
        "survivors": [],
        "counts": {},
        "red": [],
        "late": [],
        "why": "",
        "part": None,
    }
    if not guards:
        return run
    run["part"] = part = part_of((REPO / module).read_text(encoding="utf-8"), start)
    mutmut = ["tools/dev_mutation_run.py", module, f"{part[0]}-{part[1]}"] if part else ["-m", "mutmut"]

    original = PYPROJECT.read_text(encoding="utf-8")
    PYPROJECT.write_text(original + _mutmut_config(module, guards, max_children, seconds), encoding="utf-8")
    _clean()
    try:
        argv = [sys.executable, *mutmut, "run", "--max-children", str(max_children)]
        said = _mutate(argv, seconds, _memory_each(max_children))
        results = _run([sys.executable, "-m", "mutmut", "results", "--all", "true"]).stdout
        for key, name in (("red", dev_mutation_baseline.RED), ("late", dev_mutation_baseline.LATE)):
            kept = MUTANTS_DIR / name
            run[key] = kept.read_text(encoding="utf-8").splitlines() if kept.exists() else []
    finally:
        PYPROJECT.write_text(original, encoding="utf-8")
        _clean()

    return {**run, **_measured(said, results, run["late"])}


_FUNC_RE = re.compile(r"^(.*)__mutmut_\d+$")


def _function(mutant):
    """A mutant's function, `__mutmut_N` stripped - the grouping key.

    One row per mutant would repeat the same finding once per mutation
    site inside an untested function (37, for one `main()` here); the
    fact worth filing is "this function", not which of its N sites.
    """
    match = _FUNC_RE.match(mutant)
    return match.group(1) if match else mutant


#: Guards a row spells out; a module named by 200 repeated them in each of its rows, 35 MB by 2026-12-13.
NAMED = 5


def render_reading(run):
    """The module's own row: how much of it was read, so a survivor count has its denominator."""
    counts = run.get("counts", {})
    why = f" ({run['why'][:120]})".replace("|", "/") if run.get("why") else ""
    part = "lines {}-{} of {}: ".format(*run["part"]) if run.get("part") else ""
    return (
        f"| `{run['module']}` | {part}{run.get('read', 0)} of {run.get('total', 0)}{why} | {counts.get('caught', 0)} "
        f"| {len(run['survivors'])} | {len(run['guards'])} | {len(run.get('red', []))} | {len(run.get('late', []))} |\n"
    )


def render_row(run):
    if not run["guards"]:
        return f"| `{run['module']}` | - | no test names this module (`test-touching` finding) |\n"
    if not run["survivors"]:
        return ""
    guards = run["guards"]
    guard_list = ", ".join(f"`{g}`" for g in guards[:NAMED])
    if len(guards) > NAMED:
        guard_list += f" and {len(guards) - NAMED} more"
    grouped = {}
    for mutant, status in run["survivors"]:
        key = (_function(mutant), status)
        grouped.setdefault(key, []).append(mutant)
    rows = ""
    for (func, status), mutants in sorted(grouped.items()):
        example = mutants[0]
        count = f" x{len(mutants)}" if len(mutants) > 1 else ""
        rows += f"| `{run['module']}` | `{func}` ({status}{count}, e.g. `{example}`) | {guard_list} |\n"
    return rows


_SECTION_RE = re.compile(r"^## (\d{4}-\d{2}-\d{2})$")
_MODULE_ROW_RE = re.compile(r"^\| `([\w/]+\.py)` \| (?:lines \d+-(\d+) of (\d+)|(\d+) of|`[^`]+` \((?!not checked))")
_LEFT = "Left for the next run: "


def last_run(ledger):
    """`{module: date}` of each module's newest row; a section before `UX-3380` counts only the mutants it ran."""
    dates, date = {}, ""
    for line in ledger.splitlines():
        if section := _SECTION_RE.match(line):
            date = section.group(1)
        elif row := _MODULE_ROW_RE.match(line):
            dates[row.group(1)] = date
    return dates


def newest_parts(ledger):
    """`{module: (last, of)}` of each module whose newest reading is of a part."""
    parts = {}
    for row in filter(None, map(_MODULE_ROW_RE.match, ledger.splitlines())):
        module, last, of, whole = row.groups()
        if last:
            parts[module] = int(last), int(of)
        elif whole:
            parts.pop(module, None)
    return parts


def next_lines(ledger):
    """`{module: line}`: the one after the part its newest row names. Lines move in a week, by less than a part."""
    return {module: last + 1 for module, (last, _of) in newest_parts(ledger).items()}


def left_over(ledger):
    """The modules the newest section says it left."""
    lines = [line for line in ledger.rsplit("\n## ", 1)[-1].splitlines() if line.startswith(_LEFT)]
    return re.findall(r"`([^`]+)`", lines[-1]) if lines else []


def plan(touched, ledger):
    """The touched modules, what the last run left and what is read in part, the longest unread first."""
    dates = last_run(ledger)
    begun = [module for module, (last, of) in newest_parts(ledger).items() if last < of]
    known = set(touched) | {module for module in [*left_over(ledger), *begun] if (REPO / module).exists()}
    return sorted(known, key=lambda module: (dates.get(module, ""), module))


def run_all(modules, max_children, budget_s=None, save=lambda runs: None, starts=()):
    """Each module's run, until the budget is spent; every module gets an even share of what is left."""
    end = time.monotonic() + (budget_s or 0)
    runs = []
    for position, module in enumerate(modules):
        seconds = None
        if budget_s is not None:
            remaining = end - time.monotonic()
            if remaining < min(FLOOR_S, budget_s / 2):
                break
            seconds = min(remaining, max(FLOOR_S, remaining / (len(modules) - position)))
        runs.append(run_module(module, max_children, seconds, dict(starts).get(module, 1)))
        print(render_reading(runs[-1]), end="", flush=True)
        save(runs)
    return runs


def merge(paths):
    """`(runs, left)` over the shards' files; a shard killed mid-way still names what it had planned."""
    planned, runs = [], []
    for path in paths:
        shard = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        planned += [module for module in shard["planned"] if module not in planned]
        runs += shard["runs"]
    done = {run["module"] for run in runs}
    return sorted(runs, key=lambda run: run["module"]), [module for module in planned if module not in done]


def write_ledger(date, runs, dry_run=False, left=()):
    total_survivors = sum(len(r["survivors"]) for r in runs)
    read = sum(1 for r in runs if r.get("read"))
    body = f"\n## {date}\n\n"
    body += "| module | mutants read | killed | survivors | guard files | tests red unmutated, left out | tests not reached |\n"
    body += "|---|---|---|---|---|---|---|\n"
    body += "".join(render_reading(r) for r in runs) + "\n"
    body += "| module | mutant | the guard that should have caught it |\n"
    body += "|---|---|---|\n"
    rows = "".join(render_row(r) for r in runs)
    if not rows:
        rows = "| - | - | no mutant that ran survived |\n"
    body += rows
    body += f"\n{total_survivors} survivor(s) over {read} module(s) read, of {len(runs)} run.\n"
    if left:
        body += f"\n{_LEFT}{', '.join(f'`{module}`' for module in left)} ({len(left)} module(s), out of time).\n"
    if dry_run:
        print(body)
        return
    if not LEDGER.exists():
        LEDGER.write_text(
            "# UX-703: the weekly mutation ledger\n\n"
            "One section per run. A survivor is a filing, not a "
            "failure - see the task file for the loop that produces "
            "this.\n",
            encoding="utf-8",
        )
    with LEDGER.open("a", encoding="utf-8") as fh:
        fh.write(body)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", default=None, help="diff base (default: 7 days ago on HEAD)")
    parser.add_argument(
        "--module",
        action="append",
        default=None,
        help="mutate this module instead of computing the touched set (repeatable)",
    )
    parser.add_argument("--budget", type=float, default=None, help="minutes this run may take (default: no limit)")
    parser.add_argument("--shard", default="1/1", metavar="I/N", help="take every Nth module, from the Ith")
    parser.add_argument("--out", type=pathlib.Path, default=None, help="keep the plan and each finished run here")
    parser.add_argument("--merge", nargs="+", default=None, metavar="FILE", help="the shards' files: run nothing")
    parser.add_argument("--max-children", type=int, default=os.cpu_count() or 2)
    parser.add_argument(
        "--dry-run", action="store_true", help="print the touched modules and their guards, run nothing"
    )
    parser.add_argument("--write", action="store_true", help="append the ledger section to docs/audits/mutation.md")
    parser.add_argument("--date", default=None, help="the ledger section's heading (default: today, UTC)")
    args = parser.parse_args(argv)

    date = args.date or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    if args.merge:
        runs, left = merge(args.merge)
        write_ledger(date, runs, dry_run=not args.write, left=left)
        return 0

    ledger = LEDGER.read_text(encoding="utf-8") if LEDGER.exists() else ""
    if args.module:
        modules = args.module
    else:
        since = args.since
        if since is None:
            found = _run(["git", "rev-list", "-1", "--before=7 days ago", "HEAD"])
            since = found.stdout.strip() or None
        modules = plan(touched_modules(since) if since else [], ledger)
    index, count = (int(part) for part in args.shard.split("/"))
    planned, modules = modules, modules[index - 1 :: count]

    def save(runs):
        if args.out:
            args.out.write_text(json.dumps({"planned": planned, "runs": runs}), encoding="utf-8")

    save([])
    if not modules:
        print("no touched module in range; nothing to mutate", file=sys.stderr)
        return 0

    if args.dry_run and not args.write:
        for module in modules:
            guards = guards_for(module)
            print(f"{module}\n    <- {guards or '(no guard names it)'}")
        return 0

    budget = None if args.budget is None else args.budget * 60
    runs = run_all(modules, args.max_children, budget, save, next_lines(ledger))
    if not args.out:
        done = {run["module"] for run in runs}
        write_ledger(date, runs, dry_run=not args.write, left=[module for module in modules if module not in done])
    return 0


if __name__ == "__main__":
    sys.exit(main())
