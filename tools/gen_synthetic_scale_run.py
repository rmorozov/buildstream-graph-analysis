#!/usr/bin/env python3
"""Generate a synthetic, realistically-shaped BuildStream run directory at
a scale no real example project in this repo reaches.

Why this exists
---------------
Every finding in the first audit round (`UX-27`..`UX-40`) came from
projects of 8-13 elements on one 4-core host, and
`docs/design/directions.md` named scale as the thing no audit had probed.
The second round probed it with the output of this script and found four
defects that were invisible at eleven elements - `UX-41` (level
decomposition), `UX-42` (quadratic attribution), `UX-43` (choke-point
degeneration), `UX-44` (the slack placeholder) - plus `UX-47`.

Those tasks' acceptance tests all say "the 1202-element scale fixture",
so the fixture has to be reproducible or the tests are unrunnable. That
is this script's whole job. Run with the same `--seed` and it emits a
byte-identical run directory.

What it is and is not
---------------------
This synthesizes the *ingested* form - `graph.json`, `trace.json`,
`run-context.json` - not a real build. It therefore exercises `bga`'s
**analysis** side at scale and says nothing about whether the capture
tools survive a thousand-element build (recorded as open item 6 in
`docs/design/directions.md`).

What makes it usable as evidence rather than noise is that the timeline
is not random: durations are drawn per layer, and the schedule is a real
dependency-respecting greedy pass onto a fixed builder pool, so no task
ever starts before its predecessors finish and no more than `--builders`
tasks are ever in flight. The resulting trace is internally consistent in
exactly the ways `bga`'s invariants check.

The graph shape is the normal shape of a real BuildStream project, which
is the point: one `toolchain.bst` import that everything depends on, N
layers of M modules with real fan-out/fan-in between adjacent layers, and
an `all.bst` stack on top. `UX-41` exists because that common base
element is precisely what collapses a BFS level decomposition.

Usage
-----
    tools/gen_synthetic_scale_run.py /tmp/run-scale-1200
    bga analyze /tmp/run-scale-1200

Defaults reproduce the fixture the round-2 findings were filed against:
1202 elements, 14 real levels, 16 builders, a ~362s horizon. Round 5
added a realistic minority of `runtime` dependencies (see
RUNTIME_EDGE_EVERY), which changes the dependency count and the exact
per-element numbers quoted in UX-41..UX-44 slightly - those docs record
the figures from the fixture as it stood when they were filed.
"""

HELP = """Generate a synthetic, realistically-shaped run directory at a scale no
example project in this repo reaches.

Byte-reproducible from `--seed`, so a finding at 1,202 elements can be
re-derived rather than re-guessed. The second audit round found four
defects with it that were invisible at eleven elements.

What it models and how the shape was chosen: this module's own
docstring, and docs/audits/round-2.md.
"""

import argparse
import gzip
import io
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ._run_context_common import add_producer

# Defaults chosen to reproduce the round-2 audit fixture exactly. Changing
# any of them changes the numbers quoted in UX-41..UX-44's Motivation
# sections, so they are defaults rather than hardcoded constants only so
# the shape can be varied deliberately.
DEFAULT_LAYERS = 12
DEFAULT_WIDTH = 100
DEFAULT_BUILDERS = 16
DEFAULT_SEED = 1200

# Per-module build duration, in seconds. A real project's elements vary by
# an order of magnitude; a fixture where every element takes the same time
# would make several of the signals under test degenerate for reasons
# unrelated to the defects being probed.
MIN_DURATION_S = 0.4
MAX_DURATION_S = 9.0

# How many modules in the previous layer each module depends on. Two is
# enough to give the graph real fan-in without making it dense - the
# resulting `avg_fanout` of ~2.7 is close to what real projects show.
DEPS_PER_MODULE = 2

# UX-52: one in this many layer-to-layer edges is a `runtime` dependency
# rather than a `build` one. Real projects mix them as a matter of course
# - a `freedesktop-sdk` subgraph measured 27 runtime edges among 502,
# ~5% - and this generator previously emitted `build` unconditionally.
# That is precisely why a 1202-element scale probe could not find UX-52,
# where runtime edges were being counted as gating: the fixture had none.
# A fixture written alongside the analyzer tends to contain only the
# cases the analyzer already handles, so this ratio is deliberately
# copied from a real project rather than chosen.
RUNTIME_EDGE_EVERY = 20

# `UX-330`: what `--store` plants instead of a bare run directory.
#
# A newcomer with no `bst` had no committed path into half the tool. The
# example stores are empty scaffolds, the only real run data sits in a
# fixtures directory named by an appendix, and every store command
# dead-ended in *"take a snapshot"* - with the command that cannot run
# without BuildStream. So the seed plants a whole store: a project root,
# two snapshots so `@last`/`@prev` and `compare` have two things to
# compare, and per snapshot the wrapped log and the Plane 2 records that
# make `timeline` and `capture report` answer rather than refuse.
#
# The scale defaults are small on purpose. The 1,202-element fixture
# exists to find defects invisible at eleven; a seed exists to be read,
# and a reader wants a graph they can hold in their head.
STORE_LAYERS = 3
STORE_WIDTH = 4
STORE_BUILDERS = 4
STORE_RUNS = 2

#: The store's first snapshot. Fixed rather than "now" so the seed is
#: byte-reproducible in the same sense the run directory already was.
STORE_EPOCH = datetime(2026, 3, 2, 9, 15, 0, tzinfo=timezone.utc)
STORE_STAMP = "%Y%m%dT%H%M%SZ"

#: How much slower the second run's slowest element is. A store whose
#: two runs are identical makes `compare` correct and useless: it would
#: report "nothing moved" and teach the reader nothing about what the
#: command is for.
STORE_REGRESSION = 1.6

#: `UX-1182`: `--workload binaries` - fake binaries per call, in seconds,
#: each binary bound to one named distribution by its index.
DISTRIBUTIONS = {
    "constant": lambda rng: 0.05,
    "uniform": lambda rng: rng.uniform(0.01, 0.5),
    "exponential": lambda rng: rng.expovariate(10.0),
    "lognormal": lambda rng: rng.lognormvariate(-2.5, 1.0),
    "pareto": lambda rng: 0.02 * rng.paretovariate(1.5),
}
WORKLOAD_POOL = 600
WORKLOAD_HEAVY = 8
WORKLOAD_HEAVY_BINARIES = (200, 500)
WORKLOAD_LIGHT_BINARIES = (3, 10)


def build_graph(layers, width, rng):
    """Return (elements, dependencies) for the layered graph.

    Shape: toolchain.bst (import, root) -> every module; each module in
    layer L depends on DEPS_PER_MODULE modules of layer L-1; all.bst
    (stack) depends on every module of the last layer.

    Every module also depends directly on toolchain.bst, which is what
    makes this a realistic BuildStream project and what makes a
    shortest-path level decomposition collapse it (UX-41).
    """
    elements = [
        {
            "uid": "toolchain.bst",
            "cache_key": "tc",
            "requested_target": False,
            "element_kind": "import",
        }
    ]
    dependencies = []

    def mod(layer, index):
        return f"layer{layer:02d}/mod{index:03d}.bst"

    for layer in range(layers):
        for index in range(width):
            uid = mod(layer, index)
            elements.append(
                {
                    "uid": uid,
                    "cache_key": f"k{(layer * width + index) % 100:02d}",
                    "requested_target": False,
                    "element_kind": "cmake",
                }
            )
            dependencies.append(
                {
                    "predecessor": "toolchain.bst",
                    "successor": uid,
                    "dependency_type": "build",
                }
            )
            if layer == 0:
                continue
            # Deterministic given the seed: rng is consumed in a fixed
            # order across the whole nested loop.
            for pred_index in rng.sample(range(width), DEPS_PER_MODULE):
                # UX-52: a deterministic minority of layer-to-layer edges
                # are `runtime`, which do not gate build scheduling.
                edge_ordinal = layer * width + index + pred_index
                dependency_type = "runtime" if edge_ordinal % RUNTIME_EDGE_EVERY == 0 else "build"
                dependencies.append(
                    {
                        "predecessor": mod(layer - 1, pred_index),
                        "successor": uid,
                        "dependency_type": dependency_type,
                    }
                )

    elements.append(
        {
            "uid": "all.bst",
            "cache_key": "all",
            "requested_target": True,
            "element_kind": "stack",
        }
    )
    for index in range(width):
        dependencies.append(
            {
                "predecessor": mod(layers - 1, index),
                "successor": "all.bst",
                "dependency_type": "build",
            }
        )

    return elements, dependencies


def schedule(elements, dependencies, durations, builders):
    """Greedy dependency-respecting schedule onto `builders` slots.

    Returns {uid: (start_us, dur_us)}. This is a real schedule, not
    randomly-assigned timestamps: a task starts at the later of (its last
    predecessor's finish) and (the earliest moment a builder frees up),
    so the trace satisfies the same ordering and capacity properties a
    real capture does. That is what makes the fixture usable for probing
    attribution and occupancy rather than only for timing.

    `all.bst` and `toolchain.bst` are structural (0-duration) and occupy a
    slot for an instant, matching how BuildStream reports import/stack
    elements - and matching the real captures of examples/06, where
    UX-34's structural-element filtering was built against exactly this.
    """
    preds = {e["uid"]: [] for e in elements}
    succs = {e["uid"]: [] for e in elements}
    for dep in dependencies:
        preds[dep["successor"]].append(dep["predecessor"])
        succs[dep["predecessor"]].append(dep["successor"])

    # Topological order. Ties are broken by uid so the result depends only
    # on the seed, never on dict iteration order.
    remaining = {uid: len(p) for uid, p in preds.items()}
    ready = sorted(uid for uid, n in remaining.items() if n == 0)
    order = []
    while ready:
        uid = ready.pop(0)
        order.append(uid)
        for succ in sorted(succs[uid]):
            remaining[succ] -= 1
            if remaining[succ] == 0:
                ready.append(succ)
                ready.sort()

    # Greedy assignment: builder slots as finish-time counters.
    slots = [0] * builders
    placement = {}
    for uid in order:
        ready_at = max((placement[p][0] + placement[p][1] for p in preds[uid]), default=0)
        slot = min(range(builders), key=lambda i: (slots[i], i))
        start = max(ready_at, slots[slot])
        dur = durations[uid]
        slots[slot] = start + dur
        placement[uid] = (start, dur)
    return placement


def _wrapped_log(placement, durations, started, builders):
    """The Plane 1 half of a snapshot: the log the wrapper writes.

    `bga timeline` reads this and the Plane 2 records and aligns them on
    a shared element, so a seed without it can render neither plane -
    which is exactly the dead end `UX-330` was filed for. The shape is
    BuildStream's own, because the parser is BuildStream's own: the
    `Maximum ... Tasks:` headers carry the capacities, and one
    START/SUCCESS pair per element carries the schedule.
    """
    lines = [
        f"[wrapper][{_stamp(started)}] INFO: Executing command: bst build all.bst",
        f"[wrapper][{_stamp(started)}] INFO: Maximum Build Tasks: {builders}",
        f"[wrapper][{_stamp(started)}] INFO: Maximum Fetch Tasks: 10",
        f"[wrapper][{_stamp(started)}] INFO: Maximum Push Tasks: 4",
    ]
    events = []
    for uid, (start_us, _dur) in placement.items():
        events.append((start_us, 0, "START", uid))
        events.append((start_us + durations[uid], 1, "SUCCESS", uid))
    for offset_us, _order, kind, uid in sorted(events):
        when = started + timedelta(microseconds=offset_us)
        # The cache-key bracket is what the parser keys a task's span
        # on, so it has to differ per element. The first draft wrote
        # `aaaaaaaa` for all of them and fourteen elements collapsed
        # into three spans - a log that reads correctly and parses
        # wrong.
        lines.append(
            f"[wrapper][{_stamp(when)}] INFO: [{_elapsed(offset_us)}]"
            f"[{_cache_key(uid)}][   build:{uid}] {kind} Building"
        )
    last = max(start + durations[uid] for uid, (start, _) in placement.items())
    lines.append(f"[wrapper][{_stamp(started + timedelta(microseconds=last))}] INFO: Return code: 0")
    return "\n".join(lines) + "\n"


def _cache_key(uid):
    """A stable 8-hex key per element, as BuildStream's log carries."""
    import hashlib

    return hashlib.sha256(uid.encode("utf-8")).hexdigest()[:8]


def _stamp(when):
    return when.strftime("%Y-%m-%d %H:%M:%S,") + f"{when.microsecond // 1000:03d}"


def _elapsed(offset_us):
    total = int(offset_us // 1_000_000)
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def _plane2_records(placement, durations, started, rng):
    """The Plane 2 half: one compiler process per building element.

    Deliberately one process each rather than a realistic tree. The seed
    is for a reader learning what the two planes *are* - that a Plane 1
    task is an element and a Plane 2 slice is a process inside its
    sandbox - and a hundred `sh`/`make`/`cc` wrappers per element would
    bury that in the same lane clutter a real capture has.

    `ts` is epoch seconds, which is what the spine writes and what
    `bga timeline` aligns against the wrapped log's wall-clock.
    """
    epoch = started.timestamp()
    lines, pid = [], 1000
    for uid in sorted(placement):
        start_us, _ = placement[uid]
        pid += 1
        begin = epoch + start_us / 1e6
        # The sandbox process starts a shade after the task and ends a
        # shade before it: the difference is the sandbox tax the whole
        # of Plane 2 exists to measure, and a seed where they coincide
        # would show a reader a tax of zero.
        end = begin + max(durations[uid] / 1e6 * 0.92, 0.000_001)
        cmd = f"/usr/bin/cc -DNDEBUG -I/usr/include -O2 -g -pipe -c -o {uid[:-4]}.o {uid[:-4]}.c"
        # `pid`, `ppid`, `ts` first and in that order: the parser reads
        # them positionally and drops any line that does not open with
        # them. Getting this wrong writes a log that looks right and
        # parses to nothing, which is how the first draft of this seed
        # produced a timeline with no Plane 2 in it.
        tail = f"element={uid} inv=inv-{pid} src=spine"
        lines.append(f"START pid={pid} ppid=1 ts={begin:.6f} {tail} cmd={cmd}\n")
        lines.append(
            f"END pid={pid} ppid=1 ts={end:.6f} {tail} exit=0 "
            f"utime={rng.uniform(0.05, 0.9):.3f} "
            f"stime={rng.uniform(0.01, 0.2):.3f} "
            f"maxrss_kb={rng.randrange(2048, 262144)} cmd={cmd}\n"
        )
    return "".join(lines)


def workload_plan(rng, building, heavy, spans=(WORKLOAD_HEAVY_BINARIES, WORKLOAD_LIGHT_BINARIES), calls=(1, 3)):
    """`UX-1205`: `{uid: [(binary, [(wall, at, rss), ...])]}` - the binaries each element execs.

    `wall` is the distribution's raw draw, `at` a 0-1 offset; drawn in the
    order `_workload_records` always drew them, so its bytes are unchanged.
    """
    names = list(DISTRIBUTIONS)
    pool = [names[i % len(names)] for i in range(WORKLOAD_POOL)]
    plan = {}
    for uid in building:
        span = spans[0] if uid in heavy else spans[1]
        plan[uid] = []
        for binary_index in sorted(rng.sample(range(WORKLOAD_POOL), rng.randint(*span))):
            distribution = pool[binary_index]
            draws = []
            for _call in range(rng.randint(*calls)):
                wall = DISTRIBUTIONS[distribution](rng)
                at = rng.random()
                draws.append((wall, at, rng.randrange(1024, 65536)))
            plan[uid].append((f"{distribution}-{binary_index:03d}", draws))
    return plan


def workload_calls(plan):
    """`{uid: {binary: calls}}` - what a capture of `plan` must count."""
    return {uid: {binary: len(draws) for binary, draws in binaries} for uid, binaries in plan.items()}


def _workload_records(placement, durations, started, elements, rng):
    """`UX-1182`: a make per building element exec'ing `workload_plan`'s binaries.

    The 8 longest elements run 200-500 distinct binaries, the rest 3-10,
    each 1-3 times; a binary sleeps or burns for its distribution's draw,
    clamped inside the element's window. `rng` is its own, so `cc` is untouched.
    """
    building = sorted(e["uid"] for e in elements if e["element_kind"] not in ("import", "stack"))
    heavy = set(sorted(building, key=lambda uid: (-durations[uid], uid))[:WORKLOAD_HEAVY])
    plan = workload_plan(rng, building, heavy)
    epoch = started.timestamp()
    lines, pid = [], 1000
    for uid in building:
        begin = epoch + placement[uid][0] / 1e6
        window = durations[uid] / 1e6 * 0.92
        pid += 1
        root = pid
        tail = f"element={uid} inv=inv-{root} src=spine"
        lines.append(f"START pid={root} ppid=1 ts={begin:.6f} {tail} cmd=/usr/bin/make -j4\n")
        for binary, draws in plan[uid]:
            burn = int(binary[-3:]) % 2 == 1
            for draw, offset, rss in draws:
                wall = min(draw, window * 0.9)
                # `rng.uniform(0, x)` is `0 + x * rng.random()`: the same float.
                at = begin + (window - wall) * offset
                pid += 1
                cmd = f"/opt/fakebin/{binary} --{'burn' if burn else 'sleep'} {wall:.6f}"
                utime = wall * 0.95 if burn else 0.001
                lines.append(f"START pid={pid} ppid={root} ts={at:.6f} {tail} cmd={cmd}\n")
                lines.append(
                    f"END pid={pid} ppid={root} ts={at + wall:.6f} {tail} exit=0 utime={utime:.3f} "
                    f"stime={utime / 10:.3f} maxrss_kb={rss} cmd={cmd}\n"
                )
        lines.append(
            f"END pid={root} ppid=1 ts={begin + window:.6f} {tail} exit=0 utime=0.010 stime=0.005 "
            f"maxrss_kb=4096 cmd=/usr/bin/make -j4\n"
        )
    return "".join(lines)


def _write_run(directory, elements, dependencies, placement, durations, builders, run_id):
    """The three files a run directory is, factored out of `main`."""
    horizon = max(start + dur for start, dur in placement.values())
    spans = sorted(
        (
            {
                "task_key": f"{uid}|BUILD|BUILD|0",
                "ts_us": placement[uid][0],
                "dur_us": placement[uid][1],
                "resources": ["PROCESS"],
                "primary_resource": "PROCESS",
            }
            for uid in placement
        ),
        key=lambda s: (s["ts_us"], s["task_key"]),
    )
    loading_us, resolving_us = 900_000, 1_100_000
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "graph.json").write_text(
        json.dumps({"elements": elements, "dependencies": dependencies, "run_identity_hash": run_id}, indent=1)
    )
    (directory / "trace.json").write_text(
        json.dumps({"run_identity_hash": run_id, "spans": spans, "phases": []}, indent=1)
    )
    run_context = {
        "trace_epsilon_us": 50_000,
        "resource_capacities": {"PROCESS": builders, "DOWNLOAD": 10, "UPLOAD": 4},
        "max_jobs": builders,
        "native_max_jobs": 4,
        "native_max_jobs_source": "parsed_from_invocation",
        "host_cpu_count": builders,
        "wall_clock": {"start_us": 0, "end_us": horizon + loading_us + resolving_us},
        "pipeline_overhead": [
            {"phase": "Loading elements", "elapsed_us": loading_us},
            {"phase": "Resolving elements", "elapsed_us": resolving_us},
        ],
        "run_identity": {"manifest_hash": run_id, "targets": ["all.bst"]},
    }
    add_producer(run_context)
    (directory / "run-context.json").write_text(json.dumps(run_context, indent=1))
    return horizon


def _plant_store(output, args):
    """`UX-330`: a store a stranger with no `bst` can walk end to end.

    Returns the list of snapshot directories written, newest last.
    """
    output.mkdir(parents=True, exist_ok=True)
    # Store resolution walks up for `project.conf` (`UX-127`), so the
    # seed is a project root as far as `bga` is concerned. Minimal on
    # purpose: it is a marker, not a buildable project, and pretending
    # otherwise would invite `bst build` against it.
    (output / "project.conf").write_text(
        "# Planted by `bga gen-synthetic --store` (UX-330).\n"
        "# A marker so `bga`'s store resolution finds this directory; it\n"
        "# is not a buildable BuildStream project and `bst` will refuse\n"
        "# it, which is the honest state of a no-BuildStream seed.\n"
        "name: bga-seed\n"
        "element-path: elements\n"
        "min-version: 2.0\n"
    )
    runs_root = output / ".bga" / "runs"
    planted = []
    for index in range(args.runs):
        rng = random.Random(args.seed + index)
        elements, dependencies = build_graph(args.layers, args.width, rng)
        durations = _durations(elements, rng)
        if index:
            # The regression the second run exists to show.
            slowest = max(durations, key=lambda uid: durations[uid])
            durations[slowest] = int(durations[slowest] * STORE_REGRESSION)
        placement = schedule(elements, dependencies, durations, args.builders)
        started = STORE_EPOCH + timedelta(days=index)
        stamp = started.strftime(STORE_STAMP)
        snapshot = runs_root / stamp
        snapshot.mkdir(parents=True, exist_ok=True)
        _write_run(
            snapshot / "run", elements, dependencies, placement, durations, args.builders, f"{args.run_id}-{index}"
        )
        # `UX-330`: without this, `bga blast` on the seed says "this run
        # carries no source inventory" and the reader is back at a dead
        # end - so the seed carries one. Two of the elements share a
        # repository, because the one thing `blast` is *for* is telling
        # you that a change to a shared source rebuilds more than the
        # element you were thinking about.
        _write_sources(snapshot / "run", elements)
        (snapshot / "build.log").write_text(_wrapped_log(placement, durations, started, args.builders))
        # No clock in the gzip header: two plants of one seed are the same bytes.
        with (
            open(snapshot / "plane2.log.gz", "wb") as raw,
            gzip.GzipFile("", "wb", fileobj=raw, mtime=0) as packed,
            io.TextIOWrapper(packed, encoding="utf-8") as out,
        ):
            if args.workload == "binaries":
                workload_rng = random.Random(f"workload:{args.seed}:{index}")
                out.write(_workload_records(placement, durations, started, elements, workload_rng))
            else:
                out.write(_plane2_records(placement, durations, started, rng))
        _write_plane2_report(snapshot)
        planted.append(snapshot)
    (output / ".bga" / "tmp").mkdir(exist_ok=True)
    return planted


def _write_plane2_report(snapshot):
    """`UX-3452`: the report and its sidecar a capture leaves beside the raw log, folded by the capture's own reader."""
    from bga.run_store import PLANE2_NAME, RESOURCE_NAME, write_resource_profile

    from .bst_native_build_tracer import load_and_summarize

    report = load_and_summarize(str(snapshot / "plane2.log.gz"), plane1_log_path=str(snapshot / "build.log"))
    (snapshot / PLANE2_NAME).write_text(json.dumps(report, indent=2))
    write_resource_profile(str(snapshot / RESOURCE_NAME), report)


def _write_sources(directory, elements):
    """A `sources/v1` inventory for the seed (`UX-330`)."""
    inventory, shared = {}, "https://example.invalid/shared-toolchain.git"
    for index, element in enumerate(sorted(e["uid"] for e in elements)):
        if element.endswith(".bst") and index % 7 == 3:
            # The interesting case: several elements off one repository.
            inventory[element] = [
                {"kind": "git", "identity": shared, "declared": shared, "keying": "ref", "staged_at": None}
            ]
        else:
            inventory[element] = [
                {
                    "kind": "local",
                    "identity": f"files/{element[:-4]}",
                    "declared": f"files/{element[:-4]}",
                    "keying": "content",
                    "staged_at": None,
                }
            ]
    (directory / "sources.json").write_text(
        json.dumps({"schema": "sources/v1", "elements": inventory, "unreadable": []}, indent=1)
    )


def _durations(elements, rng):
    """Per-element build duration, shared by both writers."""
    durations = {}
    for element in elements:
        uid = element["uid"]
        if element["element_kind"] in ("import", "stack"):
            # Structural elements do no build work. 1us rather than 0 so
            # they still appear as real spans - a 0-duration span is a
            # different edge case and not the one this fixture is for.
            durations[uid] = 1
        else:
            durations[uid] = int(rng.uniform(MIN_DURATION_S, MAX_DURATION_S) * 1_000_000)
    return durations


def main():
    parser = argparse.ArgumentParser(description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", type=Path, help="Run directory to create.")
    parser.add_argument("--layers", type=int, default=DEFAULT_LAYERS)
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH)
    parser.add_argument("--builders", type=int, default=DEFAULT_BUILDERS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--run-id",
        default="scale-1200",
        help="run_identity_hash written to every file. Must match across "
        "the three files or ingestion rejects the directory.",
    )
    parser.add_argument(
        "--store",
        action="store_true",
        help="UX-330: plant a whole store rather than one run directory - "
        "a project root, two snapshots, and per snapshot the wrapped "
        "log, the Plane 2 records and the report made from them, so "
        "every command that reads a capture answers. This is the no-BuildStream seed the README's quick "
        "start points at; it defaults to a small graph, because a "
        "seed is for reading.",
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=STORE_RUNS,
        help=f"With --store: how many snapshots to plant (default "
        f"{STORE_RUNS}). Two is the minimum that makes `@prev`, "
        f"`compare` and the trend answer at all.",
    )
    parser.add_argument(
        "--workload",
        choices=("cc", "binaries"),
        default="cc",
        help="With --store: Plane 2's population. `cc`, one compiler per "
        "element; `binaries`, 8 elements exec'ing 200-500 fake binaries "
        f"each, the rest 3-10, timed from {', '.join(DISTRIBUTIONS)}.",
    )
    args = parser.parse_args()

    if args.store:
        # The scale defaults exist to reproduce the round-2 fixture; a
        # seed wants a graph a reader can hold in their head. Only the
        # ones left at their default are replaced, so `--store --width 40`
        # still means what it says.
        for name, small in (("layers", STORE_LAYERS), ("width", STORE_WIDTH), ("builders", STORE_BUILDERS)):
            if getattr(args, name) == globals()[f"DEFAULT_{name.upper()}"]:
                setattr(args, name, small)
        planted = _plant_store(args.output, args)
        print(f"Wrote a store at {args.output}")
        for snapshot in planted:
            print(f"  snapshot: {snapshot.name}")
        print()
        print("Nothing here needs BuildStream. Try, from that directory:")
        print("  bga snapshot --list          # the two runs, newest first")
        print("  bga analyze @last            # the report")
        print("  bga compare @prev @last      # what moved between them")
        print("  bga correlate @last          # what ran inside the elements that cost the most")
        print("  bga view @last               # the same report, in a browser")
        print("  bga timeline @last -o t.gz   # both planes, one trace")
        return

    rng = random.Random(args.seed)
    elements, dependencies = build_graph(args.layers, args.width, rng)

    durations = _durations(elements, rng)

    placement = schedule(elements, dependencies, durations, args.builders)
    horizon = max(start + dur for start, dur in placement.values())

    spans = [
        {
            "task_key": f"{uid}|BUILD|BUILD|0",
            "ts_us": placement[uid][0],
            "dur_us": placement[uid][1],
            "resources": ["PROCESS"],
            "primary_resource": "PROCESS",
        }
        for uid in sorted(placement)
    ]
    # Sort by start time, then key - the order a real capture produces.
    spans.sort(key=lambda s: (s["ts_us"], s["task_key"]))

    # Pipeline overhead is real in every BuildStream run and is what UX-40
    # taught the confidence model to stop penalizing; a fixture without it
    # would exercise a path real captures never take.
    loading_us = 900_000
    resolving_us = 1_100_000

    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "graph.json").write_text(
        json.dumps(
            {
                "elements": elements,
                "dependencies": dependencies,
                "run_identity_hash": args.run_id,
            },
            indent=1,
        )
    )
    (args.output / "trace.json").write_text(
        json.dumps({"run_identity_hash": args.run_id, "spans": spans, "phases": []}, indent=1)
    )
    run_context = {
        "trace_epsilon_us": 50_000,
        "resource_capacities": {
            "PROCESS": args.builders,
            "DOWNLOAD": 10,
            "UPLOAD": 4,
        },
        "max_jobs": args.builders,
        "native_max_jobs": 4,
        "native_max_jobs_source": "parsed_from_invocation",
        "host_cpu_count": args.builders,
        "wall_clock": {
            "start_us": 0,
            "end_us": horizon + loading_us + resolving_us,
        },
        "pipeline_overhead": [
            {"phase": "Loading elements", "elapsed_us": loading_us},
            {"phase": "Resolving elements", "elapsed_us": resolving_us},
        ],
        "run_identity": {"manifest_hash": args.run_id, "targets": ["all.bst"]},
    }
    # UX-249: a synthetic run is still a run directory, and it is read
    # by the same analysis path as a real one. Stamping it makes the
    # reproducibility claim exact rather than approximately true: the
    # tree is byte-identical *for a given `bga` version*, which is what
    # it always was - a version that generated differently would have
    # broken the old claim silently.
    add_producer(run_context)
    (args.output / "run-context.json").write_text(json.dumps(run_context, indent=1))

    work = sum(d for _, d in placement.values())
    print(f"Wrote {args.output}")
    print(f"  elements:     {len(elements)}")
    print(f"  dependencies: {len(dependencies)}")
    print(f"  real levels:  {args.layers + 2} (toolchain, {args.layers} layers, all.bst)")
    print(f"  builders:     {args.builders}")
    print(f"  horizon:      {horizon / 1e6:.2f}s")
    print(f"  total work:   {work / 1e6:.2f}s")


if __name__ == "__main__":
    main()
