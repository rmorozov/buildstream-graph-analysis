#!/usr/bin/env python3
"""UX-1543's readings, rerunnable: `repro`, `arms` and `mutate NAME` (`python3 tests/subpool_measure.py ...`).

`repro MODE N [GATE|none] [VARS]`: a FIFO pool of 4 (3 tokens), the wrappers and the pinned make 4.4.1 (argv[0] `make`) on
PATH, `make -jN` over 16 jobs of 0.3 s; prints make's stderr, the peak and the relay's rows. The peak is the
jobs' own start/end log (`jobserver_peak.peak`), not the hook. `arms`: `$(MAKE) -j4` over 16 jobs of fixed CPU
work and 64 MiB each, a pool of 16 (`idle` 15 tokens, `busy` 3), no gate named (`--jobserver-pool fixed`);
prints peak width, host cores busy (/proc/stat), build cores (the make tree's rusage over wall), the tree's
summed-RSS peak, jobs killed by SIGKILL and wall. `tokens`: the client's cost per token (UX-1520), `bga-token run --cap 1`
around `/bin/true` against a FIFO pool beside `/bin/true` alone, 1000 calls an arm, three interleaved repeats. `mutate NAME`: one `MUTATIONS` entry applied from a copy, its
guard run at `-n 1`, the file restored from the copy.
"""

import atexit
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from tests import jobserver_peak, token_fault

GUARD = "tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py"
C, SH = "tools/jobserver/client/token.c", "tools/jobserver/client/wrappers/_common.sh"
AUDIT, CONTROLLER = "tools/jobserver/audit.py", "tools/jobserver/controller.py"
#: name -> (file, text, its mutation, the guard's -k)
MUTATIONS = {
    "prefill-n-1": (
        C,
        "    while (idle > (r->held <= r->width - 1 || borrow ? 1 : 0) &&",
        "    if (idle < r->width - 1 && r->held <= r->width - 1) idle = 0;\n    while (idle > (r->width - 1) &&",
        "strands",
    ),
    "no-relay": (
        SH,
        '    exec "$BGA_TOKEN" relay "$bga_mw" --mode "$bga_mode" --argv0 "$bga_tool" -- "$real" "$@"',
        '    bga_make_exec "$@"',
        "j2_peaks",
    ),
    "ledger-in-subtree": (C, '        unsetenv("BST_TRACE_JOBSERVER_LEDGER");', "", "pool_of_four"),
    "adaptive-ignores-gate": (
        C,
        "return !r->quiet && idle > 0 && gate_green(r->gate);",
        "return !r->quiet && idle > 0;",
        "adaptive_holds",
    ),
    "classifier-ignores-subpool": (
        "tools/native_trace/pool_escapes.py",
        'if proc["ident"] is not None and proc["ident"] in (subpools or {}):',
        "if False:",
        "classifier",
    ),
    "holders-do-not-sum": (AUDIT, 'if "subpool" in row and event in ("acquire", "release"):', "if False:", "sigkilled"),
    "refused-acquire-kept": (
        C,
        '        if (give_back(r->vault, &c, 1) != 0)\n            say("bga: %s: 1 token could not be written back\\n", g_tool);\n        return;',
        "        return;",
        "seeded_fault",
    ),
    "auth-after-dashdash": (
        C,
        '    at += sprintf(at, " --jobserver-%s=%d,%d", fds ? "fds" : "auth", rd, wr);\n    if (vars)\n        sprintf(at, " %s", vars);',
        '    if (vars)\n        at += sprintf(at, " %s", vars);\n    sprintf(at, " --jobserver-%s=%d,%d", fds ? "fds" : "auth", rd, wr);',
        "command_line",
    ),
    "auth-read-past-dashdash": (
        C,
        "            break; /* make's command-line variables follow: a value is never an auth (UX-1543) */",
        "            continue;",
        "command_line",
    ),
    "old-depth-increment": (
        SH,
        '    bga_level=${MAKELEVEL:-0} bga_n=1\n    case ${BGA_MAKE_DEPTH:-} in "$bga_level":[0-9]*) bga_n=$((${BGA_MAKE_DEPTH#*:} + 1)) ;; esac',
        "    bga_n=$((${BGA_WRAPPER_DEPTH:-0} + 1)); export BGA_WRAPPER_DEPTH=$bga_n",
        "twenty_deep",
    ),
    "gate-always-green": (
        CONTROLLER,
        'handle.write("red\\n" if red else "green\\n")',
        'handle.write("green\\n")',
        "gate_file or planned",
    ),
    "plan-gate-unarmed": (CONTROLLER, "if self.gate_memory is None and planned:", "if False:", "planned"),
    "wrapper-default-ceiling": (
        SH,
        "${BST_TRACE_JOBSERVER_SUBPOOL:-adaptive}",
        "${BST_TRACE_JOBSERVER_SUBPOOL:-ceiling}",
        "default",
    ),
    "switch-default-ceiling": (
        "tools/bst_native_build_tracer.py",
        '        default="adaptive",\n        help=argparse.SUPPRESS',
        '        default="ceiling",\n        help=argparse.SUPPRESS',
        "default",
    ),
    "shim-drops-gate": (
        "tools/native_trace/bwrap_shim.py",
        '        mount += ["--setenv", "BST_TRACE_JOBSERVER_GATE", os.path.join(bind_dst, "jobserver_memory_gate")]',
        "        pass",
        "shim_hands",
    ),
    "shim-drops-subpool": (
        "tools/native_trace/bwrap_shim.py",
        '        mount += ["--setenv", "BST_TRACE_JOBSERVER_SUBPOOL", os.environ["BST_TRACE_JOBSERVER_SUBPOOL"]]',
        "        pass",
        "shim_hands",
    ),
    "keep-one-always": (
        C,
        "while (idle > (r->held <= r->width - 1 || borrow ? 1 : 0) &&",
        "while (idle > 1 &&",
        "borrowed",
    ),
    "no-quiet-floor": (C, "        r->quiet = 1;", "        r->quiet = 0;", "borrowed"),
    "no-give-on-copy-fail": (
        C,
        "    if (give_back(r->own, &c, 1) != 0)\n        relay_give(r);",
        "",
        "refuses_the_copy",
    ),
    "gate-never-stale": (
        C,
        "    return age >= -GATE_FRESH_MS && age <= GATE_FRESH_MS;",
        "    return 1;",
        "adaptive_holds",
    ),
    "no-gate-is-red": (
        C,
        "    if (!path || !*path)\n        return 1;",
        "    if (!path || !*path)\n        return 0;",
        "borrows",
    ),
    "unknown-policy-silent": (
        SH,
        '            echo "bga: $bga_tool: BST_TRACE_JOBSERVER_SUBPOOL=$bga_mode is none of off|ceiling|widen|adaptive: adaptive" >&2\n',
        "",
        "unknown",
    ),
}


def _make(scratch):
    """The pinned make 4.4.1's shim, argv[0] `make`, in `scratch/bin`."""
    shim = jobserver_peak.client("make")
    out = pathlib.Path(scratch) / "bin"
    out.mkdir(exist_ok=True)
    (out / "make").write_text(pathlib.Path(shim).read_text().replace('--argv0 "$0"', "--argv0 make"))
    (out / "make").chmod(0o755)
    return out


def _pool(d, tokens):
    os.mkfifo(d / "vault")
    fd = os.open(d / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * tokens)
    return fd


def _env(d, make_dir, mode, gate, flags):
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, make_dir])
    env.update(MAKEFLAGS=flags, BGA_TOKEN=token_fault.build_helper(), BST_TRACE_JOBSERVER_LEDGER=str(d / "ledger"))
    env["BST_TRACE_JOBSERVER_SUBPOOL"] = mode
    if gate:
        (d / "gate").write_text(f"{gate}\n")  # written once: a repro shorter than the 750 ms it stays fresh
        env["BST_TRACE_JOBSERVER_GATE"] = str(d / "gate")
    return env


def repro(mode, jobs, gate=None, tail=""):
    d = pathlib.Path(tempfile.mkdtemp())
    fd, log = _pool(d, 3), d / "widths.log"
    names = " ".join(f"t{i}" for i in range(16))
    recipe = f'@echo "$$(date +%s.%N) +1" >> {log}; sleep 0.3; echo "$$(date +%s.%N) -1" >> {log}'
    (d / "Makefile").write_text(f"all: {names}\n{names}:\n\t{recipe}\n")
    gate = None if gate == "none" else gate
    env = _env(d, _make(d), mode, gate, f" --jobserver-auth=fifo:{d / 'vault'}" + (f" -- {tail}" if tail else ""))
    proc = subprocess.run(["make", f"-j{jobs}"], cwd=d, env=env, capture_output=True, text=True)
    rows = (
        [json.loads(line) for line in (d / "ledger").read_text().splitlines() if line]
        if (d / "ledger").exists()
        else []
    )
    events = [r["event"] for r in rows if r["tool"] == "make-relay"]
    print(
        f"-j{jobs} {mode} {gate or ''} {tail}: {proc.stderr.strip()} peak {jobserver_peak.peak(log)[0]} "
        f"vault {len(os.read(fd, 64))} acquire/release {events.count('acquire')}/{events.count('release')}"
    )


def _busy():
    with open("/proc/stat") as handle:
        v = [int(x) for x in handle.readline().split()[1:]]
    return sum(v) - v[3] - v[4], sum(v)


def _tree_rss(root):
    kids, rss = {}, {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            fields = pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        except (OSError, IndexError):
            continue
        kids.setdefault(int(fields[1]), []).append(int(pid))
        rss[int(pid)] = int(fields[21]) * os.sysconf("SC_PAGE_SIZE")
    total, stack = 0, [root]
    while stack:
        pid = stack.pop()
        total, stack = total + rss.get(pid, 0), stack + kids.get(pid, [])
    return total


JOB = "b = bytearray(64 << 20)\nb[::4096] = b'x' * len(b[::4096])\nn = 0\nfor _ in range(25_000_000):\n    n += 1\n"


def arm(mode, idle):
    d = pathlib.Path(tempfile.mkdtemp())
    tokens = 15 if idle else 3
    fd, log = _pool(d, tokens), d / "widths.log"
    (d / "job.py").write_text(JOB)
    names = " ".join(f"t{i}" for i in range(16))
    recipe = f'@echo "$$(date +%s.%N) +1" >> {log}; python3 {d / "job.py"}; echo "$$(date +%s.%N) -1" >> {log}'
    (d / "work.mk").write_text(f"all: {names}\n{names}:\n\t{recipe}\n")
    (d / "Makefile").write_text("all:\n\t+$(MAKE) -j4 -f work.mk\n")
    env = _env(d, _make(d), mode, None, f" -j16 --jobserver-auth=fifo:{d / 'vault'}")
    samples, mem, stop = [], [0], threading.Event()
    start = time.monotonic()
    proc = subprocess.Popen(["make", "-s"], cwd=d, env=env, stderr=subprocess.PIPE, text=True)

    def sample():
        last = _busy()
        while not stop.wait(0.1):
            mem[0], now = max(mem[0], _tree_rss(proc.pid)), _busy()
            if now[1] > last[1]:
                samples.append((now[0] - last[0]) / (now[1] - last[1]) * os.cpu_count())
            last = now

    thread = threading.Thread(target=sample)
    thread.start()
    err = proc.stderr.read()
    _, _, usage = os.wait4(proc.pid, 0)
    stop.set()
    thread.join()
    wall = time.monotonic() - start
    peak, widths, _ = jobserver_peak.peak(log)
    print(
        f"{mode:9} {'idle' if idle else 'busy'}  peak {peak:2}  host cores {sum(samples) / len(samples):.2f}  "
        f"build cores {(usage.ru_utime + usage.ru_stime) / wall:.2f}  mem peak {mem[0] / 2**20:5.0f} MiB  "
        f"oom {err.count('Killed') + err.count('Error 137')}  wall {wall:4.1f}s  jobs {len(widths)}  "
        f"vault {len(os.read(fd, 64))}/{tokens}"
    )


def tokens(calls=1000):
    d = pathlib.Path(tempfile.mkdtemp())
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    fd, helper = _pool(d, 15), token_fault.build_helper()
    env = {
        **os.environ,
        "MAKEFLAGS": f" -j16 --jobserver-auth=fifo:{d / 'vault'}",
        "BST_TRACE_JOBSERVER_LEDGER": str(d / "ledger"),
    }
    arms = {
        "bare": ["/bin/true"],
        "client": [helper, "run", "--tool", "cc", "--cap", "1", "--budget-ms", "1000", "--", "/bin/true"],
    }
    for repeat in (1, 2, 3):
        for arm, argv in arms.items():
            before = _acquires(d / "ledger")
            start = time.perf_counter()
            for _ in range(calls):
                subprocess.run(argv, env=env, stderr=subprocess.DEVNULL, check=True)
            took = (time.perf_counter() - start) / calls * 1e6
            print(
                f"tokens {arm} {repeat} {took:.1f}us acquires {_acquires(d / 'ledger') - before} vault {len(os.read(fd, 64))}/15"
            )
            os.write(fd, b"+" * 15)


def _acquires(ledger):
    lines = ledger.read_text().splitlines() if ledger.exists() else []
    return sum(json.loads(line).get("event") == "acquire" for line in lines if line.strip())


def mutate(name):
    path, old, new, target = MUTATIONS[name]
    src = REPO / path
    copy = pathlib.Path(tempfile.mkdtemp()) / src.name
    shutil.copy2(src, copy)
    text = src.read_text()
    assert text.count(old) == 1, f"{name}: {text.count(old)} matches"
    src.write_text(text.replace(old, new))
    try:
        run = [sys.executable, "-m", "pytest", "-n", "1", "-q", "-p", "no:cacheprovider", GUARD, "-k", target]
        out = subprocess.run(
            run, cwd=REPO, capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        )
        print(f"{name:28} {out.stdout.strip().splitlines()[-1]}", flush=True)
    finally:
        shutil.copy2(copy, src)


if __name__ == "__main__":
    command, *rest = sys.argv[1:] or ["arms"]
    if command == "repro":
        repro(rest[0], int(rest[1]), *rest[2:])
    elif command == "tokens":
        tokens()
    elif command == "mutate":
        for each in rest or sorted(MUTATIONS):
            mutate(each)
    else:
        for idle in (True, False):
            for each in ("ceiling", "widen", "adaptive"):
                arm(each, idle)
