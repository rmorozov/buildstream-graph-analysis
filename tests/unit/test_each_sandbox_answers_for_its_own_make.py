"""UX-3360: a sandbox's make decides its own auth and names itself on its own decision row, whatever ran before it
under the same build root. The shim over a stand-in bwrap; the rows copied out as the tracer does."""

import json
import os

import pytest

from tests.shim_stand_in import Capture, tool_dir
from tools import bst_native_build_tracer as tracer

SHARED = "/buildstream-build"
STYLE = {"4.3": "fd", "4.4.1": "fifo"}


def _make(where, version, log=None):
    """A PATH whose `make` answers `version`, or has none; `log` takes a line per time it is asked."""
    tools = {}
    if version:
        fake = where.parent / f"make-{where.name}"
        said = f"echo asked >> {log}\n" if log else ""
        fake.write_text(f"#!/bin/sh\n{said}echo GNU Make {version}\necho Built for x\n")
        fake.chmod(0o755)
        tools["make"] = fake
    return tool_dir(where, tools)


def _rows(capture, tmp_path):
    out = tmp_path / "copied.jsonl"
    tracer.write_decisions_with_sandbox_make(str(capture.decisions), str(out))
    return tracer.read_jobserver_decisions(str(out))


def _handed(done):
    flags = next((line for line in done.stdout.splitlines() if line.startswith("MAKEFLAGS=")), "")
    return "path" if "auth=fifo:" in flags else "pair" if "auth=" in flags else None


@pytest.mark.parametrize("roots", [(SHARED, SHARED), ("/buildstream/p/x/y.bst", "/buildstream/p/x_y.bst"),
                                   ("/buildstream/p/a.bst", "/buildstream/q/a.bst")])  # fmt: skip
@pytest.mark.parametrize("versions", [("4.3", "4.4.1"), ("4.4.1", "4.3")])
@pytest.mark.parametrize(
    "style,composed,old", [("fifo", "JOBS", None), ("fd", "JOBS", None), ("fd", "MAKEFLAGS", "pair")]
)
def test_two_makes_each_get_their_own_style_and_row(tmp_path, roots, versions, style, composed, old):
    capture = Capture(tmp_path / "capture", style=style)
    seen = []
    for at, (root, version) in enumerate(zip(roots, versions)):
        done = capture.run("env", _make(tmp_path / f"bin{at}", version), root, **{composed: "-j4"})
        assert done.returncode == 0, done.stderr
        seen.append(_handed(done))
    capture.close()
    rows = _rows(capture, tmp_path)
    assert seen == ["path" if version == "4.4.1" else old for version in versions]
    assert [row["sandbox_make"] for row in rows] == [f"GNU Make {version}" for version in versions]
    assert [row["auth_style"] for row in rows] == [STYLE[version] for version in versions]


def test_a_wheel_after_an_old_make_is_not_called_scrubbed(tmp_path):
    """The Motivation's own case: no make in the wheel's sandbox, make 4.3 in the one before it."""
    capture = Capture(tmp_path / "capture")
    capture.run("env", _make(tmp_path / "old", "4.3"), SHARED, JOBS="-j4")
    plugin = (
        "true || python -m build --no-isolation --wheel --outdir d . || python -m installer d/*.whl --destdir i; env"
    )
    done = capture.run(plugin, _make(tmp_path / "none", None), SHARED)
    capture.close()
    assert "CARGO_MAKEFLAGS=--jobserver-auth=fifo:" in done.stdout
    _old, wheel = _rows(capture, tmp_path)
    assert wheel["policy"] == "pyproject"
    assert "sandbox_make" not in wheel and "auth_style" not in wheel
    assert tracer.lto_preflight_warnings([wheel]) == []


@pytest.mark.parametrize("composed", [{"MAKEFLAGS": "-j1"}, {}], ids=["pinned", "no promise"])
def test_a_make_never_asked_is_not_named(tmp_path, composed):
    asked = tmp_path / "asked"
    capture = Capture(tmp_path / "capture")
    capture.run("true", _make(tmp_path / "bin", "4.3", asked), SHARED, **composed)
    capture.close()
    (row,) = _rows(capture, tmp_path)
    assert "sandbox_make" not in row and not asked.exists()


def test_one_sandbox_asks_once_and_leaves_no_file(tmp_path):
    """The style's reader and the auth's are two; a cargo beside make 4.3 takes both."""
    asked = tmp_path / "asked"
    capture = Capture(tmp_path / "capture", kinds={"p.bst": "cargo"})
    for at in range(2):
        capture.run("true", _make(tmp_path / f"bin{at}", "4.3", asked))
    capture.close()
    assert asked.read_text().split() == ["asked"] * 2, "once for each sandbox"
    assert not [name for name in os.listdir(capture.bind) if name.startswith("make_probe")]


def test_the_row_is_on_the_log_before_the_sandbox_runs(tmp_path):
    capture = Capture(tmp_path / "capture")
    done = capture.run(f"cat {capture.decisions}", _make(tmp_path / "bin", "4.3"), SHARED, JOBS="-j4")
    capture.close()
    (row,) = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    assert row["sandbox_make"] == "GNU Make 4.3" and row["pid"] and row["nonce"]


def test_a_capture_that_injects_nothing_still_has_its_row(tmp_path):
    capture = Capture(tmp_path / "capture", BST_TRACE_NO_INJECT="1")
    done = capture.run("env", _make(tmp_path / "bin", "4.3"), SHARED, JOBS="-j4")
    capture.close()
    (row,) = _rows(capture, tmp_path)
    assert "auth=" not in done.stdout and row["sandbox_make"] == "GNU Make 4.3"


def test_a_make_in_another_charset_ends_no_build(tmp_path):
    bin_dir = _make(tmp_path / "bin", "4.3")
    (tmp_path / "make-bin").write_bytes(b"#!/bin/sh\necho GNU Make 4.4.1\necho f\xfcr x86\n")
    capture = Capture(tmp_path / "capture")
    done = capture.run("env", bin_dir, SHARED, JOBS="-j4")
    capture.close()
    assert done.returncode == 0 and _handed(done) == "path", done.stderr
    assert _rows(capture, tmp_path)[0]["sandbox_make"] == "GNU Make 4.4.1"
