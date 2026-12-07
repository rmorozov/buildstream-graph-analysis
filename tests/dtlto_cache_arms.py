#!/usr/bin/env python3
"""UX-1814: what a ThinLTO cache that outlives the sandbox saves a DTLTO relink.

    python3 tests/dtlto_cache_arms.py [--reps 3] [--jobs 4] [--modules 12] [--funcs 400]

One generated fixture (UX-1653's), linked by the ld.lld wrapper with BST_TRACE_JOBSERVER_LTO=dtlto under GNU
make -jN (plus imp.c, one importer of m0), three times per arm: first link, relink with no change, relink after one module changed (m0.c).
`persisted` keeps one --thinlto-cache-dir across the three links, as a cache mount would; `sandboxed` starts each
link on an empty one, as today's sandbox does. Per link: backends run (the clang shim's starts), link wall,
cache size. Asserts only one output sha per link class across arms.
"""

import argparse
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tests import dtlto_arms, jobserver_peak, token_fault

STEPS = ("first", "nochange", "onemodule")
#: One importer of the changed module: ThinLTO inlines m0_entry across modules, so its backend reruns too.
IMPORTER = "unsigned long m0_entry(unsigned long);\nunsigned long imp(unsigned long x) { return m0_entry(x) * 3; }\n"


def compile_all(work, clang, modules):
    env = {**os.environ, "CLANG_SPAWN_CC1": "0"}
    procs = [
        subprocess.Popen(
            [clang, "-O2", "-ffreestanding", "-flto=thin", "-fPIC", "-c", f"{m}.c" if m == "imp" else f"m{m}.c"],
            cwd=work,
            env=env,
        )
        for m in modules
    ]  # "imp" compiles imp.c
    assert all(p.wait() == 0 for p in procs), "compile failed"


def link(work, root, tools, objs, jobs, cache, tag):
    lld, clang, make = tools
    farm, linklog, backends = dtlto_arms.farm_for(root, lld, clang, tag)
    out = f"{tag}.so"
    recipe = f"sh {jobserver_peak.WRAPPERS}/ld.lld -shared --thinlto-cache-dir={cache} -o {out} {' '.join(objs)}"
    (work / "Makefile").write_text(f"all:\n\t+{recipe}\n.PHONY: all\n")
    env = jobserver_peak.clean_env([farm])
    env["CLANG_SPAWN_CC1"] = "0"
    env["BGA_TOKEN"] = token_fault.build_helper()
    env["BST_TRACE_JOBSERVER_LTO"] = "dtlto"
    dtlto_arms.sample([make, f"-j{jobs}", "--jobserver-style=fifo"], env, work)
    ran = sum(line.endswith("+1") for line in backends.read_text().splitlines()) if backends.exists() else 0
    size = sum(p.stat().st_size for p in pathlib.Path(cache).rglob("*") if p.is_file())
    sha = hashlib.sha256((work / out).read_bytes()).hexdigest()[:16]
    return {"backends": ran, "link": dtlto_arms.span(linklog), "cache": size, "sha": sha}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--modules", type=int, default=12)
    ap.add_argument("--funcs", type=int, default=400)
    args = ap.parse_args(argv)
    tools = (jobserver_peak.client("ld.lld"), jobserver_peak.client("clang"), jobserver_peak.client("make"))
    objs = [f"m{m}.o" for m in range(args.modules)] + ["imp.o"]
    rows = {}
    with tempfile.TemporaryDirectory() as tmp:
        for rep in range(args.reps):
            for arm in ("persisted", "sandboxed"):
                work = pathlib.Path(tmp) / f"{arm}-{rep}"
                work.mkdir()
                (work / "gen.py").write_text(dtlto_arms.GEN)
                subprocess.run([sys.executable, "gen.py", str(args.modules), str(args.funcs)], cwd=work, check=True)
                (work / "imp.c").write_text(IMPORTER)
                compile_all(work, tools[1], [*range(args.modules), "imp"])
                for step in STEPS:
                    if step == "onemodule":
                        src = work / "m0.c"
                        src.write_text(src.read_text().replace("return m0_f0(x);", "return m0_f0(x) + 1;"))
                        compile_all(work, tools[1], [0])
                    cache = work / ("cache" if arm == "persisted" else f"cache-{step}")
                    if cache.exists() and arm == "sandboxed":
                        shutil.rmtree(cache)
                    cache.mkdir(exist_ok=True)
                    rows.setdefault((arm, step), []).append(
                        link(work, work, tools, objs, args.jobs, cache, f"{arm}-{step}-{rep}")
                    )
    print(f"-j{args.jobs}, {args.modules}x{args.funcs}, {args.reps} reps, {os.cpu_count()} cpus: median [min-max]")
    print(f"{'arm':<10} {'link':<10} {'backends':<12} {'link s':<20} {'cache KB'}")
    for (arm, step), runs in rows.items():
        print(f"{arm:<10} {step:<10} {dtlto_arms.cell([r['backends'] for r in runs], '%d'):<12} "
              f"{dtlto_arms.cell([r['link'] for r in runs], '%.2f'):<20} "
              f"{dtlto_arms.cell([r['cache'] / 1024 for r in runs], '%.0f')}")  # fmt: skip
    for step in STEPS:
        shas = {r["sha"] for arm in ("persisted", "sandboxed") for r in rows[(arm, step)]}
        assert len(shas) == 1, f"{step}: outputs differ across arms: {shas}"
    print("output sha256 agree per link")
    return 0


if __name__ == "__main__":
    sys.exit(main())
