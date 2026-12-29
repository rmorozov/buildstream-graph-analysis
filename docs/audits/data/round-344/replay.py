"""Judge captured builds again under other histories: what the kit's gate says when the same builds land in another order (UX-4140).

    replay.py RUNS --orders N [--history GLOB] [--reviews GLOB] [--last NAME] [-- BGA COMPARE FLAGS]

RUNS holds NAME/run directories. Each review is judged after N random orders of the history, `--last` put newest; only the times are moved.
`--orders 0` is the order in which they were built.
One line for each judgement: review, seed, what judged it, exit code, the wall-clock gate's row, the efficiency gate's, the headline, the baseline.
"""

import argparse
import fnmatch
import io
import json
import random
import re
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

GAP_US = 86400 * 10**6
FILES = ("graph.json", "trace.json", "run-context.json", "sources.json")


def moved(node, by):
    """Every absolute time in microseconds, moved; durations and counts are far below one."""
    if isinstance(node, dict):
        return {key: moved(value, by) for key, value in node.items()}
    if isinstance(node, list):
        return [moved(value, by) for value in node]
    return node + by if type(node) is int and 10**15 < node < 10**16 else node


def load(run):
    return {name: json.loads((run / name).read_text()) for name in FILES if (run / name).exists()}


def start(files):
    return files["run-context.json"]["wall_clock"]["start_us"]


def manifest_of(files):
    """The manifest `bga` writes for this run, once: only sizes and the stamp differ between two orders."""
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "capture/run").mkdir(parents=True)
        for name, body in files.items():
            (Path(tmp) / "capture/run" / name).write_text(json.dumps(body))
        subprocess.run(
            ["bga", "bundle", "--export", f"{tmp}/capture", "-o", f"{tmp}/b.tar.gz"], check=True, capture_output=True
        )
        with tarfile.open(f"{tmp}/b.tar.gz") as tar:
            return json.load(tar.extractfile("bundle.json"))


def bundled(path, manifest, files, by):
    bodies = {f"run/{name}": json.dumps(moved(body, by)).encode() for name, body in files.items()}
    members = [{**row, "bytes": len(bodies[row["path"]])} for row in manifest["members"]]
    whole = {**manifest, "members": members, "stamp": path.name.split(".")[0]}
    with tarfile.open(path, "w:gz", compresslevel=1) as tar:
        for name, data in [
            ("bundle.json", json.dumps(whole).encode()),
            *((f"capture/{n}", d) for n, d in bodies.items()),
        ]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def judge(runs, manifests, name, history, seed, last, flags):
    order = [h for h in history if h not in (name, last)]
    if seed == "landed":
        order.sort(key=lambda h: start(runs[h]))
    else:
        random.Random(seed).shuffle(order)
    order += [last] if last and last != name else []
    with tempfile.TemporaryDirectory() as tmp:
        kept, own, out = Path(tmp) / "kept", Path(tmp) / "candidate/run", Path(tmp) / "comment.md"
        kept.mkdir()
        own.mkdir(parents=True)
        for file, body in runs[name].items():
            (own / file).write_text(json.dumps(body))
        landed = {}
        for back, past in enumerate(reversed(order), 1):
            at = start(runs[name]) - back * GAP_US
            stamp = datetime.fromtimestamp(at / 10**6, timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            landed[stamp] = past
            path = kept / f"{stamp}.bga-bundle.tar.gz"
            bundled(path, manifests[past], runs[past], at - start(runs[past]))
        kit = ["bga", "compare", "@class", str(own), "--bundles", str(kept), "--format", "ci-comment", "-o", str(out)]
        kit += ["--fail-on-regression", "--fail-on-efficiency-regression", *flags]
        by, done = "band", subprocess.run([*kit, "--band-from-class", "10"], capture_output=True, text=True)
        if done.returncode == 8:  # the kit's own second try
            by, done = "rule", subprocess.run(kit, capture_output=True, text=True)
        text = out.read_text() if out.exists() else ""
    gates = [re.search(rf"\| {gate}[^|]*\| ([^|]+) \|", text) for gate in ("Wall-clock", "Whole-build")]
    headline = re.search(r"^\*\*(.+?)\*\*", text, re.M)
    base = re.search(r"Baseline: ([^\s;]+)", done.stderr)
    said = headline.group(1) if headline else " ".join(done.stderr.split())[:160]
    row = [
        name,
        seed,
        by if text else "none",
        done.returncode,
        *(m.group(1).strip() if m else "-" for m in gates),
        said,
    ]
    return "\t".join(map(str, [*row, landed.get(base.group(1), "?") if base else "-"]))


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("runs", type=Path)
    ask.add_argument("--orders", type=int, default=5)
    ask.add_argument("--history", default="*")
    ask.add_argument("--reviews", default="*")
    ask.add_argument("--last")
    own, flags = (sys.argv[1:] + ["--"])[: (sys.argv[1:] + ["--"]).index("--")], sys.argv[1:]
    args = ask.parse_args(own)
    flags = flags[flags.index("--") + 1 :] if "--" in flags else []
    runs = {path.parent.name: load(path) for path in sorted(args.runs.glob("*/run"))}
    history = fnmatch.filter(runs, args.history)
    asked = [
        (name, seed)
        for name in fnmatch.filter(runs, args.reviews)
        for seed in (range(args.orders) if args.orders else ['landed'])
    ]
    with ThreadPoolExecutor(4) as pool:
        manifests = dict(zip(runs, pool.map(manifest_of, runs.values())))
        for line in pool.map(lambda a: judge(runs, manifests, a[0], history, a[1], args.last, flags), asked):
            print(line, flush=True)


if __name__ == "__main__":
    main()
