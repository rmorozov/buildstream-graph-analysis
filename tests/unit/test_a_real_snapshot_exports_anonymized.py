"""UX-2592: a snapshot the tree under test takes of a real build exports with `--anonymize`, jobserver on and off.

The one population no hand-kept list replaces: a key any producer gains is in it the day it is written.
"""

import datetime
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

from bga import anonymize, bundle, run_store
from tests.unit._bst_env import isolated_bst_env
from tests.unit.test_a_jobserver_capture_exports_anonymized import _decoded

REPO = pathlib.Path(__file__).resolve().parents[2]
TOOLCHAIN = REPO / "examples/05-cmake-cpp-toolchain/files/toolchain"
MAKEFILE = "all: a.o b.o c.o\n%.o: %.c\n\tcc -DFALCON_KEY=1 -I/usr/include -c $< -o $@\n"


def _project(where: pathlib.Path) -> pathlib.Path:
    """`toolchain.bst` under two private elements, one running its own `make`."""
    (where / "elements/osprey").mkdir(parents=True)
    shutil.copytree(TOOLCHAIN, where / "files/toolchain", symlinks=True)
    source = where / "files/falcon-src"
    source.mkdir()
    (source / "Makefile").write_text(MAKEFILE)
    for name in "abc":
        (source / f"{name}.c").write_text(f"int falcon_{name}(void) {{ return 1; }}\n")
    (where / "project.conf").write_text("name: acme-falcon\nmin-version: 2.0\nelement-path: elements\n")
    (where / "elements/toolchain.bst").write_text("kind: import\nsources:\n- kind: local\n  path: files/toolchain\n")
    for name, command in (("engine", "make"), ("wide", "make -j3 MAKEFLAGS=")):
        (where / f"elements/osprey/{name}.bst").write_text(
            "kind: manual\nenvironment:\n  MAKEFLAGS: -j%{max-jobs}\ndepends:\n- filename: toolchain.bst\n  type: build\n"
            "sources:\n- kind: local\n  path: files/falcon-src\n"
            f'config:\n  build-commands:\n  - "{command}"\n  install-commands:\n  - "true"\n'
        )
    (where / "elements/all.bst").write_text(
        "kind: stack\ndepends:\n- osprey/engine.bst\n- osprey/wide.bst\n", encoding="utf-8"
    )
    return where


@pytest.mark.bst
@pytest.mark.skipif(
    not (shutil.which("bst") and shutil.which("bwrap") and (shutil.which("cc") or shutil.which("gcc"))),
    reason="bst/bwrap/cc not all found on PATH - see docs/spec/ingestion-pipeline.md",
)
@pytest.mark.skipif(
    not (TOOLCHAIN / "usr/bin").is_dir(),
    reason="examples/05-cmake-cpp-toolchain's toolchain isn't staged - run stage_cpp_toolchain.sh first",
)
@pytest.mark.parametrize("flags", [[], ["--jobserver", "2"]], ids=["off", "jobserver"])
def test_a_snapshot_of_a_real_build_exports_and_names_nothing(flags, tmp_path):
    project = _project(tmp_path / "falcon-project")
    env = isolated_bst_env(tmp_path / "home", PYTHONPATH=str(REPO))
    done = subprocess.run(
        [sys.executable, "-m", "bga.cli", "snapshot", "--project", str(project), "--no-progress", *flags]
        + ["--", "bst", "--no-interactive", "build", "all.bst"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=280,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    [stamp] = os.listdir(run_store.runs_dir(str(project)))
    snapshot = pathlib.Path(run_store.runs_dir(str(project))) / stamp
    report = json.loads((snapshot / "plane2.json").read_text(encoding="utf-8"))
    assert bool(report["jobserver"]) == bool(flags) and report["cpu_time"]["available"], sorted(report)
    pmap = anonymize.PseudonymMap(str(tmp_path / "map.json"))
    path, _manifest = bundle.export_anonymized(
        str(snapshot), bytes(range(32)), pmap, str(tmp_path / "out.tar.gz"), approve=lambda screen: True
    )
    decoded = _decoded(path)
    text = "\n".join([*decoded, *decoded.values()]).lower()
    assert [name for name in ("falcon", "osprey", "acme") if name in text] == []
    day = datetime.datetime.strptime(stamp[:8], "%Y%m%d")
    spelled = [f"{day:{form}}" for form in ("%Y-%m-%d", "%d-%m-%Y", "%Y%m%d", "%a %b %d")]
    assert [d for d in spelled if d.lower() in text] == []
    started = int(json.loads((snapshot / "run/trace.json").read_text(encoding="utf-8"))["spans"][0]["ts_us"]) // 10**6
    assert re.findall(rf"(?:ts|wall)={str(started)[:5]}\d{{5}}", text) == []
    target, _loaded = bundle.load(path, str(tmp_path / "far"))
    assert (pathlib.Path(target) / "plane2.json").is_file()
