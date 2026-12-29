#!/usr/bin/env python3
"""UX-2692: the tests a push waits for, inside a budget of CI's own file-seconds.

    python tools/dev_push_tests.py --base "$(git merge-base HEAD origin/main)" --budget 600
    python tools/dev_push_tests.py --base origin/main --budget 600 --list

The diff's own test files and the census run whatever they cost. Then, until
the budget is spent, `REPEAT_REDS`, then `dev_touching`'s selection by aim per
second: a changed path that few test files name weighs more than one that many
name (`UX-4200`). What is left is named: the pull request runs every file whatever is selected
here. So a shared-harness path (`conftest.py`, the `Makefile`) selects the
tests that name it, then the suite's cheapest files, not the suite. Seconds
are `tests/ci_reference.json`'s; 600 is about five minutes on a four-core
container, which ran 1,200 in 9.3 min.
`test_a_push_waits_a_bounded_time_for_its_selection.py` holds it.
"""

import argparse
import collections
import os
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import dev_shard
import dev_touching

#: UX-4200: red on pull requests of two or more branches, at most 30 s on CI: `round-355/repeat_reds.py` lists them.
REPEAT_REDS = tuple(
    f"tests/unit/test_{name}.py"
    for name in (
        "a_generated_project_builds",
        "a_key_path_stays_where_it_is_copied",
        "a_reader_sees_labels_not_keys",
        "a_record_cites_reachable_commits",
        "a_run_is_priced",
        "a_run_row_carries_its_model_and_cost",
        "an_interrupt_in_any_stop_leaves_a_final_row_naming_a_row_that_exists",
        "the_capability_census_discriminates",
        "the_loop_stays_fast",
        "the_review_has_a_cadence",
    )
)


def _is_harness(path):
    return any(path == e or path.startswith(e) for e in dev_touching.EVERYTHING)


def _naming(paths):
    """The test files whose text names one of `paths`, by path or file name."""
    tokens = {token for path in paths for token in (path, pathlib.Path(path).name)}
    texts = ((name, (REPO / name).read_text(encoding="utf-8")) for name in dev_shard.test_files())
    return {name for name, text in texts if any(token in text for token in tokens)}


def seconds_of(files):
    costs = dev_shard.seconds()
    return {name: costs.get(name, dev_shard.DEFAULT_S) for name in files}


def _aims(reasons):
    """`{file: aim}`: a reason that chose N files gives each of them 1/N."""
    width = collections.Counter(reason for chosen in reasons.values() for reason in chosen)
    return {name: sum(1 / width[reason] for reason in chosen) for name, chosen in reasons.items()}


def within(changed, budget):
    """`(files to run, {file left out: seconds})`."""
    harness = [path for path in changed if _is_harness(path)]
    selected, why = dev_touching.select([path for path in changed if path not in harness])
    first = {name for name in selected if {"changed", "census"} & set(why[name])}
    reasons = {name: set(why[name]) for name in selected}
    for name in _naming(harness) if harness else ():
        reasons.setdefault(name, set()).add("harness")
    repeat = {name for name in REPEAT_REDS if (REPO / name).exists()}
    costs = seconds_of({*reasons, *repeat, *(dev_shard.test_files() if harness else ())})
    aims = _aims(reasons)
    kept, spent = set(first), sum(costs[name] for name in first)

    def turn(name):
        return name not in repeat, -aims.get(name, 0) / max(costs[name], 0.1), costs[name], name

    for name in sorted(set(costs) - first, key=turn):
        if spent + costs[name] > budget:
            continue
        kept.add(name)
        spent += costs[name]
    return sorted(kept), {name: cost for name, cost in costs.items() if name not in kept}


def left_line(left):
    if not left:
        return "nothing left to the pull request's suite"
    names = ", ".join(pathlib.Path(f).name for f in sorted(left, key=lambda f: -left[f])[:3])
    more = ", ..." if len(left) > 3 else ""
    return (
        f"left to the pull request's suite: {len(left)} file(s), {sum(left.values()):.0f}s of CI's time ({names}{more})"
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--base", required=True, help="diff against this ref")
    parser.add_argument("--budget", type=float, required=True, metavar="S", help="file-seconds on CI's clock")
    parser.add_argument("--list", action="store_true", help="print the files and exit")
    args = parser.parse_args(argv)
    kept, left = within(dev_touching.changed_files(args.base), args.budget)
    if args.list:
        print("\n".join(kept))
        return 0
    print(
        f"{len(kept)} test file(s), {sum(seconds_of(kept).values()):.0f}s of CI's time; {left_line(left)}", flush=True
    )
    command = [sys.executable, "-m", "pytest", *kept, "-q", "-n", "auto"]
    done = subprocess.run(command, cwd=REPO, env={**os.environ, "BGA_TIER_ANY": "1"}, capture_output=True, text=True)
    if done.returncode:  # red is the case a reader needs whole
        sys.stdout.write(done.stdout)
        sys.stderr.write(done.stderr)
    else:
        print(dev_touching.last_line(done.stdout))
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
