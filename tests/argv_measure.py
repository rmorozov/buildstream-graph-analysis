#!/usr/bin/env python3
"""UX-1554's readings, rerunnable (`python3 tests/argv_measure.py ...`); `BGA_TREE=<checkout>` measures another tree.

`repro FLAGS [TOP]`: an fd pool of 3 tokens (P = 4), the wrappers and pinned make 4.4.1, the tree's hook preloaded,
`TOP` (default `make -j8`) whose recipe runs `$(MAKE) FLAGS -f Inner.mk` over 12 one-slot tools; prints the escapes
`read_jobserver_escapes` names and the most tools at once (their own start/end log). `pad SPELLING...`: a FIFO pool
of 4, `make SPELLING` over 8 tools under `adaptive`: peak, relay rows, make's reset and exit. `stack`: the smallest
thread stack (256-byte bisection) on which a thread calling `exit` runs the hook's END record. `mutate`: each
`MUTATIONS` entry from a copy, the guard at `-n 1`, restored from the copy.
"""

import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

TREE = pathlib.Path(os.environ.get("BGA_TREE") or pathlib.Path(__file__).resolve().parents[1]).resolve()
sys.path[:0] = [str(TREE), str(TREE / "tests"), str(TREE / "tests" / "unit")]

GUARD = "tests/unit/test_a_relayed_make_is_no_escape_whatever_its_argv_holds.py"
H, P, SH = (
    "tools/native_trace/hook.c",
    "tools/native_trace/pool_escapes.py",
    "tools/jobserver/client/wrappers/_common.sh",
)
#: name -> [(file, text, its mutation)]
MUTATIONS = {
    "hook-joins-on-space": [(H, "int escaped = c <= ' ' ||", "int escaped = c < ' ' ||")],
    "reader-splits-on-whitespace": [
        (P, "    if framing not in FRAMED:\n        return cmd.split()", "    if True:\n        return cmd.split()")
    ],
    "no-cut-mark": [
        (
            H,
            "            if (at + (size_t)sep + (escaped ? 4 : 1) > cap) {\n                state = ARGV_CUT;",
            "            if (at + (size_t)sep + (escaped ? 4 : 1) > cap) {\n",
        )
    ],
    "escape-split-at-cut": [(H, "(escaped ? 4 : 1) > cap", "1 > cap")],
    "unread-is-whole": [(H, "        return ARGV_UNREAD;", "        return ARGV_WHOLE;")],
    "stack-buffer-back": [
        (
            H,
            "    char line[8192];\n    int head",
            "    volatile char pad[6144];\n    pad[0] = 0;\n    char line[8192];\n    int head",
        )
    ],
    "cut-width-read": [(P, "    if framing in PARTIAL:\n        return None\n", "")],
    "relay-pipe-argv-escapes": [(P, "if not on_relay and is_make(", "if is_make(")],
    "cut-wrapper-not-a-relay": [(P, '(framing == "cut" or isinstance(', "(False or isinstance(")],
    "anonymizer-ignores-framing": [("bga/anonymize.py", "if framing and framing[1] in _FRAMED else", "if False else")],
    "relay-widens": [(SH, '    if [ "$bga_mw" = unlimited ] || [ "$bga_mode" = widen ]; then', "    if true; then")],
}


class _Factory:
    def __init__(self, base):
        self.base = base

    def mktemp(self, name):
        return pathlib.Path(tempfile.mkdtemp(prefix=name, dir=self.base))


def _setup(base):
    import test_a_makes_own_width_is_a_ceiling_inside_the_pool as ceiling

    return ceiling, ceiling.token_fault.build_helper(), ceiling._real_make("4.4.1", _Factory(base))


def _hook(tmp):
    from tools import bst_native_build_tracer as tracer

    out = tmp / "hook.so"
    subprocess.run(
        [shutil.which("cc") or "gcc", "-shared", "-fPIC", "-O2", "-o", str(out), tracer._HOOK_C, "-ldl"], check=True
    )
    return out


def repro(base, flags, top="make -j8"):
    from tests import jobserver_peak
    from tools import bst_native_build_tracer as tracer

    ceiling, helper, make44 = _setup(base)
    tmp = pathlib.Path(tempfile.mkdtemp(dir=base, prefix="run-"))
    work = tmp / "work"
    work.mkdir()
    ceiling._makefile(work, jobs=12)
    (work / "Inner.mk").write_text((work / "Makefile").read_text())
    (work / "Makefile").write_text(f"all:\n\t+$(MAKE) {flags} -f Inner.mk\n")
    fd, auth, fds = ceiling._pool(tmp, "fd")
    env = ceiling._env(tmp, helper, make44, auth, "ceiling")
    env.update(LD_PRELOAD=str(_hook(tmp)), BST_TRACE_LOG=str(tmp / "plane2.log"), BST_TRACE_ELEMENT="relayed.bst")
    done = subprocess.run(["sh", "-c", top], cwd=work, env=env, pass_fds=fds, capture_output=True, text=True)
    os.close(fd)
    escapes = tracer.read_jobserver_escapes(str(tmp / "plane2.log"), str(tmp / "ledger.jsonl")) or {}
    rows = [r for rs in escapes.values() for r in rs]
    log = tmp / "widths.log"
    log.write_text(re.sub(r" ([+-])\d+$", r" \g<1>1", log.read_text(), flags=re.M))
    keys = ("cmd", "width", "width_used", "width_used_source", "foreign_auths")
    for row in rows:
        print("ESCAPE", {k: (row.get(k)[:70] if k == "cmd" else row.get(k)) for k in keys})
    print("rc", done.returncode, "escapes", len(rows), "tools at once", jobserver_peak.peak(log)[0])


def pad(base, spellings):
    from tests import jobserver_peak

    ceiling, helper, make44 = _setup(base)
    for spelling in spellings:
        tmp = pathlib.Path(tempfile.mkdtemp(dir=base, prefix="run-"))
        work = tmp / "work"
        work.mkdir()
        ceiling._makefile(work, jobs=8)
        fd, auth, fds = ceiling._pool(tmp, "fifo")
        env = ceiling._env(tmp, helper, make44, auth, "adaptive")
        env["BGA_WRAPPER_ACQUIRE_MS"] = "50"
        done = subprocess.run(
            ["make", *spelling.split()], cwd=work, env=env, capture_output=True, text=True, timeout=120
        )
        os.close(fd)
        log = tmp / "widths.log"
        peak = jobserver_peak.peak(log)[0] if log.exists() else None
        rows = len(ceiling._relayed(ceiling._rows(tmp / "ledger.jsonl")))
        reset = "reset" if "resetting jobserver" in done.stderr else ""
        print(f"{spelling:14} rc {done.returncode} peak {peak} relay rows {rows} {reset}")


def stack(base):
    tmp = pathlib.Path(tempfile.mkdtemp(dir=base, prefix="stack-"))
    import importlib.util

    path = pathlib.Path(__file__).resolve().parent / "unit" / (GUARD.rsplit("/", 1)[1])
    spec = importlib.util.spec_from_file_location("argv_guard", path)
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    hook, thread = _hook(tmp), guard._program(tmp, guard.THREAD)
    env = {"LD_PRELOAD": str(hook), "BST_TRACE_LOG": str(tmp / "t.log"), "BST_TRACE_ELEMENT": "e.bst"}
    low, high = 16384, 65536
    while high - low > 256:
        mid = (low + high) // 2 // 256 * 256
        ok = subprocess.run([thread, str(mid)], env=env, capture_output=True).returncode == 0
        low, high = (low, mid) if ok else (mid, high)
    print("smallest thread stack", high)


def mutate(names):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for name in names or MUTATIONS:
        saved = {f: (TREE / f).read_text() for f, _, _ in MUTATIONS[name]}
        try:
            for f, text, mutated in MUTATIONS[name]:
                body = (TREE / f).read_text()
                assert body.count(text) == 1, (name, text)
                (TREE / f).write_text(body.replace(text, mutated))
            cmd = [sys.executable, "-m", "pytest", "-n", "1", "-q", "-p", "no:cacheprovider", GUARD]
            out = subprocess.run(cmd, cwd=TREE, env=env, capture_output=True, text=True).stdout
            tail = [
                line.strip("= ")
                for line in out.splitlines()
                if " in " in line and ("passed" in line or "failed" in line)
            ]
            failed = sorted(
                {line.split("::")[1].split(" ")[0][:60] for line in out.splitlines() if line.startswith("FAILED")}
            )
            print(f"{name}: {tail[-1] if tail else out[-200:]} | {failed}", flush=True)
        finally:
            for f, body in saved.items():
                (TREE / f).write_text(body)


def main(argv):
    base = pathlib.Path(tempfile.mkdtemp(prefix="argv-measure-"))
    if argv[:1] == ["repro"]:
        repro(base, *argv[1:3])
    elif argv[:1] == ["pad"]:
        pad(base, argv[1:])
    elif argv[:1] == ["stack"]:
        stack(base)
    elif argv[:1] == ["mutate"]:
        mutate(argv[1:])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
