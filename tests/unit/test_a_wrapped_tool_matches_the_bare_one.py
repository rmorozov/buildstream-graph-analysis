"""UX-1513: for each wrapped tool and each argv shape `tests/wrapper_argv_shapes.py` yields, the pinned real
tool runs bare and wrapped under make 4.4 -j2; both exit alike and write the same bytes, and wrapped the summed
width never passes 2. A linker's width is logged by a shim before the real one, reading its argv - @files
expanded, `--` ending the options - as the linker does; ninja's and make's are their jobs, one each.
`BGA_SHAPES_SEED` replays another seed.
"""

import functools
import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys

import pytest

from tests import jobserver_peak
from tests import wrapper_argv_shapes as grammar

N = 2  # below ninja's default width (asserted), so a client that falls back to it shows
SEED = os.environ.get("BGA_SHAPES_SEED", "1513")
CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = [pytest.mark.timeout(240), pytest.mark.skipif(CC is None, reason="no C compiler on PATH")]
REAL = {"ld.lld": "ld.lld", "lld": "ld.lld", "ld.gold": "ld.gold", "ninja": "ninja", "make": "make"}
CASES = [
    pytest.param(tool, shape, id=f"{tool}:{kind}{i}:{shape.argv}")
    for tool in REAL
    for kind, pool in (("pin", grammar.PINNED.get(tool, [])), ("seed", grammar.shapes(tool, SEED)))
    for i, shape in enumerate(pool)
]
NINJA = "rule run\n  command = job && touch $out\n" + "".join(f"build p{i}: run\n" for i in range(1, 7))
NINJA += "".join(f"build {name}: phony p1 p2 p3 p4 p5 p6\n" for name in ("all", "normal", "-t", "-j9")) + "default p1\n"
MAKEFILE = "all: t1 t2 t3 t4 t5 t6\nt1 t2 t3 t4 t5 t6:\n\tjob && echo '$(VAR)' > $@\nbad:\n\tfalse\n.PHONY: all bad\n"
# The width a linker reads: lld's last --threads (all cores without one); gold's last --threads/--no-threads
# switch (off by default) and the widest of its phase counts.
LOGGER = """#!{python} -I
import os, shlex, subprocess, sys, time
def flat(args, depth=0):
    for a in args:
        if a.startswith("@") and depth < 32 and os.path.isfile(a[1:]):
            yield from flat(shlex.split(open(a[1:]).read()), depth + 1)
        else:
            yield a
args = list(flat(sys.argv[1:]))
threads, counts, gold, i = None, {{}}, {gold}, 0
while i < len(args):
    a = args[i]
    i += 1
    if a == "--" and gold:
        break
    if a in ("-o", "--output", "-Map", "-m", "-z", "-plugin", "-plugin-opt"):
        i += 1
    elif a in ("--threads", "-threads") and gold:
        threads = True
    elif a in ("--no-threads", "-no-threads"):
        threads = False
    elif a.lstrip("-").startswith("thread"):
        name, eq, value = a.lstrip("-").partition("=")
        if not eq and i < len(args):
            value, i = args[i], i + 1
        if value.isdigit():
            counts[name] = int(value)
if gold:
    width = max([counts.get(k, counts.get("thread-count", os.cpu_count())) for k in ("thread-count-initial",
        "thread-count-middle", "thread-count-final")]) if threads else 1
else:
    width = counts.get("threads", os.cpu_count())
probe = any(a in ("--help", "--version", "-v", "-V") for a in sys.argv[1:])
log = lambda sign: probe or open({log!r}, "a").write(f"{{time.time():.9f}} {{sign}}{{width}}\\n")
log("+")
done = subprocess.run([{real!r}, *sys.argv[1:]])
time.sleep(0.3)
log("-")
sys.exit(done.returncode)
"""


@pytest.fixture(scope="module")
def objects(tmp_path_factory):
    out = tmp_path_factory.mktemp("objects")
    for name, src in (("a", "int f(int x) { return x; }\n"), ("b", "int g(int x) { return x + 1; }\n")):
        (out / f"{name}.c").write_text(src)
        assert subprocess.run([CC, "-c", f"{name}.c"], cwd=out).returncode == 0
    return out


def _stage(root, tool, shape, log, objects):
    bin_dir, work = root / "bin", root / "work"
    jobserver_peak.fake_tool(bin_dir, "job", log, sleep=0.3)
    real = jobserver_peak.client(REAL[tool])
    if tool in ("ninja", "make"):
        (bin_dir / tool).symlink_to(real)
        for sub in (".", "-j8", "-t", "d"):
            (work / sub).mkdir(parents=True, exist_ok=True)
            (work / sub / ("build.ninja" if tool == "ninja" else "Makefile")).write_text(
                NINJA if tool == "ninja" else MAKEFILE
            )
        (work / "inc").mkdir()
        recipe, targets = f"+cd work && {tool} {shape.argv}", "run"
    else:
        (bin_dir / tool).write_text(
            LOGGER.format(python=sys.executable, gold=tool == "ld.gold", log=str(log), real=str(real))
        )
        (bin_dir / tool).chmod(0o755)
        for job in ("l1", "l2", "l3"):
            (work / job).mkdir(parents=True)
            for name in ("a.o", "b.o"):
                shutil.copy(objects / name, work / job / name)
            for name, text in shape.files:
                (work / job / name).write_text(text)
        recipe, targets = f"+cd work/$@ && {tool} {shape.argv}", "l1 l2 l3"
    (root / "Makefile").write_text(f"all: {targets}\n{targets}:\n\t{recipe}\n.PHONY: all {targets}\n")
    return bin_dir, work


def _run(root, tool, shape, wrapped, objects):
    """The top-level make -jN over `shape`; returns (exit status, sha256 per file, peak width, jobs run, stderr)."""
    log = root / "widths.log"
    bin_dir, work = _stage(root, tool, shape, log, objects)
    env = jobserver_peak.clean_env([*([jobserver_peak.WRAPPERS] if wrapped else []), bin_dir])
    env.update(BGA_WRAPPER_ACQUIRE_MS="50", BST_TRACE_JOBSERVER_SUBPOOL="adaptive")
    make = jobserver_peak.client("make")
    argv = [make, f"-j{N}", f"--jobserver-style={shape.style}", "-C", str(root), *shlex.split(shape.outer)]
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=200)
    written = {
        str(p.relative_to(work)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(work.rglob("*"))
        if p.is_file() and not p.name.startswith(".ninja_")
    }
    top, widths, running = jobserver_peak.peak(log) if log.exists() else (0, [], 0)
    assert running == 0, f"a width logged open: {log.read_text()}"
    return done.returncode, written, top, len(widths), done.stderr


@pytest.mark.parametrize("tool,shape", CASES)
def test_the_wrapped_tool_exits_and_writes_as_the_bare_one_within_the_pool(tmp_path, tool, shape, objects):
    if tool == "ninja":
        assert _ninja_default() > N, f"ninja's default width {_ninja_default()} is not above the pool: a fallback hides"
    bare = _run(tmp_path / "bare", tool, shape, False, objects)
    assert bare[3], f"bare ran no job: the shape shows nothing\n{bare[4]}"
    wrapped = _run(tmp_path / "wrapped", tool, shape, True, objects)
    assert wrapped[:2] == bare[:2], f"bare {bare[0]} {bare[1]}\nwrapped {wrapped[0]} {wrapped[1]}\n{wrapped[4]}"
    assert wrapped[2] <= N, f"{wrapped[2]} at once under make -j{N} (bare {bare[2]})"


@functools.cache
def _ninja_default():
    shown = subprocess.run([jobserver_peak.client("ninja"), "--help"], capture_output=True, text=True)
    return int(re.search(r"-j N .*\[default=(\d+)", shown.stdout + shown.stderr).group(1))
