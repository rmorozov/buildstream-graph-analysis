"""UX-1554: the hook frames argv in `cmd=` and marks a cut one, so the escape classifier reads a make's real words.

The hook writes `argv=whole|cut` before `cmd=` and each byte that is whitespace, a control or `\\` as `\\xHH`;
a line without `argv=` is an older capture, split on whitespace and said `unframed`. Real make 4.4.1 under the
wrapper and relay, pool of 4: `NINJAFLAGS='-v -j8'` and a 4 KB argv before `-j4` are no escape, at most
min(N, 4) tools at once. A cut make argv's width is unknown; a process on a relay's pipe is never an escape.
"""

import re
import shutil
import subprocess

import pytest

from bga import findings
from tests import jobserver_peak
from tests.unit.test_a_makes_own_width_is_a_ceiling_inside_the_pool import _env, _makefile, _pool, helper, make44  # noqa: F401
from tools import bst_native_build_tracer as tracer
from tools.native_trace import pool_escapes

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = [pytest.mark.timeout(300), pytest.mark.skipif(CC is None, reason="no C compiler on PATH")]
SPACED = "NINJAFLAGS='-v -j8'"
LONG = " ".join(f"V{i}={'x' * 60}" for i in range(70)) + " -j4"


@pytest.fixture(scope="module")
def hook(tmp_path_factory):
    out = tmp_path_factory.mktemp("hook") / "hook.so"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", str(out), tracer._HOOK_C, "-ldl"], check=True)
    return out


def _starts(log):
    return [tracer._parse_event_head(line) for line in log.read_text().splitlines() if line.startswith("START ")]


@pytest.mark.parametrize("element", ["e.bst", "e" * 7000], ids=["short", "7 KB element"])
def test_the_hook_frames_each_word_and_marks_a_cut_argv(tmp_path, hook, element):
    """A word keeps its spaces, tabs, newlines and backslashes; argv past 4 KB, or a line too long, says `cut`."""
    argv = ["/bin/echo", "a b", "t\tn\nx", "c\\x20d", "", "z"]
    env = {"LD_PRELOAD": str(hook), "BST_TRACE_LOG": str(tmp_path / "t.log"), "BST_TRACE_ELEMENT": element}
    subprocess.run(argv, env=env, check=True, capture_output=True)
    subprocess.run(["/bin/echo", "y" * 5000, "-j4"], env=env, check=True, capture_output=True)
    (*_, cmd, _auth, framing), (*_, long_cmd, _, long_framing) = _starts(tmp_path / "t.log")
    if len(element) < 100:
        assert framing == "whole" and pool_escapes.words(cmd, framing) == argv, cmd
    assert long_framing == "cut" and pool_escapes.words(long_cmd, long_framing)[-1] != "-j4", long_cmd[-40:]
    shown = [e["cmd"] for e in tracer.stream_trace_events((tmp_path / "t.log").read_text().splitlines())]
    assert len(element) > 100 or shown[0] == " ".join(argv), shown[0]


def _relayed(tmp_path, hook, helper, make44, flags, mode="ceiling", top="make -j8", style="fd"):  # noqa: F811
    """`TOP` whose recipe runs `$(MAKE) FLAGS -f Inner.mk` (12 tools), traced: `(log, ledger, tools at once)`."""
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work, jobs=12)
    (work / "Inner.mk").write_text((work / "Makefile").read_text())
    (work / "Makefile").write_text(f"all:\n\t+$(MAKE) {flags} -f Inner.mk\n")
    fd, auth, fds = _pool(tmp_path, style)
    env = _env(tmp_path, helper, make44, auth, mode)
    env.update(LD_PRELOAD=str(hook), BST_TRACE_LOG=str(tmp_path / "plane2.log"), BST_TRACE_ELEMENT="relayed.bst")
    proc = subprocess.run(["sh", "-c", top], cwd=work, env=env, pass_fds=fds, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    widths = tmp_path / "widths.log"
    widths.write_text(re.sub(r" ([+-])\d+$", r" \g<1>1", widths.read_text(), flags=re.M))  # one tool, one slot
    return tmp_path / "plane2.log", tmp_path / "ledger.jsonl", jobserver_peak.peak(widths)[0]


def _unframed(log):
    """The same capture as a hook before UX-1554 wrote it: no `argv=`, words joined by spaces."""
    out = log.with_name("unframed.log")
    lines = log.read_text().splitlines(keepends=True)
    hit = re.compile(r" argv=(whole|cut) cmd=(.*)$")
    out.write_text("".join(hit.sub(lambda m: " cmd=" + pool_escapes.display(m[2], m[1]), line) for line in lines))
    return out


@pytest.mark.parametrize("flags, width", [(SPACED, 8), (LONG, 4)], ids=["spaced", "4 KB"])
def test_a_relayed_make_is_no_escape_whatever_its_argv_holds(tmp_path, hook, helper, make44, flags, width):  # noqa: F811
    log, ledger, tools = _relayed(tmp_path, hook, helper, make44, flags)
    escapes = tracer.read_jobserver_escapes(str(log), str(ledger)), tracer.read_jobserver_escapes(str(log))
    assert escapes == ({}, {}), escapes
    assert tools <= min(width, 4), tools


def test_an_older_capture_of_a_relayed_make_is_no_escape_by_its_words(tmp_path, hook, helper, make44):  # noqa: F811
    """Unframed, the make on the relay's pipe reads `-j8`; on that pipe its width is the relay's."""
    log, ledger, _ = _relayed(tmp_path, hook, helper, make44, SPACED)
    assert tracer.read_jobserver_escapes(str(_unframed(log)), str(ledger)) == {}


def test_a_make_that_keeps_the_pool_is_no_escape_and_an_unframed_read_says_so(tmp_path, hook, helper, make44):  # noqa: F811
    """No relay (`off`, no outer `-j`): framed, `NINJAFLAGS='-v -j8'` is one word; unframed, the old reading, labelled."""
    log, ledger, _ = _relayed(tmp_path, hook, helper, make44, SPACED, mode="off", top="make", style="fifo")
    assert tracer.read_jobserver_escapes(str(log), str(ledger)) == {}
    [row] = tracer.read_jobserver_escapes(str(_unframed(log)), str(ledger))["relayed.bst"]
    assert (row["width"], row["argv"]) == (8, "unframed"), row
    assert "width 8, argv read space-split" in findings._escape_line("relayed.bst", row)


def _fold(rows, subpools=None):
    fold = pool_escapes.Fold(subpools)
    for pid, ppid, cmd, auth, framing in rows:
        fold.start("inv", ("e.bst", pid, ppid, float(pid), cmd, auth, framing))
    for pid, *_ in rows:
        fold.end("inv", pid, pid + 10.0, 1000)
    return fold.escapes()


def test_a_cut_make_argv_reads_its_width_as_unknown():
    """`make -j8 V0=...` cut at 4 KB: its last `-j` may be past the cut; named only by the pool it minted."""
    cut = "make -j8 " + " ".join(f"V{i}=x" for i in range(9))
    root = (1, 0, "sh -c make", "3,4@1:1", "whole")
    assert _fold([root, (2, 1, cut, "3,4@1:1", "cut")]) == {}
    [row] = _fold([root, (2, 1, cut, "3,4@1:1", "cut"), (3, 2, "cc", "5,6@1:2", "whole")])["e.bst"]
    assert (row["width"], row["argv"], row["width_used_source"]) == (None, "cut", "observed peak"), row


def test_a_make_on_a_relays_pipe_is_never_an_escape_by_its_words():
    root = (1, 0, "sh -c make", "3,4@1:1", None)
    on_relay = (2, 1, "make NINJAFLAGS=-v -j8 -f Inner.mk", "5,6@1:9", None)
    assert _fold([root, on_relay], {(1, 9): 8}) == {}
    [row] = _fold([root, (2, 1, on_relay[2], "3,4@1:1", None)])["e.bst"]
    assert (row["width"], row["argv"]) == (8, "unframed"), row
