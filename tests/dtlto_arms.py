#!/usr/bin/env python3
"""UX-1653: off / pin / dtlto read on one ThinLTO link, beside two CPU burners and alone.

    python3 tests/dtlto_arms.py [--reps 3] [--jobs 4] [--burn-s 6] [--modules 12] [--funcs 400]
    python3 tests/dtlto_arms.py --link link.sh --link-dir DIR --link-out bin/clang [--lld PATH --clang PATH] ...

Arms: off = bare pinned ld.lld; pin = the ld.lld wrapper, jobserver on; dtlto = the wrapper with
BST_TRACE_JOBSERVER_LTO=dtlto. Each link runs under GNU make -jN (fifo) with two burners that each hold a
token for --burn-s, then alone. Per run: runnable threads of the session sampled every 10 ms (peak, p95),
cores busy = cpu/wall, the link's span, the backends' span (dtlto only). Wall is a column, never the verdict.
Asserts only: dtlto's held-token peak (burners + backends) <= N, and one output sha across arms.
`--model SOCK` (UX-2275): the lab's modelled run. clang, ld.lld and a burner are tools/vcpu/payload.c over the real
tools, each charging the accountant's listener at SOCK; `--wrapper-cap N` sets BST_TRACE_WRAPPER_CAP (omitted: popped,
so bga-token's own cpus() is reached); `--arms` and `--burners` pick the rows. No span is timed under the model.
`--link` (UX-1653's owner arm): a real link's command line, `{LD}` where the linker goes (clang's `--ld-path={LD}`),
run in `--link-dir` instead of the generated fixture; `--lld`/`--clang` name a toolchain >= 21 instead of the pin.
"""

import argparse
import hashlib
import os
import pathlib
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tests import jobserver_peak, token_fault

ARMS = ("off", "pin", "dtlto")
GEN = """
import sys
n, f = int(sys.argv[1]), int(sys.argv[2])
for m in range(n):
    with open(f"m{m}.c", "w") as o:
        o.write("".join(f"unsigned long m{m}_f{i}(unsigned long);\\n" for i in range(f)))
        for i in range(f):
            o.write(f'''
unsigned long m{m}_f{i}(unsigned long x) {{
  unsigned long a[64]; for (int k = 0; k < 64; k++) a[k] = x * k + {i};
  for (int r = 0; r < 64; r++) for (int k = 1; k < 64; k++) a[k] = a[k] ^ (a[k-1] * {i+3}u + (a[(k*7)&63] >> (r&7)));
  return a[{i}%64] + (x ? m{m}_f{(i+1)%f}(x - 1) : 0);
}}''')
        o.write(f"\\nunsigned long m{m}_entry(unsigned long x) {{ return m{m}_f0(x); }}\\n")
"""


def sample(cmd, env, cwd):
    """Run cmd in its own session; (rc, wall, cores busy, peak runnable, p95 runnable)."""
    t0 = time.monotonic()
    proc = subprocess.Popen(cmd, env=env, cwd=cwd, start_new_session=True, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, text=True)  # fmt: skip
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    sid, seen = proc.pid, []
    while proc.poll() is None:
        run = 0
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                if int(pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[3]) != sid:
                    continue
                for tid in os.listdir(f"/proc/{pid}/task"):
                    state = pathlib.Path(f"/proc/{pid}/task/{tid}/stat").read_text().rsplit(")", 1)[1].split()[0]
                    run += state == "R"
            except (FileNotFoundError, ProcessLookupError, IndexError):
                pass
        seen.append(run)
        time.sleep(0.01)
    wall = time.monotonic() - t0
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime
    seen.sort()
    err = proc.stderr.read()
    if proc.returncode:
        sys.exit(f"{cmd} rc={proc.returncode}\n{err}")
    return wall, cpu / wall, seen[-1], seen[int(len(seen) * 0.95)]


def span(path):
    """First start to last end of a `<time> +1` / `<time> -1` log, or None."""
    if not path.exists():
        return None
    times = [float(line.split()[0]) for line in path.read_text().splitlines() if line.strip()]
    return max(times) - min(times) if times else None


def farm_for(root, lld, clang, arm):
    farm = root / f"farm-{arm}"
    farm.mkdir()
    link, backends = root / f"link-{arm}.log", root / f"backends-{arm}.log"
    (farm / "ld.lld").write_text(
        f'#!/bin/sh\ncase "$1" in --help|--version) exec "{lld}" "$@" ;; esac\n'
        f'echo "$(date +%s.%N) +1" >> "{link}"; "{lld}" "$@"; rc=$?\necho "$(date +%s.%N) -1" >> "{link}"\nexit $rc\n'
    )
    (farm / "clang").write_text(
        f'#!/bin/sh\ncase "$1" in --version) exec "{clang}" "$@" ;; esac\n'
        f'echo "$(date +%s.%N) +1" >> "{backends}"; "{clang}" "$@"; rc=$?\n'
        f'echo "$(date +%s.%N) -1" >> "{backends}"\nexit $rc\n'
    )
    for name in ("ld.lld", "clang"):
        (farm / name).chmod(0o755)
    return farm, link, backends


def model_farm(root, tag, model, lld, clang):
    """The farm of `farm_for` with the payload under each tool's name and the real tools behind it."""
    farm, behind = root / f"farm-{tag}", model["real"]
    farm.mkdir()
    for name, tool in (("ld.lld", lld), ("clang", clang), ("bga-burn", shutil.which("true"))):
        if not (behind / f"{name}-real").is_symlink():
            (behind / f"{name}-real").symlink_to(tool)
        shutil.copy2(model["payload"], farm / name)
    return farm, root / f"link-{tag}.log", root / f"backends-{tag}.log"


def run_arm(work, root, arm, tools, objs, jobs, burn_s, burners, rep, real=None, model=None):
    """`real`: `(link command with {LD}, its directory, its output)` in place of the generated fixture's link."""
    lld, clang, make = tools
    tag = f"{arm}-{burners}-{rep}"
    farm, link, backends = model_farm(root, tag, model, lld, clang) if model else farm_for(root, lld, clang, tag)
    out = f"{arm}-{burners}-{rep}.so"
    exe = f"sh {jobserver_peak.WRAPPERS}/ld.lld" if arm != "off" else str(farm / "ld.lld")
    recipe = f"{exe} -shared -o {out} {' '.join(objs)}"
    if real is not None:
        command, where, out = real
        ld = f"{jobserver_peak.WRAPPERS}/ld.lld" if arm != "off" else str(farm / "ld.lld")
        recipe = f"cd {where} && {command.replace('{LD}', ld).replace('$', '$$')}"  # make expands `$`, the link's own
        out = os.path.join(where, out)
    burn = root / f"burn-{arm}-{burners}-{rep}.log"
    burn.touch()
    names = [f"burn{n}" for n in range(burners)]
    (work / "Makefile").write_text(
        f"all: out {' '.join(names)}\nout:\n\t+{recipe}\n"
        + "".join(
            f"{n}:\n\t@echo \"$$(date +%s.%N) +1\" >> {burn}; "
            + (f"{farm}/bga-burn {burn_s}" if model else f"timeout {burn_s} sh -c 'while :; do :; done' || true")
            + f"; echo \"$$(date +%s.%N) -1\" >> {burn}\n"
            for n in names
        )
        + ".PHONY: all out " + " ".join(names) + "\n"
    )  # fmt: skip
    env = jobserver_peak.clean_env([farm])
    env["CLANG_SPAWN_CC1"] = "0"
    env["BGA_TOKEN"] = token_fault.build_helper()
    env.pop("BST_TRACE_JOBSERVER_LTO", None)
    if model:
        env.update(BGA_VCPU_SOCK=model["sock"], BST_TRACE_ELEMENT="dtlto-link.bst")
        env.update({"BST_TRACE_WRAPPER_CAP": str(model["cap"])} if model["cap"] else {})
    if arm == "dtlto":
        env["BST_TRACE_JOBSERVER_LTO"] = "dtlto"
    wall, busy, peak, p95 = sample([make, f"-j{jobs}", "--jobserver-style=fifo"], env, work)
    both = root / f"both-{arm}-{burners}-{rep}.log"
    both.write_text(burn.read_text() + (backends.read_text() if backends.exists() else ""))
    held = jobserver_peak.peak(both)[0] if both.stat().st_size else 0
    sha = hashlib.sha256((work / out).read_bytes()).hexdigest()[:16]
    return {
        "peak": peak,
        "held": held,
        "p95": p95,
        "busy": busy,
        "link": span(link),
        "backend": span(backends),
        "wall": wall,
        "sha": sha,
    }


def cell(values, fmt):
    if None in values:  # a span the model does not time
        return "-"
    return f"{fmt % statistics.median(values)} [{fmt % min(values)}-{fmt % max(values)}]"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--burn-s", type=int, default=6)
    ap.add_argument("--modules", type=int, default=12)
    ap.add_argument("--funcs", type=int, default=400)
    ap.add_argument("--link", help="a file holding one link command line, {LD} where the linker goes")
    ap.add_argument("--link-dir", help="where --link runs")
    ap.add_argument("--link-out", help="--link's output, relative to --link-dir")
    ap.add_argument("--lld", help="an ld.lld >= 21 in place of the pinned 22.1.8")
    ap.add_argument("--clang", help="the clang of --lld's version")
    ap.add_argument("--model", metavar="SOCK", help="UX-2275: charge each tool to the accountant's listener at SOCK")
    ap.add_argument("--wrapper-cap", type=int, help="with --model: BST_TRACE_WRAPPER_CAP (omitted: popped)")
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--burners", default="2,0")
    args = ap.parse_args(argv)
    for name in ("lld", "clang"):  # the farm's shim takes the override's name on PATH for itself: absolute first
        given = getattr(args, name)
        found = given and shutil.which(given)
        if given and not found:
            ap.error(f"--{name} {given}: not an executable")
        setattr(args, name, found and os.path.abspath(found))
    tools = (args.lld or jobserver_peak.client("ld.lld"), args.clang or jobserver_peak.client("clang"))
    tools = (*tools, jobserver_peak.client("make"))  # an override stages no pinned closure
    real = None
    if args.link:
        command = pathlib.Path(args.link).read_text().strip()
        real = (command, os.path.abspath(args.link_dir), args.link_out)
    clang = tools[1]
    rows, shas = {}, set()
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp)
        model = None
        if args.model:
            from tools.vcpu import stage

            (work / "real").mkdir()
            model = {"sock": args.model, "cap": args.wrapper_cap, "real": work / "real"}
            model["payload"] = stage.build_payload(str(work / "payload"), str(work / "real"))
            print("MODELLED: charges go to the accountant; no number below is a measurement of a host (UX-2270)")
        env = {**os.environ, "CLANG_SPAWN_CC1": "0"}
        if real is None:
            (work / "gen.py").write_text(GEN)
            subprocess.run([sys.executable, "gen.py", str(args.modules), str(args.funcs)], cwd=work, check=True)
            procs = [
                subprocess.Popen(
                    [clang, "-O2", "-ffreestanding", "-flto=thin", "-fPIC", "-c", f"m{m}.c"], cwd=work, env=env
                )
                for m in range(args.modules)
            ]
            assert all(p.wait() == 0 for p in procs), "compile failed"
        objs = [f"m{m}.o" for m in range(args.modules)]
        for burners in [int(b) for b in args.burners.split(",")]:
            for arm in args.arms.split(","):
                runs = [run_arm(work, work, arm, tools, objs, args.jobs, args.burn_s, burners, rep, real, model)
                        for rep in range(args.reps)]  # fmt: skip
                rows[(burners, arm)] = runs
                shas |= {r["sha"] for r in runs}
    print(
        f"-j{args.jobs}, {args.modules}x{args.funcs}, burners hold {args.burn_s}s, {args.reps} reps: median [min-max]"
    )
    print(
        f"{'burners':>7} {'arm':<6} {'peak':<12} {'p95':<12} {'held':<5} {'cores busy':<18} {'link s':<20} {'backends s':<20} {'wall s'}"
    )
    for (burners, arm), runs in rows.items():
        backend = [r["backend"] for r in runs if r["backend"] is not None]
        print(f"{burners:>7} {arm:<6} {cell([r['peak'] for r in runs], '%d'):<12} {cell([r['p95'] for r in runs], '%d'):<12} {max(r['held'] for r in runs):<5} "
              f"{cell([r['busy'] for r in runs], '%.2f'):<18} {cell([r['link'] for r in runs], '%.1f'):<20} "
              f"{cell(backend, '%.1f') if backend else '-':<20} {cell([r['wall'] for r in runs], '%.1f')}")  # fmt: skip
    print(f"output sha256 prefixes: {sorted(shas)}")
    assert len(shas) == 1, f"outputs differ across arms: {shas}"
    for (burners, arm), runs in rows.items():
        if arm == "dtlto":
            top = max(r["held"] for r in runs)
            assert top <= args.jobs, f"dtlto held-token peak {top} > -j{args.jobs} with {burners} burners"
    return 0


if __name__ == "__main__":
    sys.exit(main())
