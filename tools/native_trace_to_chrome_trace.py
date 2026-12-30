#!/usr/bin/env python3
"""UX-24: Chrome Trace Event JSON export for Plane 2 (`UX-11`'s native-
build-system tracer, `tools/bst_native_build_tracer.py`), standalone or
combined with Plane 1's own real, already-existing export
(`tools/bst_log_to_chrome_trace.py`) for the *same* real captured run.

Mirrors `tools/chrome_trace_to_bga_trace.py`'s own naming convention - a
second, separate converter, not folded into the tracer itself, matching
this repo's established "small single-purpose tools" discipline. Never
changes `tools/bst_log_to_chrome_trace.py`'s own real output shape - the
user's own established `perfetto.dev` workflow for Plane 1 alone must
keep working exactly as before (see docs/spec/ingestion-pipeline.md).

Output shape: a bare JSON array of trace events (Chrome Trace's own
"JSON Array Format"), matching `bst_log_to_chrome_trace.py`'s own real,
already-in-use `get_json()` output exactly (confirmed by reading it
directly - `json.dumps(meta_events + self.trace_events)`, not
`{"traceEvents": [...]}`) - the least surprising choice for a user who
already knows Plane 1's own file shape, and what "combined" mode's own
end-to-end test caught as a real, confirmed bug in an earlier draft that
assumed the object-wrapped shape instead.

Two real, independent modes:

- **standalone**: converts a Plane 2 raw trace log alone into a real
  Chrome Trace JSON. Each distinct real element gets its own synthetic
  Chrome Trace `pid` (a "process" swimlane in perfetto.dev), and each
  real traced OS process gets its own `tid` (a "thread" row) within its
  element's own swimlane - genuinely more granular than Plane 1's own
  per-element/per-task rows, since every real compiler-driver internal
  (`cc1plus`/`as`/`ld`/`collect2`, not just the outer `cmake`/`make`
  wrappers) gets its own row.
- **combined**: merges Plane 1's own real, already-generated Chrome
  Trace events with a Plane 2 element-tagged raw trace for the *same*
  real run into one file - expanding any cmake element's own Plane 1 row
  in perfetto.dev reveals its own real Plane 2 sub-process tree nested
  underneath. The real design risk this mode has to solve: Plane 1's own
  timestamps are wall-clock-anchored (`bst_log_to_chrome_trace.py`'s own
  `_resolve_start_time_us`), Plane 2's are `CLOCK_MONOTONIC`-anchored
  (an arbitrary epoch - see `hook.c`'s own header) - `compute_clock_offset_us`
  computes one real, single global additive offset from exactly one real
  anchor point (a chosen element's own Plane 1 build-task B event vs.
  that same element's own earliest Plane 2 traced process), then
  applies it uniformly to every Plane 2 timestamp. This is sound because
  `CLOCK_MONOTONIC` is the *same* underlying kernel clock for every
  process on the system regardless of which element's sandbox it's in
  (confirmed real, `UX-11`'s own doc) - one anchor point is enough,
  computing a separate offset per element would be both unnecessary and
  a real risk of introducing *inconsistent* offsets that would break the
  "one shared timeline" property this whole mode exists to provide.

  The anchor itself is the element's own outer `bst-builder` B event for
  its **build** task (`args.element == anchor_element` and
  `args.action == "build"`) - not, as an earlier draft of this design
  assumed, a distinct "Running commands" event, and not merely the first
  B event carrying the element's name: there is one per element per
  *action*, so an element whose sources are not already cached has a
  `fetch` event before its `build` one (`UX-84`). Confirmed by
  running the real end-to-end capture and inspecting Plane 1's own real
  output directly: `bst_log_to_chrome_trace.py`'s `handle_bst_event`
  treats every nested sub-phase (Staging sources, Running commands,
  Caching artifact, ...) sharing the same `hash`+`action` as depth-
  tracking on the *same already-open* span, never a separate trace
  event of its own - so there is exactly one real B event per element
  per action to anchor on, not one per phase.
"""

HELP = """Chrome Trace Event JSON for Plane 2, standalone or combined with Plane 1.

`standalone` renders one Plane 2 capture; `combined` merges it onto Plane
1's own export for the same run, aligning the two on a named element so
the process lanes sit under the element that produced them.

Open the result with Perfetto (https://ui.perfetto.dev) or
chrome://tracing.
"""
import argparse
import json
import os
import sys
from typing import Optional

from bga.run_store import CHROME_TRACE_MEMBER, RAW_LOG_NAME, as_typed, refuse_unresolved

# UX-1385: the positionals `@last`/`@prev` name, and which file of that snapshot each takes.
SNAPSHOT_ARGUMENTS = {"raw_log": RAW_LOG_NAME, "plane1_json": CHROME_TRACE_MEMBER}

PLANE2_CAT = "native-process"


def assign_element_pids(elements: list[str], start_pid: int = 2) -> dict[str, int]:
    """A stable synthetic Chrome Trace `pid` per real element, sorted
    for determinism (I11) - never `pid: 1`, reserved for Plane 1's own
    real "the BuildStream invocation" sentinel (`bst_log_to_chrome_trace.py`),
    so a combined-mode trace never collides the two planes' own process
    rows."""
    return {element: start_pid + i for i, element in enumerate(sorted(set(elements)))}


def _process_name_events(element_pids: dict[str, int]) -> list[dict]:
    return [
        {"name": "process_name", "ph": "M", "pid": pid, "args": {"name": f"native: {element}"}}
        for element, pid in element_pids.items()
    ]


def _plane2_trace_events(records: list[dict], element_pids: dict[str, int], ts_offset_us: float) -> list[dict]:
    """Real Chrome Trace events for Plane 2's own traced processes -
    complete (`X`) events for matched (start+end known) records, instant
    (`i`) events for open (no observed exit) ones (an honest choice: a
    zero-width bar could be misread as "instantaneous", this tool never
    fabricates an end time Plane 2 itself doesn't have)."""
    events = []
    for r in records:
        pid = element_pids.get(r["element"], element_pids.get("unknown", 1))
        name = r["cmd"][:120] + ("..." if len(r["cmd"]) > 120 else "")
        start_us = r["start_ts"] * 1e6 + ts_offset_us
        if r["open"]:
            events.append(
                {
                    "name": f"{name} (no observed exit)",
                    "cat": PLANE2_CAT,
                    "ph": "i",
                    "ts": start_us,
                    "pid": pid,
                    "tid": r["pid"],
                    "s": "t",
                    "args": {"element": r["element"], "real_pid": r["pid"]},
                }
            )
        else:
            events.append(
                {
                    "name": name,
                    "cat": PLANE2_CAT,
                    "ph": "X",
                    "ts": start_us,
                    "dur": r["duration_s"] * 1e6,
                    "pid": pid,
                    "tid": r["pid"],
                    "args": {"element": r["element"], "real_pid": r["pid"]},
                }
            )
    return events


def build_standalone_chrome_trace(records: list[dict]) -> list[dict]:
    """Real Plane 2 records (as returned by `bst_native_build_tracer.pair_events`)
    alone, converted into a real, self-contained Chrome Trace event list.
    Timestamps are normalized so the trace starts near `ts=0` (Plane 2's
    own `CLOCK_MONOTONIC` epoch is arbitrary and meaningless on its own -
    only relative offsets are real)."""
    if not records:
        return []
    element_pids = assign_element_pids([r["element"] for r in records])
    min_start = min(r["start_ts"] for r in records)
    offset_us = -min_start * 1e6
    return _process_name_events(element_pids) + _plane2_trace_events(records, element_pids, offset_us)


def compute_clock_offset_us(
    plane1_trace_events: list[dict], plane2_records: list[dict], anchor_element: str, firsts=None
) -> float:
    """The one real, global additive offset (microseconds) to convert
    every Plane 2 `CLOCK_MONOTONIC`-seconds timestamp into Plane 1's own
    real wall-clock-microseconds coordinate system - computed from
    exactly one real anchor point: the wall-clock start of
    `anchor_element`'s own Plane 1 **build** task, against that same
    element's earliest Plane 2 traced process (real monotonic start).
    Raises ValueError if either side has no real data for
    `anchor_element` - never silently guesses an offset of 0.

    `UX-84`: this used to take the *first* `bst-builder` B event for the
    element and documented that as "the only real per-element B event
    Plane 1 ever emits". That is false. Plane 1 emits one per *task*, and
    an element whose sources are not already cached gets a `fetch` task
    as well as a `build` one - which is every element on a cold cache, so
    the claim held only because every capture that checked it happened to
    run warm. A fresh CI runner produced two immediately:

        action=fetch  name=core.bst [.../9c77a3d5-fetch.<date>.log]
        action=build  name=core.bst [.../9c77a3d5-build.<date>.log]

    Anchoring on the fetch task is wrong by the whole fetch duration, and
    it is wrong in the direction that matters: Plane 2 only exists inside
    the *build* sandbox, so every traced process would be placed that far
    early on the shared timeline. On `examples/05` the error is 0 - its
    sources are `kind: local` and fetch is instantaneous - but on a
    project with real network sources a fetch is minutes.

    Falls back to the first B event when the element has no `build` task
    at all, rather than raising: an anchor from the only task there is
    beats refusing to correlate.

    `firsts` (UX-3770, `FirstStarts`) dates the first process by its start, for a START line written late.
    """

    def _anchor_ts(action: Optional[str]) -> Optional[int]:
        for ev in plane1_trace_events:
            if ev.get("ph") != "B" or ev.get("cat") != "bst-builder":
                continue
            args = ev.get("args", {})
            if args.get("element") != anchor_element:
                continue
            if action is not None and args.get("action") != action:
                continue
            return ev["ts"]
        return None

    plane1_ts_us = _anchor_ts("build")
    if plane1_ts_us is None:
        plane1_ts_us = _anchor_ts(None)
    if plane1_ts_us is None:
        raise ValueError(f"no Plane 1 'bst-builder' B event found for element {anchor_element!r}")

    plane2_starts = [r["start_ts"] for r in plane2_records if r["element"] == anchor_element]
    if not plane2_starts:
        raise ValueError(f"no Plane 2 traced process found for element {anchor_element!r}")
    plane2_earliest_s = min(plane2_starts)
    if firsts is not None:
        plane2_earliest_s = firsts.of(anchor_element, plane2_earliest_s)

    return plane1_ts_us - (plane2_earliest_s * 1e6)


def build_combined_chrome_trace(
    plane1_trace_events: list[dict],
    plane2_records: list[dict],
    anchor_element: str,
    firsts=None,
) -> list[dict]:
    """Merges Plane 1's own real trace events (unmodified - its own
    `pid: 1`/per-task `tid` convention is untouched) with Plane 2's own
    real per-process events, correlated onto one shared timeline via
    `compute_clock_offset_us`. `plane1_trace_events` is the real, bare
    event list `bst_log_to_chrome_trace.py`'s own `get_json()` produces
    (already parsed from its own real output file). Plane 2 elements get
    synthetic `pid`s starting at 2 (`assign_element_pids`' own default),
    never colliding with Plane 1's `pid: 1`."""
    offset_us = compute_clock_offset_us(plane1_trace_events, plane2_records, anchor_element, firsts)
    element_pids = assign_element_pids([r["element"] for r in plane2_records])
    return (
        list(plane1_trace_events)
        + _process_name_events(element_pids)
        + _plane2_trace_events(plane2_records, element_pids, offset_us)
    )


def main(argv=None, quiet=False, names=None) -> int:
    """Convert or merge. `quiet` suppresses the closing status line.

    `UX-194`: same reason `bst_log_to_chrome_trace.main` grew this in
    `UX-197` - a caller that renders into a scratch directory it deletes
    must not tell the user to look there. `UX-197` fixed the Plane 1
    converter because `bga timeline` calls it; `bga view` calls *this*
    one the same way, and the guard written then only watched
    `timeline`'s own output. One caller per fix is how a class survives.
    """
    parser = argparse.ArgumentParser(description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="command", required=True)

    standalone_parser = subparsers.add_parser("standalone", help="Plane 2 raw trace alone -> Chrome Trace JSON")
    standalone_parser.add_argument("raw_log", help="Path to a Plane 2 raw trace log (bst_native_build_tracer.py)")
    standalone_parser.add_argument("output", help="Path to write the Chrome Trace JSON to")

    combined_parser = subparsers.add_parser(
        "combined",
        help="Plane 1 Chrome Trace JSON + Plane 2 raw trace (same real run) -> one combined JSON",
    )
    combined_parser.add_argument(
        "plane1_json", help="Path to Plane 1's own Chrome Trace JSON (bst_log_to_chrome_trace.py)"
    )
    combined_parser.add_argument("raw_log", help="Path to a Plane 2 raw trace log (element-tagged)")
    combined_parser.add_argument("output", help="Path to write the combined Chrome Trace JSON to")
    combined_parser.add_argument(
        "--anchor-element",
        required=True,
        help="A real element present in both traces, used to correlate Plane 2's CLOCK_MONOTONIC "
        "clock onto Plane 1's own wall-clock timeline.",
    )

    args = parser.parse_args(argv)

    if (refused := refuse_unresolved(args, SNAPSHOT_ARGUMENTS)) is not None:
        return refused

    # Local imports (not at module top) - this tool is standalone, single-
    # purpose per this module's own docstring; avoids importing
    # bst_native_build_tracer's argparse/subprocess-heavy CLI machinery
    # just to reuse its two pure parsing functions.
    from .bst_native_build_tracer import FirstStarts, load_records

    # UX-297: the handle, not `handle.read()`. `UX-168` streamed the
    # tracer's own parse and this converter kept the whole-file read it
    # was written to remove - measured at a 6.3x amplification, which
    # on the field's 400 MB decompressed log is ~30 GB and is the read
    # `UX-296` had to move off the startup path rather than fix.
    # `merge=False`: the rows this converter has always drawn. The
    # two-stream join is a change to what the timeline *shows*,
    # which belongs to `UX-298` and not to a memory item.
    firsts = FirstStarts()
    records = load_records(args.raw_log, merge=False, firsts=firsts, names=names)

    # UX-188: "Wrote 0 trace events", exit 0, from a non-empty file is a
    # refusal wearing a success. The usual cause is the right *idea* and
    # the wrong file - a `plane2.json` report where a raw log belongs,
    # which is the same wrong-input-silent-success shape `UX-38` fixed
    # in `report`. An empty file is a different claim and passes: a
    # capture that traced nothing really did produce no events.
    if not records and os.path.getsize(args.raw_log) > 0:
        print(
            f"Error: {as_typed(args.raw_log)}: no trace events could be parsed from this "
            f"file, which is not empty. This expects a *raw* Plane 2 log - the "
            f"START/END lines written by `bga capture run --raw-log`, or the "
            f"`plane2.log.gz` a snapshot keeps. A `plane2.json` report is the "
            f"usual mistake; it is already processed and has no trace lines.",
            file=sys.stderr,
        )
        return 2

    if args.command == "standalone":
        output = build_standalone_chrome_trace(records)
    else:
        with open(args.plane1_json, encoding="utf-8") as f:
            plane1_trace_events = json.load(f)
        output = build_combined_chrome_trace(plane1_trace_events, records, args.anchor_element, firsts)

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    # UX-188: the payload is the file. A status line on stdout is the one
    # stderr-purity exception left in the tool, and it breaks
    # `bga native-to-chrome ... /dev/stdout | jq`.
    if not quiet:
        print(f"Wrote {len(output)} trace events to {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
