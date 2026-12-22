"""UX-2551: a noexec temp dir, a bwrap that is missing or refused, ARM without `/nix` and a cgroup nobody can cap are
findings with a remedy before the first build or wipe; a host without the fault is not refused."""

import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from tools import bga_doctor, host_preflight, owner_reading

ROOT = Path(__file__).resolve().parents[2]
ARMS = "examples/11-serial-giant/graviton_arms.sh"
GATE = "examples/20-forced-width/arms.sh"
CALIBRATE = "examples/11-serial-giant/calibrate_width.py"

#: A noexec tmpfs on `$1`, then the rest of the argv.
NOEXEC = 'mount -t tmpfs -o noexec,mode=1777 none "$1" && shift && exec "$@"'


def _mounts():
    argv = ["unshare", "-Urm", "sh", "-c", NOEXEC, "sh", "/mnt", "true"]
    return shutil.which("unshare") and subprocess.run(argv, capture_output=True).returncode == 0


needs_mount = pytest.mark.skipif(
    not _mounts(), reason="this host refuses an unprivileged user namespace (unshare -Urm)"
)


def _noexec(temp, argv, **kw):
    env = {**os.environ, "TMPDIR": str(temp), "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("BGA_TOKEN", None)
    argv = ["unshare", "-Urm", "sh", "-c", NOEXEC, "sh", str(temp), *argv]
    return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=120, **kw)


@needs_mount
def test_the_doctor_warns_of_a_noexec_temp_dir(tmp_path):
    done = _noexec(tmp_path, [sys.executable, "-m", "tools.bga_doctor"], cwd=ROOT)
    assert f"[warn] tmpdir-executable: nothing runs from the temp dir {tmp_path}: Permission denied" in done.stdout
    assert "-> point TMPDIR at" in done.stdout


@needs_mount
def test_the_owner_reading_refuses_a_noexec_temp_dir_the_caller_chose(tmp_path):
    ask = "from tools import owner_reading as o; print([c for c in o.prerequisites() if not c['ok'] and c['id'] == 'tmpdir'])"
    done = _noexec(tmp_path, [sys.executable, "-c", ask], cwd=ROOT)
    assert "nothing runs from the temp dir" in done.stdout and "point TMPDIR at" in done.stdout, done


@needs_mount
def test_the_jobserver_doctor_names_the_temp_dir_and_not_a_traceback(tmp_path):
    main = "import sys; from bga.cli import main; sys.exit(main())"
    done = _noexec(tmp_path, [sys.executable, "-c", main, "jobserver", "doctor"], cwd=ROOT)
    if "no bga-token helper" in done.stderr:
        pytest.fail(done.stderr)
    assert done.returncode == 2 and "Traceback" not in done.stderr
    assert re.search(r"Error: \S+/bga-token would not run: Permission denied\. Point TMPDIR at", done.stderr), (
        done.stderr
    )


@needs_mount
def test_an_experiment_that_runs_nothing_from_the_temp_dir_is_not_refused_a_noexec_one(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "temp").mkdir()
    (tmp_path / "bin/bwrap").write_text("#!/bin/sh\n")
    (tmp_path / "bin/bwrap").chmod(0o755)
    path = ["env", f"PATH={tmp_path}/bin:{os.environ['PATH']}"]
    argv = [*path, sys.executable, "-m", "tools.host_preflight", "examples/11-serial-giant"]
    done = _noexec(tmp_path / "temp", argv, cwd=ROOT)
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


@pytest.mark.parametrize("script", ["examples/11-serial-giant/graviton_arms.sh", "examples/20-forced-width/arms.sh"])
def test_a_script_reached_through_a_link_finds_the_check(tmp_path, script):
    (tmp_path / "gate").symlink_to((ROOT / script).parent)
    env = {"PATH": f"{pathlib.Path(sys.executable).parent}:/usr/bin:/bin", "PYTHONSAFEPATH": "1", "OUT": str(tmp_path)}
    env["PATH"] = f"{tmp_path}/bin:{env['PATH']}"
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/bwrap").write_text("#!/bin/sh\necho no sandbox here >&2; exit 1\n")
    (tmp_path / "bin/bwrap").chmod(0o755)
    argv = ["sh", str(tmp_path / "gate" / pathlib.Path(script).name), "diag"]
    done = subprocess.run(argv, env=env, cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == 3 and "Nothing was built or removed." in done.stderr, done


def test_only_a_failed_check_refuses_and_the_projects_own_directory_is_one(tmp_path, monkeypatch, capsys):
    def one(status):
        return bga_doctor._check("x", status, "said")

    monkeypatch.setattr(host_preflight, "check_bwrap", lambda: one(bga_doctor.WARN))
    assert host_preflight.findings(str(tmp_path)) == []
    monkeypatch.setattr(host_preflight, "check_scratch", lambda project: [one(bga_doctor.FAIL)])
    assert host_preflight.main([str(tmp_path)]) == 3
    with pytest.raises(SystemExit):
        host_preflight.main([str(tmp_path / "gone")])
    assert "no directory" in capsys.readouterr().err


def test_a_named_helper_that_will_not_run_is_not_blamed_on_the_temp_dir(tmp_path):
    (tmp_path / "helper").write_bytes(b"\x00")
    (tmp_path / "helper").chmod(0o755)
    main = "import sys; from bga.cli import main; sys.exit(main())"
    argv = [sys.executable, "-c", main, "jobserver", "doctor", "--helper", str(tmp_path / "helper")]
    done = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 2 and "would not run" in done.stderr and "TMPDIR" not in done.stderr, done


def test_a_temp_dir_that_runs_programs_is_ok_everywhere(tmp_path, monkeypatch):
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    assert host_preflight.temp_dir(str(tmp_path))["status"] == "ok"
    assert [c for c in owner_reading.prerequisites() if c["id"] == "tmpdir"][0]["ok"]
    monkeypatch.setattr(tempfile, "tempdir", None)  # python keeps its first answer
    assert bga_doctor.check_temp_dir()["status"] == "ok"
    assert list(tmp_path.iterdir()) == []
    assert "No such file" in host_preflight.runs_from(str(tmp_path / "gone"))


BWRAPS = {"refused": "#!/bin/sh\necho 'bwrap: setting up uid map: Permission denied' >&2\nexit 1\n", "missing": None}


@pytest.mark.parametrize("bwrap", BWRAPS)
@pytest.mark.parametrize("script", [ARMS, GATE, CALIBRATE])
def test_an_experiment_without_bwrap_stops_before_it_builds_or_writes(tmp_path, script, bwrap):
    """PATH is this directory alone, so a host's own bwrap answers nothing."""
    tools, out = tmp_path / "bin", tmp_path / "out"
    tools.mkdir()
    out.mkdir()
    for name in ("sh", "dirname", "python3", "nproc", "seq", "awk", "date", "mkdir", "rm", "env"):
        (tools / name).symlink_to(sys.executable if name == "python3" else shutil.which(name))
    for name in ("bga", "bst"):
        (tools / name).write_text(f"#!/bin/sh\necho started >> {tmp_path}/builds\n")
        (tools / name).chmod(0o755)
    if BWRAPS[bwrap]:
        (tools / "bwrap").write_text(BWRAPS[bwrap])
        (tools / "bwrap").chmod(0o755)
    clone = tmp_path / "clone"
    for tree in (Path(script).parent, Path("examples/own_cache.sh"), Path("tools"), Path("bga")):
        (clone / tree).parent.mkdir(parents=True, exist_ok=True)
        copy = shutil.copytree if (ROOT / tree).is_dir() else shutil.copy2
        copy(ROOT / tree, clone / tree, **({"symlinks": True} if (ROOT / tree).is_dir() else {}))
    (clone / "examples/20-forced-width/files/toolchain").mkdir(parents=True, exist_ok=True)
    argv = (
        [sys.executable, clone / script, clone / Path(script).parent, "1", "2"]
        if script == CALIBRATE
        else ["sh", clone / script, "pairs"]
    )
    env = {
        "PATH": str(tools),
        "OUT": str(out),
        "HOME": str(tmp_path),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(clone),
    }
    done = subprocess.run(argv, env=env, cwd=tmp_path, capture_output=True, text=True, timeout=120)
    assert done.returncode == 3, done.stderr
    want = "bwrap failed to build a sandbox" if bwrap == "refused" else "bwrap is not on PATH"
    assert want in done.stderr and "Nothing was built or removed." in done.stderr
    assert not (tmp_path / "builds").exists() and list(out.iterdir()) == []


@pytest.mark.parametrize(
    "machine, there, buildbox, asked",
    [
        ("x86_64", False, None, 0),
        ("aarch64", False, None, 1),
        ("aarch64", True, None, 0),
        ("aarch64", False, "/bin/x", 0),
    ],
)
def test_nix_is_asked_of_an_arm_host_with_no_buildbox(tmp_path, monkeypatch, machine, there, buildbox, asked):
    monkeypatch.setattr(host_preflight.platform, "machine", lambda: machine)
    monkeypatch.setattr(host_preflight.shutil, "which", lambda name: buildbox)
    root = tmp_path / "nix"
    if there:
        root.mkdir()
    found = host_preflight.nix_store(str(root))
    assert len(found) == asked and all(f"sudo mkdir -p {root}" in c["remedy"] for c in found)


#: `sudo -n CMD`: logged, refused when it matches $REFUSED, and `rmdir` drops the files a real cgroup drops itself.
CGROUP_SUDO = """#!/bin/sh
shift; echo "$*" >> "$SUDO_LOG"
case "$*" in $REFUSED) echo "refused: Read-only file system" >&2; exit 1 ;; esac
[ "$1" != rmdir ] || rm -f "$2/memory.max" "$2/cgroup.procs"
exec "$@"
"""


@pytest.fixture
def cgroup(tmp_path, monkeypatch):
    """A directory standing for the cgroup v2 root, and a `sudo` that writes there."""
    root, tools = tmp_path / "cgroup", tmp_path / "bin"
    root.mkdir()
    tools.mkdir()
    (tools / "sudo").write_text(CGROUP_SUDO)
    (tools / "sudo").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
    monkeypatch.setenv("SUDO_LOG", str(tmp_path / "sudo.log"))
    monkeypatch.setenv("REFUSED", "")
    (root / "cgroup.controllers").write_text("cpu memory")
    (root / "cgroup.subtree_control").write_text("cpu")
    return root


@pytest.mark.parametrize("refused", ["*", "tee*subtree_control", "mkdir*", "tee*memory.max", "tee*cgroup.procs"])
def test_a_cap_that_cannot_be_set_is_refused_and_undone(cgroup, monkeypatch, refused):
    monkeypatch.setenv("REFUSED", refused)
    check = host_preflight.memory_cgroup(str(cgroup))
    assert check["status"] == "fail" and "Read-only file system" in check["summary"]
    assert not list(cgroup.glob("bga-cap*"))
    assert (cgroup / "cgroup.subtree_control").read_text() in ("cpu", "-memory")


@pytest.mark.parametrize("enabled", [True, False])
def test_a_cap_that_can_be_set_passes_and_leaves_nothing(cgroup, enabled):
    control = cgroup / "cgroup.subtree_control"
    control.write_text("cpu memory" if enabled else "cpu")
    assert host_preflight.memory_cgroup(str(cgroup))["status"] == "ok"
    said = (cgroup.parent / "sudo.log").read_text()
    assert [word in said for word in ("mkdir", "memory.max", "cgroup.procs", "rmdir")] == [True] * 4
    assert not list(cgroup.glob("bga-cap*"))
    assert control.read_text() == ("cpu memory" if enabled else "-memory")


@pytest.mark.parametrize("controllers", ["cpu", None])
def test_a_host_with_no_memory_controller_is_refused(cgroup, controllers):
    (cgroup / "cgroup.controllers").unlink()
    if controllers:
        (cgroup / "cgroup.controllers").write_text(controllers)
    assert host_preflight.memory_cgroup(str(cgroup))["status"] == "fail"
    assert not (cgroup.parent / "sudo.log").exists()


@pytest.mark.parametrize("refused", ["", "mkdir*", "tee*memory.max", "tee*cgroup.procs"])
def test_the_capped_mode_stops_when_its_cap_is_not_set(cgroup, monkeypatch, refused):
    script = (ROOT / ARMS).read_text()
    block = re.search(r'^if \[ "\$MODE" = memcap \]; then  # this shell.*?^fi$', script, re.M | re.S).group()
    block = block.replace("/sys/fs/cgroup", str(cgroup))
    monkeypatch.setenv("REFUSED", refused)
    done = subprocess.run(
        ["bash", "-c", f"set -eu\n{block}\necho built"],
        env={**os.environ, "MODE": "memcap"},
        capture_output=True,
        text=True,
    )
    assert (done.returncode != 0, "built\n" in done.stdout) == (bool(refused), not refused), done.stderr
    assert not refused or "no 20G cap could be set" in done.stderr


def test_only_the_capped_mode_asks_for_the_cgroup(monkeypatch):
    monkeypatch.setattr(host_preflight, "check_bwrap", lambda: {"status": "ok"})
    monkeypatch.setattr(host_preflight, "check_scratch", lambda project: [])
    monkeypatch.setattr(host_preflight, "nix_store", list)
    monkeypatch.setattr(host_preflight, "memory_cgroup", lambda: {"status": "fail", "id": "memory-cgroup"})
    assert host_preflight.findings(".") == []
    assert [c["id"] for c in host_preflight.findings(".", capped=True)] == ["memory-cgroup"]
    assert re.search(r'"\$MODE" != memcap \] \|\| echo --memory-cgroup', (ROOT / ARMS).read_text())
