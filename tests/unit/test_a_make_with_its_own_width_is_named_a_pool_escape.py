"""UX-1542: a make that sets its own width under an injected jobserver auth is named a pool escape.

The compiled hook runs over real makes (4.4.1 and 4.2.1, the pins staged on first use), one sandbox per
case, each handed one injected pool: `make -j8`, a Makefile saying `MAKEFLAGS += -j4`, a bare `make -j`
(its children get no auth: argv alone names it), and five that must not be named - a plain `make`,
`make -j1`, the wrappers' `9,9` re-export of the same pipe, a stale first auth word, and a sandbox
handed no auth at all. 4.2.1 keeps a Makefile's `-j4` in the pool (4.01 s for four 1 s jobs on one
token), so it names no Makefile case. The classifier's arithmetic is held on a synthetic fold.
"""

import os
import shutil
import subprocess

import pytest

from bga import findings
from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools import compat_clients, nix_store_fetch
from tools.native_trace import pool_escapes

pytestmark = [
    pytest.mark.timeout(240),
    pytest.mark.skipif(shutil.which("cc") is None and shutil.which("gcc") is None, reason="no C compiler on PATH"),
]

RECIPES = "all: a b c d\na b c d:\n\t@echo $@\n"
STALE = "--jobserver-auth=fifo:/nonexistent "
#: element -> (the makefile it writes, its command, MAKEFLAGS prefix or None for no auth at all)
CASES = {
    "argv.bst": ("Makefile", "{make} -j8", ""),
    "makefile.bst": ("GNUmakefile", "{make}", ""),
    "unlimited.bst": ("Makefile", "{make} -j", ""),
    "plain.bst": ("Makefile", "{make}", ""),
    "j1.bst": ("Makefile", "{make} -j1", ""),
    "reexport.bst": ("Makefile", 'exec 9<>/dev/fd/{fd}; MAKEFLAGS=" --jobserver-auth=9,9" {make}', ""),
    "stale-first.bst": ("Makefile", "{make}", STALE),
    "off.bst": ("Makefile", "{make} -j4; {make} -B -j4", None),
}


def _make42(monkeypatch):
    """The `make-4.2` pin staged as a compat client on first use, its shim named `make`."""
    store = nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"]
    monkeypatch.setitem(compat_clients.PINS, "make", (store, "bin/make"))
    return jobserver_peak.client("make")


def _hook(tmp_path):
    cc = shutil.which("cc") or shutil.which("gcc")
    hook = tmp_path / "hook.so"
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    return str(hook)


def _pool(tmp_path, name, style):
    """An injected auth, as `bwrap_shim` writes it: one FIFO, `fd,fd` or `fifo:PATH`."""
    fifo = str(tmp_path / name)
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR)
    os.write(fd, b"+")
    return fd, (f"{fd},{fd}" if style == "fd" else f"fifo:{fifo}")


def _run(tmp_path, hook, make, style, element, case, invocation, tag):
    makefile, command, prefix = case
    work = tmp_path / f"{element}-{tag}"
    work.mkdir()
    (work / "Makefile").write_text(RECIPES)
    if makefile == "GNUmakefile":
        (work / makefile).write_text("MAKEFLAGS += -j4\ninclude Makefile\n")
    fd, auth = _pool(tmp_path, f"pool-{element}-{tag}", style)
    env = jobserver_peak.clean_env([])
    env.update(LD_PRELOAD=hook, BST_TRACE_LOG=str(tmp_path / "plane2.log"), BST_TRACE_ELEMENT=element)
    if invocation:
        env["BST_TRACE_INVOCATION"] = invocation
    if prefix is not None:
        env["MAKEFLAGS"] = f" {prefix}--jobserver-auth={auth}"
    cmd = ["sh", "-c", "-e", command.format(make=make, fd=fd)]
    subprocess.run(cmd, cwd=work, env=env, pass_fds=(fd,), check=True, capture_output=True, timeout=120)
    os.close(fd)


def _capture(tmp_path, make, style):
    hook = _hook(tmp_path)
    for index, (element, case) in enumerate(CASES.items()):
        _run(tmp_path, hook, make, style, element, case, f"inv-{index}", index)
    for tag in ("once", "twice"):  # one element twice with no invocation id, a pool each
        _run(tmp_path, hook, make, style, "twice.bst", CASES["plain.bst"], "", tag)
    return tracer.read_jobserver_escapes(str(tmp_path / "plane2.log"))


def _widths(escapes):
    return {element: [row["width"] for row in rows] for element, rows in escapes.items()}


@pytest.mark.parametrize("style", ["fd", "fifo"])
def test_make_4_4_names_width_8_unknown_and_unlimited_and_nothing_else(tmp_path, style):
    escapes = _capture(tmp_path, jobserver_peak.client("make"), style)
    assert _widths(escapes) == {"argv.bst": [8], "makefile.bst": [None], "unlimited.bst": ["unlimited"]}
    for rows in escapes.values():
        assert os.path.basename(rows[0]["cmd"].split()[0]) == "make", rows[0]
        assert rows[0]["parent"]["cmd"].startswith("sh -c -e"), rows[0]
        assert rows[0]["descendants"] == 4 and rows[0]["descendant_cpu_us"] is not None, rows[0]
        assert len(rows[0]["descendants_top"]) == 4, rows[0]


def test_make_4_2_names_the_argv_widths_and_keeps_its_makefile_in_the_pool(tmp_path, monkeypatch):
    escapes = _capture(tmp_path, _make42(monkeypatch), "fd")
    assert _widths(escapes) == {"argv.bst": [8], "unlimited.bst": ["unlimited"]}
    assert escapes["argv.bst"][0]["foreign_auths"], "4.2.1's -j8 children carry a pipe of their own"


def test_the_finding_names_each_element_its_width_its_parent_and_its_bound(tmp_path):
    escapes = _capture(tmp_path, jobserver_peak.client("make"), "fd")
    [found] = findings._pool_escape_finding({"jobserver_escapes": escapes})
    assert found["id"] == "pool-escape" and found["elements"] == ["argv.bst", "makefile.bst", "unlimited.bst"]
    argv, makefile, unlimited = found["detail"]
    assert "(width 8)" in argv and "(width unknown)" in makefile and "(width unlimited)" in unlimited
    assert "parent `sh -c -e" in argv and "4 descendants" in makefile, found["detail"]
    assert "against 8 (argv)" in argv and "(observed peak)" in makefile and "idle tokens unknown" in argv


def _fold(rows):
    """A synthetic sandbox: `(pid, ppid, start, end, cmd, jsauth, cpu_s[, framing])` per process, in log order."""
    fold = pool_escapes.Fold()
    for pid, ppid, start, _end, cmd, auth, _cpu, *framing in rows:
        fold.start("inv", ("e.bst", pid, ppid, start, cmd, auth, *framing))
    for pid, _ppid, _start, end, _cmd, _auth, cpu, *_ in rows:
        if end is not None:
            fold.end("inv", pid, end, cpu * 1_000_000)
    return fold.escapes()


ROOT = (2, 1, 0.0, 10.0, "sh -c -e make", "5,5@9:100", 0.0)


def test_a_foreign_word_with_no_inode_is_named():
    """make 4.3 re-mints a pipe whose fds a plain recipe has closed: its children carry only a new word."""
    rows = [ROOT, (3, 2, 0.1, 9.0, "make", "5,5@9:100", 0.1), (4, 3, 0.2, 2.2, "cc", "3,4", 2.0)]
    assert _widths(_fold(rows)) == {"e.bst": [None]}


def test_a_reused_pid_with_another_parent_is_another_descendant():
    rows = [ROOT, (3, 2, 0.1, 9.0, "make -j2", "5,5@9:100", 0.1)]
    rows += [(4, 3, 0.2, None, "cc a", "fifo:/g@9:7", 1.0), (5, 3, 0.3, 4.0, "sh", "fifo:/g@9:7", 0.0)]
    rows += [(4, 5, 1.0, 3.0, "cc b", "fifo:/g@9:7", 1.0)]  # pid 4 SIGKILLed, then reused under pid 5
    assert _fold(rows)["e.bst"][0]["descendants"] == 3


def test_the_saving_bound_is_the_wall_less_the_longest_process():
    """Four 2 s leaves in a `-j2` make that lived 2 s: useful width 4, but no schedule beats a 2 s process, so 0 s."""
    rows = [ROOT, (3, 2, 1.0, 3.0, "make -j2", "5,5@9:100", 0.0)]
    rows += [(4 + i, 3, 1.0, 3.0, f"cc {i}", "fifo:/g@9:7", 2.0) for i in range(4)]
    [row] = _fold(rows)["e.bst"]
    assert (row["useful_width"], row["width_used"], row["longest_job_us"], row["saving_bound_us"]) == (4.0, 2, 2e6, 0)
    assert pool_escapes.gain_bound(4_000_000, 2_000_000, 2, longest_us=1_000_000, idle=1) == (2.0, 666_667)
    assert pool_escapes.gain_bound(8_000_000, 2_000_000, 2, longest_us=1_000_000, idle=1) == (4.0, 0)
    assert pool_escapes.gain_bound(4_000_000, 2_000_000, 2) == (2.0, None)
    assert pool_escapes.gain_bound(None, 2_000_000, 2, longest_us=1) == (None, None)
    late = [ROOT, (3, 2, 1.0, 3.0, "make -j2", "5,5@9:100", 0.0), (4, 3, 3.5, 4.5, "cc late", "fifo:/g@9:7", 1.0)]
    assert _fold(late)["e.bst"][0]["longest_job_us"] == 0, "a leaf past the END counts 0"


J2, P = (3, 2, 0.0, 2.0, "make -j2", "5,5@9:100", 0.0), "fifo:/g@9:7"
FOUR = [(5 + i, 4, float(i // 2), float(i // 2 + 1), f"cc {i}", P, 1.0) for i in range(4)]
#: Under `-j2` for 2 s, each case's longest single process 1 s: width 3 or 4 ends in 1 s, so at most 1 s saved.
SAVES_A_SECOND = {
    "three jobs": [ROOT, J2, *[(4 + i, 3, float(i // 2), float(i // 2 + 1), f"cc {i}", P, 1.0) for i in range(3)]],
    "cargo": [ROOT, J2, (4, 3, 0.0, 2.0, "cargo build", P, 0.0), *[(*r[:4], "rustc", *r[5:]) for r in FOUR]],
    "sub-make": [
        ROOT,
        J2,
        (30, 3, 0.0, 2.0, "sh -c make -C sub", P, 0.0),
        (4, 30, 0.0, 2.0, "make -C sub", P, 0.0),
        *FOUR,
    ],
    "orphan outlives the make": [
        ROOT,
        J2,
        *[(4 + i, 3, float(i // 2), float(i // 2 + 1), f"cc {i}", P, 1.0) for i in range(3)],
        (7, 3, 1.0, 5.0, "cc &", P, 1.0),
    ],
    "unread sub-make": [
        ROOT,
        J2,
        (30, 3, 0.0, 2.0, "sh -c make -C sub", P, 0.0),
        (4, 30, 0.0, 2.0, "", P, 0.0, "unread"),
        *FOUR,
    ],
}


def _said(rows):
    """`(row, detail line)` of the one escape the rows fold to."""
    escapes = _fold(rows)
    [found] = findings._pool_escape_finding({"jobserver_escapes": escapes})
    return escapes["e.bst"][0], found["detail"][0]


@pytest.mark.parametrize("case", SAVES_A_SECOND)
def test_more_tokens_may_save_a_second_where_no_process_ran_longer(case):
    """Codex on #365 (3 s CPU over 2 s wall read "at most 0.00 s"), then a job that is a pool client the classifier
    names no driver: cargo's rustc children, a sub-make whose argv went unread; an orphan outliving the make."""
    row, line = _said(SAVES_A_SECOND[case])
    assert (row["width_used"], row["longest_job_us"], row["saving_bound_us"]) == (2, 1_000_000, 1_000_000), row
    assert (
        "no schedule beats its longest single process, 1.00 s (a multi-threaded jobserver client excepted), so "
        "more pool tokens save at most 1.00 s" in line
    ), line


def test_the_observed_width_is_the_most_jobs_at_once_not_the_leaves():
    """Breaker, round 184 (read 4 at a peak of 14): a job is a make's child - here a wrapper that exec'd static
    `bga-token`, no END, its tool ending at 3 s - not the short helpers its subtree's leaves are."""
    rows = [ROOT, (3, 2, 0.1, 9.0, "make", "5,5@9:100", 0.1)]
    for i in range(4):
        rows += [(10 + i, 3, 1.0, None, "sh /w/ld.lld", "fifo:/g@9:7", 0.0)]
        rows += [(20 + i, 10 + i, 1.1, 3.0, "ld.lld", "fifo:/g@9:7", 1.0)]
        rows += [(30 + i, 20 + i, 1.2 + 0.4 * i, 1.3 + 0.4 * i, "date", "fifo:/g@9:7", 0.0)]
    [row] = _fold(rows)["e.bst"]
    assert (row["width"], row["width_used"], row["width_used_source"]) == (None, 4, "observed peak")


def test_a_recipe_shell_around_a_sub_make_is_no_job_of_its_own():
    """Breaker 184b #1 (read 5 at a true 4): `+cd sub && $(MAKE)`'s shell holds the slot that is the sub-make's
    implicit token, so its three tools and the top make's one other tool are four jobs, not five."""
    rows = [ROOT, (3, 2, 0.1, 9.0, "make", "5,5@9:100", 0.1)]
    rows += [(4, 3, 0.2, 8.0, "sh -c cd sub && make", "fifo:/g@9:7", 0.0), (5, 4, 0.3, 7.9, "make", "fifo:/g@9:7", 0.1)]
    rows += [(10 + i, 5, 1.0, 3.0, "ld.lld", "fifo:/g@9:7", 1.0) for i in range(3)]
    rows += [(20, 3, 1.0, 3.0, "ld.lld", "fifo:/g@9:7", 1.0)]
    [row] = _fold(rows)["e.bst"]
    assert (row["width_used"], row["width_used_source"]) == (4, "observed peak"), row


def test_a_recipe_shell_is_a_job_again_once_its_sub_make_has_ended():
    """Breaker 184c #5 (read 1 at a true 4): `+$(MAKE) -f Small.mk && ld.lld && ld.lld && ld.lld` in four recipes.
    Each sub-make ends before its shell's tools, so the four shells hold four slots for them."""
    rows = [ROOT, (3, 2, 0.1, 9.0, "make", "5,5@9:100", 0.1)]
    for i in range(4):
        rows += [(10 + i, 3, 0.2, 8.0, "sh -c make -f Small.mk && ld.lld", "fifo:/g@9:7", 0.0)]
        rows += [(20 + i, 10 + i, 0.3 + 0.2 * i, 0.4 + 0.2 * i, "make -f Small.mk", "fifo:/g@9:7", 0.0)]
        rows += [(30 + i, 20 + i, 0.32 + 0.2 * i, 0.35 + 0.2 * i, "true", "fifo:/g@9:7", 0.0)]
        rows += [(40 + 3 * i + k, 10 + i, 1.0 + 2 * k, 2.9 + 2 * k, "ld.lld", "fifo:/g@9:7", 1.0) for k in range(3)]
    [row] = _fold(rows)["e.bst"]
    assert (row["width_used"], row["width_used_source"]) == (4, "observed peak"), row


def test_a_ninjas_edges_are_its_jobs_like_a_sub_makes():
    """Breaker 184c #5 (read 1 at a true 4): a make job that runs `ninja -j 4` holds four edges at once, not one."""
    rows = [ROOT, (3, 2, 0.1, 9.0, "make", "5,5@9:100", 0.1)]
    rows += [(4, 3, 0.2, 8.0, "/bin/sh /w/ninja -C nj", "fifo:/g@9:7", 0.0)]
    rows += [(5, 4, 0.3, 7.9, "/usr/bin/ninja -j 4 -C nj", "fifo:/g@9:7", 0.1)]
    for i in range(4):
        rows += [(10 + i, 5, 1.0, 3.0, "/bin/sh -c ld.lld", "fifo:/g@9:7", 0.0)]
        rows += [(20 + i, 10 + i, 1.1, 2.9, "ld.lld", "fifo:/g@9:7", 1.0)]
    [row] = _fold(rows)["e.bst"]
    assert (row["width_used"], row["width_used_source"]) == (4, "observed peak"), row


def test_a_relays_pipe_is_read_off_its_process_with_no_ledger_row():
    """Breaker, round 184: the relay is static, so its pid keeps the `make` wrapper's START; its make child's new
    pipe is inside the pool at the wrapper's `-j8`, and so is a relay nested under it. No relay row is read."""
    wrapper = "/bin/sh /.bga/wrappers/make -j{}"
    rows = [ROOT, (3, 2, 0.1, None, wrapper.format(8), "5,5@9:100", 0.0), (4, 3, 0.2, 9.0, "make", "6,7@9:200", 0.1)]
    rows += [(5, 4, 0.3, None, wrapper.format(4), "6,7@9:200", 0.0), (6, 5, 0.4, 8.0, "make", "6,7@9:300", 0.1)]
    rows += [(7 + i, 6, 0.5, 2.0, f"cc {i}", "6,7@9:300", 1.0) for i in range(4)]
    assert _fold(rows) == {}
    script = [row if row[0] not in (3, 5) else (*row[:4], "/bin/sh ./make -j8", *row[5:]) for row in rows]
    assert _widths(_fold(script)) == {"e.bst": [8]}, "only the wrappers' own script is a relay"


def test_an_unmeasured_escape_leaves_the_cpu_total_unknown():
    rows = [ROOT, (3, 2, 0.1, 4.0, "make -j2", "5,5@9:100", 0.1), (4, 3, 0.2, 3.0, "cc a", "fifo:/g@9:7", 1.0)]
    rows += [(5, 2, 5.0, 9.0, "make -j2", "5,5@9:100", 0.1), (6, 5, 5.1, None, "cc b", "fifo:/g@9:8", 1.0)]
    escapes = _fold(rows)
    assert [r["descendant_cpu_us"] is None for r in escapes["e.bst"]] == [False, True], escapes
    [found] = findings._pool_escape_finding({"jobserver_escapes": escapes})
    evidence = found["evidence"]
    assert evidence["descendant_cpu_us"] is None and evidence["descendant_cpu_unmeasured"] == 1, evidence


@pytest.mark.parametrize("cmd", ["make A$(B)=1", "make MAKEFLAGS=-j1 A$(B)=1", "make MAKEFLAGS!=true"])
def test_a_word_the_wrapper_cannot_read_proves_no_escape_alone(cmd):
    """Codex on #392: the fail-closed fallback read `unlimited` and named a make on the inherited auth an own pool."""
    rows = [ROOT, (3, 2, 0.1, 9.0, cmd, "5,5@9:100", 0.1), (4, 3, 0.2, 2.2, "cc", "5,5@9:100", 2.0)]
    assert pool_escapes.width(cmd) is None and _fold(rows) == {}, _fold(rows)


def test_an_overwritten_width_is_never_used_by_make():
    """Codex on #392: `MAKEFLAGS=-j8 MAKEFLAGS=-k` - make, as written, uses none; a fallback read 8 as an escape."""
    cmd = "make MAKEFLAGS=-j8 MAKEFLAGS=-k"
    rows = [ROOT, (3, 2, 0.1, 9.0, cmd, "5,5@9:100", 0.1), (4, 3, 0.2, 2.2, "cc", "5,5@9:100", 2.0)]
    assert pool_escapes.width(cmd) is None and _fold(rows) == {}, _fold(rows)


@pytest.mark.parametrize("child", ["5,5@9:100", "fifo:/g@9:7"], ids=["on the pool", "on its own pipe"])
def test_an_assignments_width_is_an_escape_only_with_a_foreign_auth_under_it(child):
    """Architecture review, round 203 (N5): 4.2.1 resets on no assignment and 4.3 ignores `GNUMAKEFLAGS?=`."""
    cmd = "make MAKEFLAGS=-j8"
    rows = [ROOT, (3, 2, 0.1, 9.0, cmd, "5,5@9:100", 0.1), (4, 3, 0.2, 2.2, "cc", child, 2.0)]
    assert pool_escapes.width(cmd) is None
    assert bool(_fold(rows)) == (child != "5,5@9:100"), _fold(rows)
