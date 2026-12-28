"""UX-3362: a `cargo` element told `CARGO_BUILD_JOBS=1` runs one rustc whatever else its sandbox is handed, and a make
its build script starts keeps the pool. The shim over a stand-in bwrap, a real cargo."""

import json
import os
import shutil

import pytest

from tests import jobserver_peak
from tests.shim_stand_in import Capture, tool_dir
from tests.unit import test_cargo_takes_its_rustc_jobs_from_the_pool as cargo
from tools.jobserver.shim_policy import keep_cargo_at_one, parse_element_max_jobs

pytestmark = pytest.mark.timeout(120)

ONE = {"CARGO_BUILD_JOBS": "1"}
TOKENS = 3
AUTH = "--jobserver-auth=fifo:/x"


def _opts(**composed):
    return [word for pair in composed.items() for word in ("--setenv", *pair)]


@pytest.fixture
def crates(tmp_path):
    """Run eight crates' real cargo in the sandbox of a `kind` element: rustc at once, tokens home, the row."""

    def run(kind, env=None, **composed):
        ws, log, wrapper = tmp_path / "ws", tmp_path / "log", tmp_path / "rustc-wrapper"
        ws.mkdir()
        cargo._workspace(ws)
        log.write_text("")
        wrapper.write_text(cargo.WRAPPER)
        wrapper.chmod(0o755)
        capture = Capture(tmp_path / "capture", tokens=TOKENS, kinds={"p.bst": kind})
        capture.env |= env or {}
        tools = {name: shutil.which(name) for name in ("cargo", "rustc")}
        tools["make"] = jobserver_peak.client("make")
        done = capture.run(
            f"cd {ws}; cargo build --offline --workspace", tool_dir(tmp_path / "bin", tools),
            RUSTC_WRAPPER=str(wrapper), WIDTHS_LOG=str(log), CARGO_HOME=str(tmp_path / "home"), HOME=str(tmp_path),
            RUSTUP_HOME=os.environ.get("RUSTUP_HOME", os.path.expanduser("~/.rustup")), **composed,
        )  # fmt: skip
        assert done.returncode == 0, done.stderr
        top, widths, _ = jobserver_peak.peak(log)
        assert len(widths) == cargo.LEAVES + 1
        return top, capture.close(), json.loads(capture.decisions.read_text().split("\n")[1])

    return run


def test_a_notparallel_cargo_element_joins_nothing(crates):
    top, home, row = crates("cargo", **ONE)
    assert (top, home) == (1, TOKENS)
    assert (row["decision"], row["max_jobs"], row["policy"]) == ("pinned", 1, None)


def test_a_cargo_element_with_a_width_holds_to_the_pool(crates):
    top, home, row = crates("cargo", CARGO_BUILD_JOBS="4")
    assert 1 < top <= TOKENS + 1 and home == TOKENS
    assert (row["decision"], row["policy"]) == ("joined", "cargo")


@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_a_cargo_whose_make_has_a_width_keeps_its_one(crates, style):
    """The make joins, so the element does; `fd` with make 4.4 is where the auth is rewritten after it is chosen."""
    top, home, row = crates("cargo", {"BST_TRACE_JOBSERVER_AUTH": style}, **ONE, MAXJOBS="4")
    assert (top, home, row["decision"], row["policy"]) == (1, TOKENS, "joined", "cargo")


@pytest.mark.parametrize(
    "composed",
    [
        {"MAKEFLAGS": "-j8"},
        {"MAXJOBS": "8"},
        {"MAKEFLAGS": "-kj8"},
        {"MAKEFLAGS": "-j"},
        {"JOB_FLAGS": "-j"},
        {"GNUMAKEFLAGS": "-j8"},
    ],
    ids=str,
)
def test_the_make_of_such_a_cargo_holds_to_the_pool(tmp_path, composed):
    """A build script's make: pinned, it would run the composed `-j8` beside the pool."""
    declared = {"BST_TRACE_JOBSERVER_ENV": "JOB_FLAGS=-j"}
    capture = Capture(tmp_path / "capture", kinds={"p.bst": "cargo"}, **declared)
    done = capture.run("env", tool_dir(tmp_path / "bin", {"make": jobserver_peak.client("make")}), **ONE, **composed)
    capture.close()
    said = done.stdout.splitlines()
    assert {"CARGO_MAKEFLAGS=", "CARGO_BUILD_JOBS=1"} <= set(said)
    assert any(line.startswith("MAKEFLAGS=--jobserver-auth=fifo:") and " -" not in line for line in said)
    assert (capture.bind / "jsgate_state").exists(), "a make reads this pool, so its sandbox speaks for the gate"


@pytest.mark.parametrize("kind", ["make", "cmake", "manual", "pyproject", None])
def test_another_kind_is_not_touched_by_cargos_one(tmp_path, kind):
    """rustc reads `CARGO_MAKEFLAGS` too: empty, one that a make starts would leave the pool."""
    assert parse_element_max_jobs(_opts(**ONE), kind) is None
    capture = Capture(tmp_path / "capture", kinds={"p.bst": kind})
    done = capture.run("env", tool_dir(tmp_path / "bin", {}), **ONE, MAKEFLAGS="-j4")
    capture.close()
    assert "CARGO_MAKEFLAGS" not in done.stdout and "MAKEFLAGS=--jobserver-auth=" in done.stdout


def test_a_pinned_cargo_takes_no_proxy(tmp_path):
    proxies = tmp_path / "proxies"
    proxies.mkdir()
    os.mkfifo(proxies / "p.bst.fifo")
    capture = Capture(tmp_path / "capture", kinds={"p.bst": "cargo"}, BST_TRACE_PROXY_DIR=str(proxies))
    done = capture.run("env", tool_dir(tmp_path / "bin", {}), **ONE)
    capture.close()
    assert "auth=" not in done.stdout and os.listdir(proxies) == ["p.bst.fifo"], "no `.done` marker either"


@pytest.mark.parametrize(
    "pairs,composed",
    [
        ([("MAKEFLAGS", AUTH)], {**ONE, "CARGO_MAKEFLAGS": "V=1"}),
        ([("JOBS", "")], ONE),
    ],
    ids=["composed", "no auth"],
)
def test_nothing_is_added_where_nothing_needs_hiding(pairs, composed):
    assert keep_cargo_at_one("cargo", pairs, ["CARGO_BUILD_JOBS"], _opts(**composed)) == (pairs, [])


@pytest.mark.parametrize("value,told", [("1", 1), ("01", None), ("11", None), ("4", None), ("", None)])
def test_one_is_the_value_buildstream_composes(value, told):
    assert parse_element_max_jobs(_opts(CARGO_BUILD_JOBS=value), "cargo") == told
