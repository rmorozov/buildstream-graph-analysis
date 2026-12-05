"""UX-1658: re-record this fixture - `python3 tests/fixtures/dtlto_link/capture.py` (root, LLVM 22.1.8 at /nix/store).

The 12-module ThinLTO fixture of `tests/dtlto_arms.py` (100 functions a module), linked `-shared` under pinned
GNU make 4.4.1 `-j4` with this tree's hook preloaded, in three arms: `dtlto` (the ld.lld wrapper,
`BST_TRACE_JOBSERVER_LTO=dtlto`), `pin` (the wrapper, jobserver on) and `direct` (`ld.lld` naming `bga-token dtlto`
itself, no wrapper). The pinned lld, clang and make closures (`tools/compat_clients.py`) must sit at /nix/store so
each runs under its own name, as in a sandbox; through the compat shim's loader the hook reads `ld-linux` instead.
Opened-path lines are dropped and local paths rewritten; the START/END lines are otherwise verbatim.
"""

import glob
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
from tests import dtlto_arms, jobserver_peak, token_fault  # noqa: E402
from tools import bst_native_build_tracer as tracer  # noqa: E402

MODULES, FUNCS = 12, 100


def tool(name, binary):
    (found,) = glob.glob(f"/nix/store/*-{name}")
    return f"{found}/bin/{binary}"


def main():
    lld, clang, make = tool("lld-22.1.8", "ld.lld"), tool("clang-22.1.8", "clang"), tool("gnumake-4.4.1", "make")
    token = token_fault.build_helper()
    for arm in ("dtlto", "pin", "direct"):
        work = pathlib.Path(tempfile.mkdtemp(prefix=f"dtlto-{arm}-"))
        hook = work / "hook.so"
        subprocess.run(["cc", "-shared", "-fPIC", "-O2", "-o", hook, tracer._HOOK_C, "-ldl"], check=True)
        (work / "gen.py").write_text(dtlto_arms.GEN)
        subprocess.run([sys.executable, "gen.py", str(MODULES), str(FUNCS)], cwd=work, check=True)
        env = {**os.environ, "CLANG_SPAWN_CC1": "0"}
        flags = ["-O2", "-ffreestanding", "-flto=thin", "-fPIC", "-c"]
        procs = [subprocess.Popen([clang, *flags, f"m{m}.c"], cwd=work, env=env) for m in range(MODULES)]
        assert all(p.wait() == 0 for p in procs)
        farm = work / "farm"
        farm.mkdir()
        (farm / "ld.lld").symlink_to(lld)
        (farm / "clang").symlink_to(clang)
        link = {
            "direct": f"{farm}/ld.lld --thinlto-distributor={token} --thinlto-distributor-arg=dtlto"
            f" --thinlto-remote-compiler={farm}/clang",
        }.get(arm, f"sh {jobserver_peak.WRAPPERS}/ld.lld")
        objs = " ".join(f"m{m}.o" for m in range(MODULES))
        (work / "Makefile").write_text(f"all:\n\t+{link} -shared -o out.so {objs}\n")
        env = jobserver_peak.clean_env([farm])
        env.update(CLANG_SPAWN_CC1="0", BGA_TOKEN=token, LD_PRELOAD=str(hook), BST_TRACE_LOG=str(work / "trace"))
        env.update(BST_TRACE_ELEMENT="app.bst", BST_TRACE_INVOCATION="inv1")
        if arm == "dtlto":
            env["BST_TRACE_JOBSERVER_LTO"] = "dtlto"
        subprocess.run([make, "-j4", "--jobserver-style=fifo"], env=env, cwd=work, check=True)
        lines = [line for line in (work / "trace").read_text().splitlines(True) if line.startswith(("START ", "END "))]
        text = "".join(lines).replace(str(work), "/build").replace(token, "/usr/libexec/bga/bga-token")
        (HERE / f"{arm}.trace").write_text(text.replace(str(jobserver_peak.WRAPPERS), "/usr/libexec/bga/wrappers"))


if __name__ == "__main__":
    main()
