"""UX-3746's sample: a store of three releases and one critical fix, and the answer the Decision describes.

release_trend_proto.py TEMPLATE_SNAPSHOT OUT        (run from the repository)
"""

import json
import os
import random
import re
import shutil
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.getcwd())
from bga import run_store, store_aggregate
from bga.compare import MIN_BASELINE_RUNS, compute_band, widen_band

WINDOW, SHOWN = 10, 5


def plant(template, out):
    rng = random.Random(3746)
    runs = os.path.join(out, ".bga", "runs")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(runs)
    open(os.path.join(out, "project.conf"), "w").write("name: x\n")
    base = {n: json.load(open(os.path.join(template, "run", n))) for n in ("trace.json", "run-context.json")}
    when = datetime(2026, 9, 1, tzinfo=timezone.utc)
    for release, nights in (("27.0.0", 14), ("27.1.0", 14), ("28.0.0", 14), ("27.1.1", 2)):
        for i in range(nights * 3):  # two reviews to each night
            night = i % 3 == 0
            trace, ctx = json.loads(json.dumps(base["trace.json"])), json.loads(json.dumps(base["run-context.json"]))
            at = when + timedelta(hours=8 * i)
            at0 = int(at.timestamp() * 1e6)
            spans = []
            for span in trace["spans"]:
                uid = span["task_key"].split("|")[0]
                if "|BUILD|" not in span["task_key"]:
                    continue
                if release >= "28.0.0" and uid == "components/which.bst":
                    continue
                if not night and rng.random() < 0.7:
                    continue  # a review builds what its change re-keyed
                factor = rng.gauss(1, 0.01)
                if release >= "27.1.0" and uid == "components/doxygen.bst":
                    factor *= 1.40
                if release >= "28.0.0" and uid == "components/icu.bst":
                    factor *= 0.70
                spans.append(dict(span, dur_us=int(span["dur_us"] * factor)))
            if release >= "28.0.0" and night:
                spans.append(
                    dict(
                        spans[0],
                        task_key="components/rust-stage1.bst|BUILD|BUILD|0",
                        dur_us=int(700e6 * rng.gauss(1, 0.01)),
                    )
                )
            wall = sum(s["dur_us"] for s in spans) * 0.65
            ctx["wall_clock"].update(start_us=at0, end_us=int(at0 + wall))
            ctx["release"] = release if night else release.rsplit(".", 1)[0] + ".999"
            ctx["build_class"] = {"type": "night" if night else "review", "variant": {}}
            if release == "27.1.0" and i in (3, 9):
                ctx["build_outcome"].update(failed_elements=["x.bst"], failed_count=1)
            d = os.path.join(runs, at.strftime("%Y%m%dT%H%M%SZ"), "run")
            os.makedirs(d)
            json.dump(dict(trace, spans=spans), open(os.path.join(d, "trace.json"), "w"))
            json.dump(ctx, open(os.path.join(d, "run-context.json"), "w"))
        when += timedelta(days=30)


def built(run):
    out = defaultdict(int)
    for s in json.load(open(os.path.join(run, "trace.json")))["spans"]:
        if "|BUILD|" in s["task_key"]:
            out[s["task_key"].split("|")[0]] += s["dur_us"]
    return dict(out)


def read(project, kind):
    groups, order, left = defaultdict(list), [], defaultdict(int)
    for snap in run_store.list_runs(project):
        run = os.path.join(snap, "run")
        ctx = run_store.run_context(run)
        release = ctx.get("release")
        if not release:
            left["no release declared"] += 1
            continue
        if (ctx.get("build_class") or {}).get("type") != kind:
            left["another build class"] += 1
            continue
        if release not in order:
            order.append(release)
        if ctx["build_outcome"]["failed_elements"] or ctx["build_outcome"]["interrupted"]:
            left["not finished"] += 1
            continue
        w = ctx["wall_clock"]
        groups[store_aggregate.host_class(ctx["host_manifest"]), release].append((run, w["end_us"] - w["start_us"]))
    if all(re.fullmatch(r"\d+(\.\d+)*", name) for name in order):
        order.sort(key=lambda name: [int(part) for part in name.split(".")])
    for host in sorted({h for h, _ in groups}):
        print(
            f"Release cost: class {kind}, on {host}\n  the last {WINDOW} finished builds of each release; time is the median\n"
        )
        print("  release   builds       time   longest   element time   against the release before")
        before = None
        for release in order:
            rows = groups[host, release]
            if len(rows) < MIN_BASELINE_RUNS:
                print(f"  {release:<9}{len(rows):>4}   too few to compare: {MIN_BASELINE_RUNS} are needed")
                continue
            rows = rows[-WINDOW:]
            walls = [w for _, w in rows]
            per = defaultdict(list)
            for run, _ in rows:
                for uid, us in built(run).items():
                    per[uid].append(us)
            always = {u: statistics.median(v) for u, v in per.items() if len(v) * 2 > len(rows)}
            now = {
                "name": release,
                "wall": statistics.median(walls),
                "walls": walls,
                "per": per,
                "always": always,
                "work": sum(always.values()),
            }
            said = ""
            if before:
                delta = now["wall"] - before["wall"]
                band = widen_band(compute_band(before["walls"]), before["wall"])
                lo, hi = band["low_us"], band["high_us"]
                said = f"{delta / 6e7:+.1f} min ({delta / before['wall']:+.0%})" + (
                    "" if not lo <= now["wall"] <= hi else ", inside its noise"
                )
            print(
                f"  {release:<9}{len(rows):>4}  {now['wall'] / 6e7:>7.1f} m {max(walls) / 6e7:>7.1f} m  {now['work'] / 6e7:>10.1f} m   {said}"
            )
            if before:
                moves.append((before, now))
            before = now
        for old, new in moves:
            rows, rest = [], 0
            for uid in old["always"].keys() | new["always"].keys():
                a, b = old["always"].get(uid), new["always"].get(uid)
                if a is None:
                    rows.append((b, uid, "new"))
                    continue
                if b is None:
                    rows.append((-a, uid, "gone"))
                    continue
                band = widen_band(compute_band(old["per"][uid]) or {}, a) if len(old["per"][uid]) >= 3 else None
                if band and band["low_us"] <= b <= band["high_us"]:
                    rest += b - a
                else:
                    rows.append((b - a, uid, f"{a / 6e7:.1f} -> {b / 6e7:.1f} min"))
            rows.sort(key=lambda r: -abs(r[0]))
            total = new["work"] - old["work"]
            print(f"\n  {old['name']} -> {new['name']}: element time {total / 6e7:+.1f} min")
            for us, uid, how in rows[:SHOWN]:
                print(f"    {us / 6e7:+6.1f} min  {uid}  {how}")
            print(
                f"    {(total - sum(r[0] for r in rows[:SHOWN])) / 6e7:+6.1f} min  the rest: {max(0, len(rows) - SHOWN)} more that moved, and all that stayed inside their noise"
            )
    print("\n  left out: " + ", ".join(f"{n} {why}" for why, n in sorted(left.items())))


moves = []
plant(sys.argv[1], sys.argv[2])
read(sys.argv[2], "night")
