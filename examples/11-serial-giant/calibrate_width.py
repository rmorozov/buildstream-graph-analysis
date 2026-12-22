#!/usr/bin/env python3
"""UX-1004: how much parallelism the runner behind the sandboxes has.

Builds `giant.bst` alone at each `max-jobs` width (its artifact deleted
between builds, the toolchain cached) and prints `effective = t(1)/t(w)`
per width and the knee: the widest width whose step from the previous
one still cut the wall by `GAIN`. The pool's ceiling is judged against
that, not `nproc`.

    python3 calibrate_width.py <project> 1 2 4 6 8

UX-1009: a slow single core makes width 1 at `giant.bst`'s committed
9800 lines/unit expensive (2013s measured at -j1, raw, on Graviton) -
`CALIBRATE_GIANT_LINES` overrides `giant_lines` (`--option`) for every
build here without moving that committed default.

UX-2500: every build uses a cache of its own under `$OUT` (default: the
working directory), removed at the end, never the caller's.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

#: A wider width that saves less than this is not paying for itself.
GAIN = 0.05

#: Every build's `cache:` block: the default reserve, 5% of the volume, can exceed what is free (UX-755).
CACHE = "cache:\n  quota: 3G\n  reserved-disk-space: 500M\n"


def effective(walls: dict) -> dict:
    """`{width: t(1)/t(width)}`; needs width 1."""
    return {w: walls[1] / t for w, t in sorted(walls.items())}


def knee(walls: dict, gain: float = GAIN) -> int:
    """The widest width reached while each step still cut the wall by `gain`."""
    widths = sorted(walls)
    best = widths[0]
    for prev, cur in zip(widths, widths[1:]):
        if walls[cur] > walls[prev] * (1 - gain):
            break
        best = cur
    return best


def lines_option() -> list:
    """`--option giant_lines <value>` from `CALIBRATE_GIANT_LINES`, or
    `[]` - `giant.bst`'s own committed 9800 then decides, unmoved."""
    lines = os.environ.get("CALIBRATE_GIANT_LINES")
    return ["--option", "giant_lines", lines] if lines else []


def build_at(project: str, width: int, run=subprocess.run, env=None) -> float:
    """Seconds for `bst build giant.bst` at `max-jobs: width`, giant rebuilt."""
    with tempfile.TemporaryDirectory() as xdg:
        with open(os.path.join(xdg, "buildstream2.conf"), "w", encoding="utf-8") as conf:
            conf.write(f"{CACHE}build:\n  max-jobs: {width}\n")
        env = dict(os.environ if env is None else env, XDG_CONFIG_HOME=xdg)
        run(["bst"] + lines_option() + ["artifact", "delete", "giant.bst"], cwd=project, env=env, check=False)
        start = time.monotonic()
        run(["bst"] + lines_option() + ["build", "giant.bst"],
            cwd=project, env=env, check=True)
        return time.monotonic() - start


def render(walls: dict) -> list:
    eff = effective(walls)
    lines = [f"width {w}: {walls[w]:.2f}s  effective {eff[w]:.2f}" for w in sorted(walls)]
    lines.append(f"knee: width {knee(walls)} (every step up to it cut the wall by >= {GAIN:.0%})")
    return lines


def main(argv=None, run=subprocess.run) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) < 2 or "1" not in args[1:]:
        print("usage: calibrate_width.py PROJECT 1 W2 W3 ...", file=sys.stderr)
        return 2
    project, widths = args[0], sorted({int(w) for w in args[1:]})
    if run is subprocess.run:  # UX-2551
        root = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
        path = os.pathsep.join(filter(None, (root, os.environ.get("PYTHONPATH"))))
        asked = [sys.executable, "-m", "tools.host_preflight", os.path.abspath(project)]
        if run(asked, cwd=root, env={**os.environ, "PYTHONPATH": path}).returncode:
            return 3
    own = tempfile.mkdtemp(prefix="bga-own-cache-", dir=os.path.abspath(os.environ.get("OUT") or os.curdir))
    env = dict(os.environ)
    env.update({f"XDG_{kind}_HOME": os.path.join(own, kind.lower()) for kind in ("CACHE", "DATA", "CONFIG")})
    try:
        os.mkdir(env["XDG_CONFIG_HOME"])
        with open(os.path.join(env["XDG_CONFIG_HOME"], "buildstream2.conf"), "w", encoding="utf-8") as conf:
            conf.write(CACHE)
        run(["bst", "build", "toolchain.bst"], cwd=project, env=env, check=True)
        walls = {w: build_at(project, w, run, env) for w in widths}
    finally:
        shutil.rmtree(own, ignore_errors=True)
    print("\n".join(render(walls)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
