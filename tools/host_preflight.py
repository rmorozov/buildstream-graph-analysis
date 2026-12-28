"""UX-2551: what an experiment needs of the host, asked before it builds or wipes anything.

    python3 -m tools.host_preflight [--memory-cgroup] PROJECT

Prints one finding a fault, with its remedy, and exits 3; silent and 0 on a host that has everything. `/nix` is asked
for on ARM alone, and only where BuildStream finds no `buildbox-casd` of its own: x86_64's wheel bundles one.
"""

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tempfile

from .bga_doctor import FAIL, OK, _check, check_bwrap, check_scratch

CGROUP_ROOT = "/sys/fs/cgroup"


def runs_from(directory: str) -> str:
    """'' when a program written to `directory` runs, else the reason it does not."""
    try:
        with tempfile.TemporaryDirectory(prefix="bga-exec-", dir=directory) as scratch:
            probe = os.path.join(scratch, "probe")
            with open(probe, "w", encoding="utf-8") as handle:
                handle.write("#!/bin/sh\nexit 0\n")
            os.chmod(probe, 0o700)
            subprocess.run([probe], check=True, timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        return getattr(error, "strerror", None) or str(error)
    return ""


def temp_dir(directory: str, status: str = FAIL) -> dict:
    """The temp dir a helper is built in and run from; `status` is what a refusal is worth to the asker."""
    why = runs_from(directory)
    if not why:
        return _check("tmpdir-executable", OK, f"a program runs from the temp dir {directory}")
    remedy = "point TMPDIR at a directory on a mount with exec, such as TMPDIR=$PWD/.tmp (create it first)"
    return _check("tmpdir-executable", status, f"nothing runs from the temp dir {directory}: {why}", remedy)


def nix_store(root: str = "/nix") -> list:
    """ARM's BuildStream wheel carries no buildbox; `tools/nix_buildbox.py` stages one under `/nix`."""
    if platform.machine() != "aarch64" or os.path.isdir(root) or shutil.which("buildbox-casd"):
        return []
    remedy = f'sudo mkdir -p {root} && sudo chown "$(id -u):$(id -g)" {root}, then python3 -m tools.nix_buildbox /'
    return [_check("nix", FAIL, f"no buildbox-casd on PATH and no {root} to stage one in (ARM)", remedy)]


def _sudo(*argv: str, text: str = "") -> None:
    subprocess.run(["sudo", "-n", *argv], input=text, text=True, check=True, capture_output=True, timeout=30)


def _try_the_cap(root: str) -> None:
    """The steps of `graviton_arms.sh memcap` on a cgroup of its own, a `sleep` in it, all undone; raises what fails."""
    probe, control = os.path.join(root, f"bga-cap-probe-{os.getpid()}"), os.path.join(root, "cgroup.subtree_control")
    with open(control, encoding="utf-8") as handle:
        enabled = "memory" in handle.read().split()
    if not enabled:
        _sudo("tee", control, text="+memory")
    try:
        _sudo("mkdir", probe)
        try:
            _sudo("tee", os.path.join(probe, "memory.max"), text="20G")
            with subprocess.Popen(["sleep", "60"]) as member:
                try:
                    _sudo("tee", os.path.join(probe, "cgroup.procs"), text=str(member.pid))
                finally:
                    member.kill()
        finally:
            _sudo("rmdir", probe)
    finally:
        if not enabled:
            _sudo("tee", control, text="-memory")


def memory_cgroup(root: str = CGROUP_ROOT) -> dict:
    """A cgroup v2 this run can cap with `sudo -n`, as `graviton_arms.sh memcap` does; uncapped it reads the host."""
    remedy = "run it on a host whose cgroup v2 `sudo -n` can write to, or take another mode"
    try:
        with open(os.path.join(root, "cgroup.controllers"), encoding="utf-8") as handle:
            if "memory" not in handle.read().split():
                return _check("memory-cgroup", FAIL, f"{root} has no memory controller", remedy)
        _try_the_cap(root)
    except (OSError, subprocess.SubprocessError) as error:
        why = (getattr(error, "stderr", None) or str(error)).strip()
        return _check("memory-cgroup", FAIL, f"no memory cap can be set under {root}: {why}", remedy)
    return _check("memory-cgroup", OK, f"a memory cap was set under {root} and removed")


def findings(project: str, capped: bool = False) -> list:
    checks = [check_bwrap(), *check_scratch(project), *nix_store()]
    if capped:
        checks.append(memory_cgroup())
    return [check for check in checks if check["status"] == FAIL]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("project", help="the project it builds: bga runs its shim from the project's .bga/tmp")
    parser.add_argument("--memory-cgroup", action="store_true", help="the mode caps its memory in a cgroup")
    args = parser.parse_args(argv)
    if not os.path.isdir(args.project):
        parser.error(f"no directory {args.project}")
    found = findings(args.project, args.memory_cgroup)
    for check in found:
        print(f"{check['id']}: {check['summary']}", *check["detail"], sep="\n  ", file=sys.stderr)
        if check["remedy"]:
            print(f"  -> {check['remedy']}", file=sys.stderr)
    if found:
        print("Nothing was built or removed.", file=sys.stderr)
    return 3 if found else 0


if __name__ == "__main__":
    sys.exit(main())
