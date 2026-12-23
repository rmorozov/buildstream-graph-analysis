"""UX-2633, UX-2684: a samples file the capture could not open or write whole is named, in `lost_records` and on stderr,
with exit 1 after a finished build, and rows another build left there are never read as this one's."""

import json
import resource
import shutil
import signal
import subprocess

import pytest

from tests.capture_cells import Cell

FLAGS = ("--cpu-samples", "--host-samples")
OLD = [{"pid": 7, "element": "old.bst", "t": 1.0 + n, "cpu_us": n * 1000000} for n in range(3)]
OLD.append({"daemon_pid": 8, "start": 1, "daemon": "buildbox-fuse", "view": "", "cpu_us": 2110000, "unread_us": 0})
OLD.append({"daemon_reads": 3, "mean_gap_us": 1, "longest_gap_us": 1, "longest_find_gap_us": 1, "read_faults": 0})

#: `path` refused as the file system does it: at the `open`, at write `after`, or, as NFS, at the `close` alone.
REFUSE = """
real_open = open
class Refusing:
    def __init__(self, to, after): self.to, self.left = to, after
    def write(self, text):
        self.left -= 1
        if self.left < 0: raise OSError(errno.ENOSPC, "No space left on device")
        return self.to.write(text)
    def flush(self): self.to.flush()
    def close(self):
        self.to.close()
        if {how!r} == "close": raise OSError(errno.EDQUOT, "Disk quota exceeded")
def opened(path, mode="r", **more):
    if path == {path!r} and mode == "w":
        if {how!r} == "open": raise OSError(errno.EROFS, "Read-only file system", path)
        return Refusing(real_open(path, mode, **more), {after})
    return real_open(path, mode, **more)
t.open = opened
"""
KEEP = "t._discard = lambda _path: None\n"
READ_ONLY = 'mount --bind "$1" "$1" && mount -o remount,ro,bind "$1" && shift && exec "$@"'
FULL = 'mount -t tmpfs -o size=4k none "$1" && shift && exec "$@"'


def _may_mount() -> bool:
    argv = ["unshare", "-Urm", "sh", "-c", FULL, "sh", "/mnt", "true"]
    return bool(shutil.which("unshare")) and subprocess.run(argv, capture_output=True).returncode == 0


needs_mount = pytest.mark.skipif(
    not _may_mount(), reason="this host refuses an unprivileged user namespace (unshare -Urm)"
)


def _cell(tmp_path, flag, how=None, after=10**6, seconds="0.4", keep=False) -> tuple:
    path = tmp_path / "samples" / "old.jsonl"
    path.parent.mkdir()
    path.write_text("".join(json.dumps(row) + "\n" for row in OLD))
    patch = REFUSE.format(how=how, path=str(path), after=after) + KEEP * keep if how else ""
    return Cell(tmp_path, patch=patch, extra=(flag, str(path)), CELL_SECONDS=seconds), path


def _read_back(report: dict) -> list:
    """What of `OLD` the report holds."""
    return [old for old in ("old.bst", "2110000") if old in json.dumps(report.get("cpu_time"))]


def _names_it(cell, path, why) -> dict:
    report = json.loads(cell.out.read_text())
    assert [name for name in report["lost_records"] if "old.jsonl" in str(name)], report["lost_records"]
    [line] = [line for line in cell.said().splitlines() if str(path) in line]
    assert "lost" in line and why in line, line
    return report


@pytest.mark.parametrize("flag", FLAGS)
@pytest.mark.parametrize("keep", [False, True], ids=["replaceable", "in place for good"])
def test_a_file_that_cannot_be_opened_is_named_and_not_read(tmp_path, flag, keep):
    cell, path = _cell(tmp_path, flag, "open", keep=keep)
    with cell:
        cell.start()
        assert cell.wait() == 1 and cell.ended() == "completed"
        assert not _read_back(_names_it(cell, path, "Read-only file system"))
        assert path.exists() == keep, "`bga analyze` would read it by its place"


@pytest.mark.parametrize("flag", FLAGS)
@pytest.mark.parametrize(
    "how, after, why", [("write", 0, "No space"), ("write", 2, "No space"), ("close", 99, "quota")]
)
def test_a_write_refused_at_any_moment_is_named(tmp_path, flag, how, after, why):
    cell, path = _cell(tmp_path, flag, how, after, seconds="2.5")
    with cell:
        cell.start()
        assert cell.wait() == 1 and cell.ended() == "completed"
        _names_it(cell, path, why)
        assert path.exists() and "old.bst" not in path.read_text(), "what landed is this build's"


@pytest.mark.parametrize("flag", FLAGS)
def test_an_interrupted_capture_names_it_too(tmp_path, flag):
    cell, path = _cell(tmp_path, flag, "open", seconds="60")
    with cell:
        cell.start()
        cell.built()
        cell.kill(signal.SIGINT)
        assert cell.wait() == 128 + signal.SIGINT
        assert str(path) in cell.said() and "Read-only file system" in cell.said()


@pytest.mark.parametrize("flag", FLAGS)
def test_a_file_written_whole_costs_nothing(tmp_path, flag):
    cell, path = _cell(tmp_path, flag)
    with cell:
        cell.start()
        assert cell.wait() == 0
        assert not json.loads(cell.out.read_text()).get("lost_records")
        assert "old.bst" not in path.read_text() and path.stat().st_size


def test_a_device_is_never_read_back(tmp_path):
    """`/dev/full` read for the report never ends."""
    cell, _path = _cell(tmp_path, "--cpu-samples")
    cell.argv[cell.argv.index("--cpu-samples") + 1] = "/dev/full"
    with cell:
        cell.start(preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (3 << 30, 3 << 30)))
        assert cell.wait() == 1 and "/dev/full" in cell.said()
        assert json.loads(cell.out.read_text())["lost_records"]


@needs_mount
@pytest.mark.parametrize("flag", FLAGS)
def test_a_real_read_only_mount(tmp_path, flag):
    cell, path = _cell(tmp_path, flag)
    cell.argv = ["unshare", "-Urm", "sh", "-c", READ_ONLY, "sh", str(path.parent), *cell.argv]
    with cell:
        cell.start()
        assert cell.wait() == 1, cell.said()
        assert not _read_back(_names_it(cell, path, "Read-only file system"))
        assert "old.bst" in path.read_text()


@needs_mount
@pytest.mark.parametrize("flag", FLAGS)
def test_a_real_full_disk(tmp_path, flag):
    cell, path = _cell(tmp_path, flag)
    fill = 'mount -t tmpfs -o size=4k none "$1" && head -c 4096 /dev/zero > "$1/fill"; shift && exec "$@"'
    cell.argv = ["unshare", "-Urm", "sh", "-c", fill, "sh", str(path.parent), *cell.argv]
    with cell:
        cell.start()
        assert cell.wait() == 1, cell.said()
        _names_it(cell, path, "No space left on device")
