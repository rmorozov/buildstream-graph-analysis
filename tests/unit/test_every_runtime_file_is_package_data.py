"""UX-1347: a non-Python file under a packaged directory ships, or is named as dev-only.

`tools/jobserver/client/wrappers/` was missing from `package-data`, so a
`pip install .` had no wrappers and `--jobserver auto` died in bwrap.
"""

import fnmatch
import os
import pathlib

import tomllib

from tools.bst_native_build_tracer import JOBSERVER_WRAPPERS_DIR

ROOT = pathlib.Path(__file__).resolve().parents[2]

# Under a packaged directory, read only from a checkout.
DEV_ONLY = {
    "tools/dev_run.sh",
    "tools/dev_cloud_setup.sh",
    "tools/vcpu/payload.c",  # UX-2270: the scenario lab is never shipped
    "tools/ci_apt.sh",  # UX-2759: CI's package install, run from the checkout
    "tools/ci_lab_cgroup.sh",  # UX-2275: CI's cgroup wrapper, run from the checkout
}


def _setuptools():
    with open(ROOT / "pyproject.toml", "rb") as f:
        return tomllib.load(f)["tool"]["setuptools"]


def _source_dir(package, package_dir):
    for prefix, src in package_dir.items():
        if package == prefix or package.startswith(prefix + "."):
            return os.path.join(src, *package[len(prefix) :].split(".")[1:])
    return os.path.join(*package.split("."))


def _matches(rel, glob):
    # Per component, so a subdirectory names its own glob instead of riding setuptools' deprecated pickup.
    parts, pattern = rel.split("/"), glob.split("/")
    return len(parts) == len(pattern) and all(fnmatch.fnmatchcase(a, b) for a, b in zip(parts, pattern))


def unshipped(setuptools):
    """Non-.py files under a listed package that no package-data glob of theirs matches."""
    package_dir = setuptools.get("package-dir", {})
    data = setuptools.get("package-data", {})
    sources = {p: _source_dir(p, package_dir) for p in setuptools["packages"]}
    present = sorted(
        {
            str(f.relative_to(ROOT))
            for d in set(sources.values())
            for f in (ROOT / d).rglob("*")
            if f.is_file() and "__pycache__" not in f.parts
        }
    )
    missing = []
    for path in present:
        if path.endswith(".py") or path in DEV_ONLY:
            continue
        # The deepest listed package holding the file owns its globs.
        owner = max((p for p, d in sources.items() if path.startswith(d + "/")), key=lambda p: len(sources[p]))
        rel = os.path.relpath(path, sources[owner])
        if not any(_matches(rel, g) for g in data.get(owner, [])):
            missing.append(path)
    return missing


def test_every_tracked_runtime_file_is_package_data():
    assert unshipped(_setuptools()) == []


def test_the_wrappers_are_shipped_by_their_own_glob():
    setuptools = _setuptools()
    setuptools["package-data"]["bga._tools.jobserver"] = ["client/*.c"]
    wrappers = os.path.relpath(JOBSERVER_WRAPPERS_DIR, ROOT)
    assert f"{wrappers}/ninja" in unshipped(setuptools)
    assert "tools/jobserver/client/wrappers/flto/gcc" in unshipped(setuptools)
    setuptools["package-data"]["bga._tools.jobserver"] = [
        "client/farm/*",
        "client/wrappers/*",
        "client/wrappers/flto/*",
    ]
    assert unshipped(setuptools) == [
        "tools/jobserver/client/jsgate.c",
        "tools/jobserver/client/token.c",
        "tools/jobserver/client/trust.h",
    ]
    setuptools["package-data"]["bga._tools.jobserver"] = [
        "client/*.c",
        "client/*.h",
        "client/farm/*",
        "client/wrappers/*",
    ]
    assert unshipped(setuptools) == [
        "tools/jobserver/client/wrappers/flto/c++",
        "tools/jobserver/client/wrappers/flto/cc",
        "tools/jobserver/client/wrappers/flto/g++",
        "tools/jobserver/client/wrappers/flto/gcc",
    ]
