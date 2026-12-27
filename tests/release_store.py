"""UX-4008: a store of releases with planted changes, small enough for a unit test."""

import json
import pathlib
import random
from datetime import datetime, timedelta, timezone

from bga import bundle, run_store

HOST = {"schema": "host/v2", "cpu_model": "Test CPU", "cpu_count": 4, "memory_bytes": 16 << 30}
MINUTE = 60_000_000
#: 20 elements of 1 to 20 minutes.
ELEMENTS = {f"components/e{n:02}.bst": n * MINUTE for n in range(1, 21)}


class Store:
    """Builds are added oldest first, eight hours apart, each with its own 1% noise."""

    def __init__(self, root):
        self.root = pathlib.Path(root)
        (self.root / ".bga" / "runs").mkdir(parents=True)
        (self.root / "project.conf").write_text("name: x\n")
        self._at = datetime(2026, 9, 1, tzinfo=timezone.utc)
        self._noise = random.Random(4008)

    def build(self, release, elements=None, *, kind="night", graph=None, noise=0.01, wall=None, trace=None, **context):
        elements = ELEMENTS if elements is None else elements
        self._at += timedelta(hours=8)
        start = int(self._at.timestamp() * 1e6)
        took = {uid: int(us * self._noise.gauss(1, noise)) if noise else us for uid, us in elements.items()}
        run = self.root / ".bga" / "runs" / self._at.strftime("%Y%m%dT%H%M%SZ") / "run"
        run.mkdir(parents=True)
        spans = [
            {"task_key": f"{uid}|BUILD|BUILD|0", "ts_us": start, "dur_us": us, "resources": ["PROCESS"]}
            for uid, us in took.items()
        ]
        document = {
            "trace_epsilon_us": 50000,
            "resource_capacities": {"PROCESS": 4},
            "host_cpu_count": 4,
            "host_manifest": HOST,
            "wall_clock": {"start_us": start, "end_us": start + (sum(took.values()) if wall is None else wall)},
            "build_outcome": {"failed_elements": [], "failed_count": 0, "interrupted": False},
            "queue_summary": {"build": {"processed": len(took), "skipped": 5, "failed": 0}},
            **({"release": release} if release is not None else {}),
            **({"build_class": {"type": kind, "variant": {}}} if kind else {}),
            **context,
        }
        (run / "run-context.json").write_text(json.dumps(document))
        (run / "trace.json").write_text(json.dumps(trace or {"spans": spans}))
        held = sorted(elements if graph is None else graph)
        (run / "graph.json").write_text(json.dumps({"elements": [{"uid": uid} for uid in held], "dependencies": []}))
        return run

    def nights(self, release, count, *args, **kwargs):
        for _ in range(count):
            self.build(release, *args, **kwargs)
        return self

    def bundles(self, tree):
        """The same captures as a tree of bundles."""
        tree = pathlib.Path(tree)
        tree.mkdir()
        for snapshot in run_store.list_runs(str(self.root)):
            name = f"{pathlib.Path(snapshot).name}.{bundle.TREE_SUFFIX}"
            bundle.export(snapshot, str(tree / name), include_plane2=False)
        return tree


def dearer(**ratios):
    """`ELEMENTS` with some times multiplied: `dearer(e10=1.4)`."""
    changed = {f"components/{name}.bst": ratio for name, ratio in ratios.items()}
    return {uid: int(us * changed.get(uid, 1)) for uid, us in ELEMENTS.items()}


def without(elements, *names):
    return {uid: us for uid, us in elements.items() if uid not in {f"components/{name}.bst" for name in names}}


def planted(root):
    """27.0.0, 27.1.0 with e10 40% dearer, 28.0.0 with e08 30% cheaper, e03 gone and `rust` new; then two nights of 27.1.1."""
    third = {**without(dearer(e10=1.4, e08=0.7), "e03"), "components/rust.bst": 11 * MINUTE}
    store = Store(root)
    store.nights("27.0.0", 12).nights("27.1.0", 6, dearer(e10=1.4))
    store.build("27.1.0", {}, build_outcome={"failed_elements": ["x.bst"], "failed_count": 1, "interrupted": False})
    store.nights("27.1.999", 4, without(ELEMENTS, "e20", "e19", "e18"), kind="review")
    store.build(None)
    return store.nights("28.0.0", 10, third).nights("27.1.1", 2, dearer(e10=1.4))
