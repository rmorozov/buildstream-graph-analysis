#!/usr/bin/env python3
"""UX-3427, UX-3428, UX-3430: whose name each sandbox of a real capture gets when a record of it is missing.

A capture is `capture.tar.gz` of a `captures/fdsdk/*` branch, unpacked, its `bst-element-logs.tar.gz` unpacked in `logs/`.
Its report named every sandbox by its commands; that is the truth here. The raw trace is not kept, so a sandbox's length is
its log's `Running commands` line, cut at its element's logged end.

    PYTHONPATH=<checkout to read> python3 who_owns_it.py CAPTURE...
"""

import json
import os
import re
import sys
import tempfile

from tools import bst_native_build_tracer as tracer
from tools.bst_log_to_chrome_trace import PREFIX_RE, WrapperTraceConverter

RAN = re.compile(r"^\[(\d+):(\d+):(\d+)\] (?:SUCCESS|FAILURE)\s+.*: Running commands$")
KEY = re.compile(r"\]\[([0-9a-f]+)\]\[\s*build:([^\]]+)\] START")
STOPS = 60


def _id(row):
    return str(row["invocation_id"])


def load(capture):
    log = os.path.join(capture, "build.log")
    with open(os.path.join(capture, "native-report.json")) as handle:
        truth = json.load(handle)["invocation_correlation"]["resolved"]
    with open(os.path.join(capture, "invocations.jsonl")) as handle:
        rows = [json.loads(line) for line in handle]
    with open(log, errors="replace") as handle:
        keys = {found[2].strip(): found[1] for found in KEY.finditer(handle.read())}
    ran = {}
    for root, _dirs, names in os.walk(os.path.join(capture, "logs")):
        for name in (name for name in names if "-build." in name):
            path = os.path.join(root, name)
            with open(path, errors="replace") as handle:
                took = [int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) for m in map(RAN.match, handle) if m]
            for digest, seconds in zip(tracer.log_command_digests(path), took):
                ran[(name.partition("-")[0], digest)] = seconds
    spans = tracer.build_spans_from_wrapped_log(log)
    ends = {span["element"]: span["end"] for span in spans}
    lasted = {
        _id(row): max(
            0.0, min(ran[(keys[truth[_id(row)]], row["commands_digest"])], ends[truth[_id(row)]] - row["started_at"])
        )
        for row in rows
    }
    return log, rows, spans, tracer.element_command_digests(log, os.path.join(capture, "logs")), lasted, truth


def read(rows, spans, logs, lasted, truth):
    """`(named, named wrongly, elements that may own a nameless one, nameless ones whose owner is not among those)`."""
    named = tracer.correlate_invocations(rows, spans, lasted, logs.digests, logs.settled)["resolved"]
    may = {_id(row): tracer._could_be(row, spans, logs) for row in rows if _id(row) not in named}
    wrong = sum(truth[key] != element for key, element in named.items())
    return len(named), wrong, set().union(*may.values()), sum(truth[key] not in found for key, found in may.items())


def _bare(row):
    return {key: value for key, value in row.items() if key != "commands_digest"}


def _say(what, found, of):
    counts = sorted(len(may) for _named, _wrong, may, _lost in found)
    print(
        f"  {what}: named {sum(f[0] for f in found)} of {of * len(found)}, wrongly {sum(f[1] for f in found)}; "
        f"elements doubted: median {counts[len(counts) // 2]}, most {counts[-1]}; owner not doubted {sum(f[3] for f in found)}"
    )


def stopped(log, rows, spans, logs, lasted, truth):
    """The capture had its build been killed at each of `STOPS - 1` instants, with the shims' digests and without."""
    clock, at, lines = WrapperTraceConverter(), 0.0, []
    with open(log, errors="replace") as handle:
        for line in handle:
            stamp = PREFIX_RE.match(line.strip())
            at = (clock.parse_timestamp(stamp.group(1)) or at * 1e6) / 1e6 if stamp else at
            lines.append((at, line))
    first, last = min(span["start"] for span in spans), max(span["end"] for span in spans)
    sums = [[0, 0, 0], [0, 0, 0]]
    for step in range(1, STOPS):
        stop = first + (last - first) * step / STOPS
        with tempfile.NamedTemporaryFile("w", suffix=".log") as cut:
            cut.writelines(line for at, line in lines if at <= stop)
            cut.flush()
            seen = tracer.build_spans_from_wrapped_log(cut.name)
        began = {span["element"] for span in spans if span["start"] <= stop}
        open_now = {span["element"] for span in spans if span["start"] <= stop < span["end"]}
        some = [row for row in rows if row["started_at"] <= stop]
        blocks = {(row["commands_digest"], truth[_id(row)]) for row in some}
        said = {
            digest: [el for el in owners if el in began and (el not in open_now or (digest, el) in blocks)]
            for digest, owners in logs.digests.items()
        }
        ran = {element for _digest, element in blocks}
        then = logs._replace(
            digests={d: els for d, els in said.items() if els},
            settled=(logs.settled & began) - open_now,
            unended=open_now & ran,
            without=open_now - ran,
        )
        then = then.with_open(seen) if hasattr(then, "with_open") else then
        length = {_id(row): min(lasted[_id(row)], stop - row["started_at"]) for row in some}
        for total, given, by in (
            (sums[0], some, then),
            (sums[1], [_bare(row) for row in some], then._replace(digests={}, settled=set())),
        ):
            named, wrong, _may, _lost = read(given, seen, by, length, truth)
            total[:] = total[0] + len(some), total[1] + named, total[2] + wrong
    for what, (of, named, wrong) in zip(("its digests kept", "without digests"), sums):
        print(f"  killed at {STOPS - 1} instants, {what}: named {named} of {of}, wrongly {wrong}")


def main(captures):
    for capture in captures:
        log, rows, spans, logs, lasted, truth = load(capture)
        print(f"{os.path.basename(capture)}: {len(rows)} sandboxes of {len(set(truth.values()))} elements")
        _say("whole", [read(rows, spans, logs, lasted, truth)], len(rows))
        found = []
        for gone in sorted(set(truth.values())):
            left = {digest: [el for el in els if el != gone] for digest, els in logs.digests.items()}
            left = {digest: els for digest, els in left.items() if els}
            lost = logs._replace(digests=left, missing=logs.missing | {gone}, settled=logs.settled - {gone})
            found.append(read(rows, spans, lost, lasted, truth))
        _say("one element's log lost, each in turn", found, len(rows))
        one = [[_bare(row) if at == n else row for at, row in enumerate(rows)] for n in range(len(rows))]
        _say("one sandbox's digest lost, each in turn", [read(r, spans, logs, lasted, truth) for r in one], len(rows))
        none = logs._replace(digests={}, settled=set())
        _say("no digests", [read([_bare(row) for row in rows], spans, none, lasted, truth)], len(rows))
        stopped(log, rows, spans, logs, lasted, truth)


if __name__ == "__main__":
    main(sys.argv[1:])
