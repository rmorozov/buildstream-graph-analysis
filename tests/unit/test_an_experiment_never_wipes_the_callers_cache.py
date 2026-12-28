"""UX-2500: the scripts that build cold wipe a cache of their own under `$OUT`; the caller's BuildStream cache and
data, at the defaults or wherever the caller's `XDG_*` point, are neither handed to bst nor removed."""

import os
import re
import subprocess
import sys
from pathlib import Path

import installed_command_sweep as sweep
import pytest

from bga.tools_dispatch import TOOL_ALIASES
from tests.unit.test_a_shipped_program_keeps_to_its_own_directory import BUILDS, PROGRAMS, UNRUN
from tools import owner_reading

ROOT = Path(__file__).resolve().parents[2]
ARMS = ROOT / "examples/11-serial-giant/graviton_arms.sh"
GATE = ROOT / "examples/20-forced-width/arms.sh"
CALIBRATE = ROOT / "examples/11-serial-giant/calibrate_width.py"

#: `bga`, `bst` and `python3` as the scripts call them: log the cache each build is handed, leave a file in it.
BUILD = """#!/bin/sh
echo "$XDG_CACHE_HOME $XDG_DATA_HOME" >> "$SEEN"
mkdir -p "$XDG_CACHE_HOME/buildstream" && touch "$XDG_CACHE_HOME/buildstream/built"
exit ${BUILD_EXIT:-0}
"""


def _caller(tmp_path, xdg):
    """A caller whose cache and data hold one file each; `(env, the two files)`."""
    home, bin_dir = tmp_path / "home", tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("bga", "bst"):
        (bin_dir / name).write_text(BUILD)
        (bin_dir / name).chmod(0o755)
    (bin_dir / "bwrap").write_text("#!/bin/sh\n")  # UX-2551's preflight asks for one
    (bin_dir / "bwrap").chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
    env.update(HOME=str(home), PATH=f"{bin_dir}{os.pathsep}{env['PATH']}", SEEN=str(tmp_path / "seen"))
    env.update(OUT=str(tmp_path / "out"), PYTHONPATH=str(ROOT))
    (tmp_path / "out").mkdir()
    cache, data = home / ".cache", home / ".local/share"
    if xdg:
        cache, data = tmp_path / "mine/cache", tmp_path / "mine/data"
        env.update(XDG_CACHE_HOME=str(cache), XDG_DATA_HOME=str(data))
    kept = [cache / "buildstream/artifact", data / "buildstream/state"]
    for path in kept:
        path.parent.mkdir(parents=True)
        path.write_text("the caller's")
    return env, kept


def _project(tmp_path, script):
    """The script in a copy of its place in the tree, with nothing staged: `.bga` there is the example's own."""
    for path in (ARMS, GATE, ROOT / "examples/own_cache.sh", GATE.parent / "check_gate.py"):
        copy = tmp_path / path.relative_to(ROOT)
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text(path.read_text())
        copy.chmod(0o755)
    (tmp_path / "examples/20-forced-width/files/toolchain").mkdir(parents=True)
    (tmp_path / "tools").symlink_to(ROOT / "tools")
    return tmp_path / script.relative_to(ROOT)


@pytest.mark.parametrize("xdg", [False, True], ids=["defaults", "xdg"])
@pytest.mark.parametrize("build_exit", ["0", "1"], ids=["built", "failed"])
@pytest.mark.parametrize(
    "script, args", [(ARMS, ["pairs"]), (ARMS, ["gate"]), (GATE, []), (CALIBRATE, None)], ids=lambda v: str(v)[-24:]
)
def test_the_callers_cache_survives_and_bst_never_sees_it(tmp_path, script, args, build_exit, xdg):
    env, kept = _caller(tmp_path, xdg)
    env["BUILD_EXIT"] = build_exit
    if args is None:
        argv = [sys.executable, str(script), str(script.parent), "1", "2"]
    else:
        argv = ["sh", str(_project(tmp_path, script)), *args]
    done = subprocess.run(argv, env=env, cwd=tmp_path, capture_output=True, text=True, timeout=120)
    assert [p.read_text() for p in kept] == ["the caller's"] * 2, done.stderr
    assert done.returncode != 2, done.stderr  # UX-2504
    seen = {part for line in (tmp_path / "seen").read_text().splitlines() for part in line.split(" ")}
    assert seen and all(part.startswith(f"{tmp_path}/out/bga-own-cache") for part in seen), seen
    assert not list((tmp_path / "out").glob("bga-own-cache*"))  # $OUT is uploaded, and the cache is up to 20G


#: `bga snapshot` as the overhead leg calls it: the run lands in the project's own `.bga/`.
SNAPSHOT = """
run=.bga/runs/20260101T000000Z; [ "$1" != snapshot ] || { mkdir -p $run; echo \
  '{"process_count": 1, "process_outcomes": [1], "jobserver": true, "jobserver_pool": {"mode": "static"}}' > $run/plane2.json; }
exit 0
"""


def test_the_overhead_leg_reads_the_report_it_found_under_the_project(tmp_path):
    """shares() runs from the repo root, so a report named relative to the project was a FileNotFoundError there."""
    env, _ = _caller(tmp_path, xdg=False)
    for name in ("bga", "bst"):
        (tmp_path / "bin" / name).write_text(BUILD.replace("exit ${BUILD_EXIT:-0}\n", SNAPSHOT))
    argv = ["sh", str(_project(tmp_path, ARMS)), "overhead"]
    done = subprocess.run(argv, env=env, cwd=tmp_path, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and "Traceback" not in done.stderr, done.stderr
    lines = (tmp_path / "out/builds.txt").read_text().splitlines()
    assert len(lines) == 15
    assert all("pool static" in line for line in lines if not line.startswith("none ")), lines


#: A recursive remove naming a home, or an XDG cache or data root the script did not itself set.
WIPES = re.compile(r"rm\s+-\w*r\w*\s[^\n;|&]*(~|\$\{?HOME|\$\{?XDG_)")


def test_no_shipped_script_or_guide_removes_a_path_under_the_callers_home():
    tracked = subprocess.run(
        ["git", "ls-files", "examples", "tools", "tests/*.py", "docs/guides", "README.md"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.split()  # fmt: skip
    texts = {p: (ROOT / p).read_text(errors="replace") for p in tracked if p.endswith((".sh", ".py", ".md"))}
    assert "examples/20-forced-width/arms.sh" in texts
    found = [p for p, text in texts.items() if not p.startswith("tests/unit/") and WIPES.search(text)]
    assert found == []
    assert WIPES.search("rm -rf ~/.cache/buildstream") and WIPES.search('rm -fr "$HOME/.cache"')


@pytest.mark.parametrize("machine, asked", [("x86_64", False), ("aarch64", True)])
def test_only_an_arm_host_is_asked_for_a_writable_nix(monkeypatch, machine, asked):
    monkeypatch.setattr(owner_reading.platform, "machine", lambda: machine)
    assert ("nix" in {check["id"] for check in owner_reading.prerequisites()}) is asked


@pytest.mark.parametrize("chosen", [None, "chosen"])
def test_a_leg_and_the_doctor_run_from_the_clone_not_the_global_tmp(tmp_path, monkeypatch, chosen):
    """The token helper is built in and run from the temp dir, so a noexec /tmp failed the subpool leg (EACCES)."""
    scratch = tmp_path / "clone/.tmp/reading"
    monkeypatch.setattr(owner_reading, "SCRATCH", scratch)
    monkeypatch.delenv("TMPDIR", raising=False)
    if chosen:
        monkeypatch.setenv("TMPDIR", str(tmp_path))
    want = str(tmp_path) if chosen else str(scratch)
    probe = [sys.executable, "-c", "import tempfile; print(tempfile.gettempdir())"]
    leg = owner_reading.Leg("probe", (), 1, probe, ())
    assert owner_reading.run_leg(leg, tmp_path) == (0, f"{want}\n")
    seen = {}
    real = subprocess.CompletedProcess([], 0, '{"checks": []}', "")
    monkeypatch.setattr(owner_reading, "_sh", lambda argv, **kw: seen.update(kw["env"]) or real)
    owner_reading.doctor(tmp_path / "bga-own-cache")
    assert seen["TMPDIR"] == want and seen["XDG_CACHE_HOME"] == str(tmp_path / "bga-own-cache/cache")


def test_the_clones_own_scratch_is_ignored_by_git():
    assert owner_reading.SCRATCH.is_relative_to(ROOT)
    assert subprocess.run(["git", "check-ignore", "-q", str(owner_reading.SCRATCH)], cwd=ROOT).returncode == 0


# --- UX-2550: every program shipped is run by the strace guard, or excused there -------------------------------------


def _shipped():
    listed = subprocess.run(
        ["git", "ls-files", "-s", "examples", "tools"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    for mode, _, _, name in map(str.split, listed.stdout.splitlines()):
        path = Path(name)
        runs = path.suffix == ".sh" or (path.suffix == ".py" and "__main__" in (ROOT / path).read_text())
        shell = path.suffix != ".py" or (ROOT / path).read_text().startswith("#!/bin/sh")
        runs = runs or (mode == "100755" and shell)
        if runs and not path.name.startswith("dev_"):  # those edit this repository, by its developers' hand
            yield name


def _uncovered(shipped):
    modules = {module.replace(".", "/") + ".py": alias for alias, (module, _) in TOOL_ALIASES.items()}
    commands = sweep.documented_commands() | set(BUILDS)
    return [n for n in shipped if n not in PROGRAMS and n not in UNRUN and modules.get(n) not in commands]


def test_every_shipped_program_is_run_by_the_guard_or_excused():
    shipped = set(_shipped())
    assert _uncovered(shipped) == []
    assert _uncovered([*shipped, "tools/new_script.sh"]) == ["tools/new_script.sh"]
    assert sorted((set(PROGRAMS) | set(UNRUN)) - shipped) == [], "a table names a program that is gone"
    assert not set(PROGRAMS) & set(UNRUN)
