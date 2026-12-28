#!/usr/bin/env python3
"""UX-2690: which test files one of N runners runs, and their reports as one.

    python -m pytest tests -n auto --shard 2/4 --junitxml=junit.xml
    python3 tools/dev_shard.py --plan 4
    python3 tools/dev_shard.py --merge junit.xml --of 4 shard-*/junit.xml

The plan is a function of the tree's test files and `tests/ci_reference.json`:
the costliest file goes to the least-loaded shard, ties by name, so runners
that read one tree and one record hold disjoint shares whose union is every
file. Each shard's junit carries the plan's digest and its skips; `--merge`
writes one report only when shards 1..N are there under one digest, every
test file has a case in it and the summed skips pass the census. It exits 1
otherwise - a file no runner ran is a red, never a gap in a green.
`test_a_sharded_suite_runs_every_file_once.py` holds it.
"""

import argparse
import collections
import hashlib
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
REFERENCE = REPO / "tests" / "ci_reference.json"
DEFAULT_S = 1.0  # a file CI has not measured yet
PLAN, SHARD, SKIPS = "bga-shard-plan", "bga-shard", "bga-shard-skips"
TREE = "bga-tree"  # the git tree that a report's tests ran on (UX-4181)


def test_files(root=REPO):
    return sorted(p.relative_to(root).as_posix() for p in (root / "tests").rglob("test_*.py"))


def seconds(reference=REFERENCE):
    """`{file: seconds}` CI measured, empty when the record is absent."""
    try:
        return json.loads(reference.read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError):
        return {}


def plan(count, files=None, costs=None):
    """`{file: shard}`, shards 1..count, longest first onto the least loaded."""
    files = test_files() if files is None else files
    costs = seconds() if costs is None else costs
    load, out = [0.0] * count, {}
    for name in sorted(files, key=lambda f: (-costs.get(f, DEFAULT_S), f)):
        at = load.index(min(load))
        load[at] += costs.get(name, DEFAULT_S)
        out[name] = at + 1
    return out


def digest(planned):
    return hashlib.sha256(json.dumps(sorted(planned.items())).encode()).hexdigest()[:16]


def parse(text):
    """`K/N` as `(k, n)`; anything else is an error, never the whole suite."""
    match = re.fullmatch(r"(\d+)/(\d+)", text)
    if not match or not 1 <= int(match[1]) <= int(match[2]):
        raise ValueError(f"--shard wants K/N with 1 <= K <= N, not {text!r}")
    return int(match[1]), int(match[2])


def unreported(files, classnames):
    """The files with no case among junit `classname`s, each `tests.unit.test_x[.TestClass]`."""
    parts = {tuple(name.split(".")[:end]) for name in classnames for end in range(1, name.count(".") + 2)}
    return [name for name in files if pathlib.PurePosixPath(name).with_suffix("").parts not in parts]


def merge(reports, count, files):
    """The one report's bytes, its case count, its skips by reason, and what is wrong with the set of reports."""
    import xml.etree.ElementTree as ElementTree

    import defusedxml.ElementTree as ET  # here, so conftest imports this module without the dev extra

    root, seen, digests, wrong = ElementTree.Element("testsuites"), [], set(), []
    skips = collections.Counter()
    for path in reports:
        document = ET.parse(path)
        found = {p.get("name"): p.get("value") for p in document.iter("property")}
        seen.append(found.get(SHARD))
        digests.add(found.get(PLAN))
        skips.update(json.loads(found.get(SKIPS) or "{}"))
        if SKIPS not in found:
            wrong.append(f"{path} carries no skip census")
        root.extend(document.iter("testsuite"))
    wanted = [f"{k}/{count}" for k in range(1, count + 1)]
    if sorted(map(str, seen)) != sorted(wanted):
        wrong.append(f"wanted shards {wanted}, got {sorted(map(str, seen))}")
    if len(digests) != 1 or None in digests:
        wrong.append(f"the shards ran different plans: {sorted(map(str, digests))}")
    cases = list(root.iter("testcase"))
    wrong += [f"{name} has no case in any shard" for name in unreported(files, {c.get("classname", "") for c in cases})]
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True), len(cases), skips, wrong


def census(skips):
    """What `tests/conftest.py`'s skip census says of the whole suite's skips."""
    sys.path[:0] = [str(REPO), str(REPO / "tests")]
    import conftest  # here, because conftest imports this module

    return conftest.census_complaints(skips)


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--plan", type=int, metavar="N", help="print each shard's files and seconds")
    parser.add_argument("--merge", metavar="OUT", help="write the shards' reports as one")
    parser.add_argument("--of", type=int, metavar="N", help="with --merge, how many shards there are")
    parser.add_argument("reports", nargs="*")
    args = parser.parse_args(argv)
    if args.plan:
        planned, costs = plan(args.plan), seconds()
        for shard in range(1, args.plan + 1):
            mine = [f for f, at in planned.items() if at == shard]
            print(f"{shard}/{args.plan}: {len(mine)} files, {sum(costs.get(f, DEFAULT_S) for f in mine):.0f}s")
        print(f"plan {digest(planned)}")
        return 0
    if not args.merge or not args.of:
        parser.error("--plan N, or --merge OUT --of N REPORT...")
    text, cases, skips, wrong = merge(args.reports, args.of, test_files())
    wrong += census(skips)
    for line in wrong:
        print(f"dev_shard: {line}", file=sys.stderr)
    if wrong:
        return 1
    pathlib.Path(args.merge).write_bytes(text)
    print(f"dev_shard: {len(args.reports)} shards, {cases} cases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
