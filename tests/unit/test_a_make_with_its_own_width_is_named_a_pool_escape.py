"""UX-1542: a make that sets its own width under an injected jobserver auth is named a pool escape.

The compiled hook runs over real makes (4.4.1 and 4.2.1, the pins staged on first use), one sandbox per
case, each handed one injected pool: `make -j8`, a Makefile saying `MAKEFLAGS += -j4`, a bare `make -j`
(its children get no auth: argv alone names it), and five that must not be named - a plain `make`,
`make -j1`, the wrappers' `9,9` re-export of the same pipe, a stale first auth word, and a sandbox
handed no auth at all. 4.2.1 keeps a Makefile's `-j4` in the pool (4.01 s for four 1 s jobs on one
token), so it names no Makefile case. The classifier's arithmetic is held on a synthetic fold.
"""

import json
import os
import shutil
import subprocess

import pytest
import token_fault

from bga import findings
from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools import compat_clients, nix_store_fetch
from tools.native_trace import bwrap_shim, pool_escapes, prebuilt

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


# --- UX-1856: a relay's `attached` row binds its pool to one make image -----------------------------------------

INV, SH = "7211", (2, 1, 1.0, "sh -c -e make", "5,5@9:100", 2000)


def _attached(pid, start, t, subpool, word=None, inv=INV):
    made = f"{pid}:{start}:{round(t * 1e9)}" + (f":{word}" if word else "")
    return {
        "event": "attached",
        "tool": "make-relay",
        "tokens": 0,
        "inv": inv,
        "subpool": subpool,
        "width": 8,
        "make": made,
    }


def _image_fold(starts, ledger, inv=INV):
    """`starts`: `(element, pid, ppid, ts, cmd, jsauth, start)` in log order; each process ENDs 20 s on, children
    first, unless its pid STARTs again first (an exec in place)."""
    fold = pool_escapes.Fold(pool_escapes.relay_bindings(ledger))
    events, born = [], {}
    for element, pid, ppid, ts, cmd, auth, start in starts:
        known = born.get(pid)
        if known is not None and known[1] == ppid and ts < known[0] + 20.0:
            events.remove((known[0] + 20.0 - pid * 1e-3, 0, pid))  # an exec: one END, after the last image
        else:
            known = born[pid] = [ts, ppid]
        events += [(ts, 1, (element, pid, ppid, ts, cmd, auth, "whole", start)), (known[0] + 20.0 - pid * 1e-3, 0, pid)]
    for ts, kind, what in sorted(events, key=lambda e: (e[0], -e[1])):
        fold.start(INV, what, inv=inv) if kind else fold.end(INV, what, ts, 1000)
    return {element: [(row["pid"], row["reason"]) for row in rows] for element, rows in fold.escapes().items()}


def _sandbox(element, start, ts, cmd="make -j8", kids="fifo:/tmp/GMfifo3@43:2"):
    """A make at pid 3 under the sandbox's `sh` (pid 2), its four children on the pool it minted."""
    rows = [(element, *SH[:2], ts - 0.5, *SH[3:])]
    rows += [(element, 3, 2, ts, cmd, "5,5@9:100", start)]
    return rows + [(element, 10 + i, 3, ts + 0.1 + i, f"cc {i}", kids, start + 1 + i) for i in range(4)]


CELLS = {
    # a gated make: no escape; the same make with its row missing, no inv or no start: named
    "attached": (_sandbox("a.bst", 5000, 50.0), [_attached(3, 5000, 49.99, "43:2")], {}),
    "no row": (_sandbox("a.bst", 5000, 50.0), [], {"a.bst": [(3, "own pool")]}),
    "no start": (
        [(*r[:6], None) for r in _sandbox("a.bst", 5000, 50.0)],
        [_attached(3, 5000, 49.99, "43:2")],
        {"a.bst": [(3, "own pool")]},
    ),
    "row before its t": (
        _sandbox("a.bst", 5000, 50.0),
        [_attached(3, 5000, 50.01, "43:2")],
        {"a.bst": [(3, "own pool")]},
    ),
    "start 0": (_sandbox("a.bst", 0, 50.0), [_attached(3, 0, 49.99, "43:2")], {"a.bst": [(3, "own pool")]}),
    # a 4.4 make's pool is a fifo: a word read off a resolved child on it covers an unresolved one (no row word)
    "fifo word": (
        [*_sandbox("a.bst", 5000, 50.0), ("a.bst", 20, 3, 54.5, "cc x", "fifo:/tmp/GMfifo3", 6000)],
        [_attached(3, 5000, 49.99, "43:2")],
        {},
    ),
    # breaker pass 2 #16: two sandboxes under one inv, each a fresh tmpfs with GMfifo3 at 43:2; B's make ungated
    "collision": (
        [*_sandbox("a.bst", 5000, 50.0), *_sandbox("b.bst", 9000, 90.0, cmd="make")],
        [_attached(3, 5000, 49.99, "43:2")],
        {"b.bst": [(3, "own pool")]},
    ),
    # pass 1 #7: an ungated minter (a Makefile's -j8) above a gated make: the name never makes that make non-foreign
    "ungated minter": (
        [
            ("a.bst", *SH),
            ("a.bst", 3, 2, 2.0, "make", "5,5@9:100", 3000),
            ("a.bst", 4, 3, 3.0, "make -j4", "7,8@9:300", 4000),
            *[("a.bst", 10 + i, 4, 4.0 + i, f"cc {i}", "7,8@9:400", 5000 + i) for i in range(4)],
        ],
        [_attached(4, 4000, 2.99, "9:400")],
        {"a.bst": [(3, "own pool")]},
    ),
    # pass 1 #6: the name drops the argv width only; a foreign child the row does not name still names the make
    "fchild": (
        _sandbox("a.bst", 5000, 50.0, kids="fifo:/tmp/other@43:9"),
        [_attached(3, 5000, 49.99, "43:2")],
        {"a.bst": [(3, "own pool")]},
    ),
    # pass 3 #23: 4.3 remakes its makefile; image 2's spawn failed, its plain recipes carry image 1's word 3,4
    "re-exec": (
        [
            ("a.bst", *SH),
            ("a.bst", 3, 2, 2.0, "make", "5,5@9:100", 3000),
            ("a.bst", 10, 3, 3.0, "sh -c cc", "3,4", 4000),
            ("a.bst", 3, 2, 10.0, "make", "5,5@9:100", 3000),
            *[("a.bst", 20 + i, 3, 11.0 + i, f"sh -c cc {i}", "3,4", 5000 + i) for i in range(2)],
        ],
        [_attached(3, 3000, 1.99, "9:300", "3,4")],
        {"a.bst": [(3, "own pool")]},
    ),
    # breaker on bb5d88866: 4.3 closed its fd at the reset, so image 2's START auth `3,3` no longer resolves; its
    # plain recipes' `4,5` is its own row's word, never compared with the root's (UX-1907)
    "remade, image 2 unresolved": (
        [
            ("a.bst", 2, 1, 1.0, "sh -c -e make", "3,3@9:100", 2000),
            ("a.bst", 3, 2, 2.0, "make", "3,3@9:100", 3000),
            ("a.bst", 10, 3, 3.0, "sh -c echo", "3,5", 4000),
            ("a.bst", 3, 2, 10.0, "make", "3,3", 3000),
            *[("a.bst", 20 + i, 3, 11.0 + i, f"sh -c cc {i}", "4,5", 5000 + i) for i in range(2)],
            ("a.bst", 30, 20, 11.5, "sleep 0.3", "4,5", 6000),
        ],
        [_attached(3, 3000, 1.99, "9:300", "3,5"), _attached(3, 3000, 9.99, "9:301", "4,5")],
        {},
    ),
    # pass 2 #17: image 1's START lost (its child shows it ran); its row must not bind image 2, whose spawn failed
    "lost START": (
        [
            ("a.bst", *SH),
            ("a.bst", 10, 3, 3.0, "sh -c cc", "3,4", 4000),
            ("a.bst", 3, 2, 10.0, "make", "5,5@9:100", 3000),
            *[("a.bst", 20 + i, 3, 11.0 + i, f"sh -c cc {i}", "3,4", 5000 + i) for i in range(2)],
        ],
        [_attached(3, 3000, 1.99, "9:300", "3,4")],
        {"a.bst": [(3, "own pool")]},
    ),
    # pass 2 #20: an ungated 4.3 mint with only plain children, under a gated make's plain recipe
    "plain-only mint": (
        [
            ("a.bst", *SH),
            ("a.bst", 3, 2, 2.0, "make -j8", "5,5@9:100", 3000),
            ("a.bst", 4, 3, 3.0, "sh -c make", "3,4", 4000),
            ("a.bst", 5, 4, 4.0, "make", "3,4", 4100),
            *[("a.bst", 10 + i, 5, 5.0 + i, f"cc {i}", "6,7", 5000 + i) for i in range(2)],
        ],
        [_attached(3, 3000, 1.99, "9:300", "3,4")],
        {"a.bst": [(5, "own pool")]},
    ),
}


@pytest.mark.parametrize("cell", CELLS)
def test_a_pool_is_inside_only_below_the_make_image_its_attached_row_names(cell):
    starts, ledger, named = CELLS[cell]
    assert _image_fold(starts, ledger) == named


@pytest.mark.parametrize("missing", ["START", "row"])
def test_a_row_or_a_start_with_no_inv_binds_nothing(missing):
    starts, ledger, _ = CELLS["attached"]
    if missing == "START":
        assert _image_fold(starts, ledger, inv=None) == {"a.bst": [(3, "own pool")]}
    else:
        assert _image_fold(starts, [{**ledger[0], "inv": ""}]) == {"a.bst": [(3, "own pool")]}


GATED = {"gnumakefile.bst": ("GNUmakefile", "{make}"), "absolute.bst": ("Makefile", "{make} -j8")}


def _shim_preload(bind, hook, fd):
    """`LD_PRELOAD` as the shim writes it for a make element handed pool `fd`, the bind mounted where it lies."""
    argv = bwrap_shim.build_shim_argv(
        "/usr/bin/bwrap", ["--dir", "/buildstream/p/e.bst", "sh"], str(bind), str(bind), hook, "t",
        jobserver_fd=fd, project_max_jobs=4, element_kind="make", wrapper_dir="/host/wrappers",
    )  # fmt: skip
    return argv[argv.index("LD_PRELOAD") + 1]


def _gated_capture(tmp_path, make, style):
    """Each GATED case in a sandbox of its own under the shim's `LD_PRELOAD`, beside a relay and a booked vault of 3."""
    cc, reason = prebuilt.compiler()
    assert cc, reason
    bind = tmp_path / "bind"
    bind.mkdir()
    gate, helper = str(bind / "jsgate.so"), token_fault.build_helper()
    subprocess.run(prebuilt.jsgate_argv(cc, gate), check=True, capture_output=True)
    hook, log, ledger = _hook(tmp_path), tmp_path / "plane2.log", tmp_path / "ledger.jsonl"
    for index, (element, (makefile, command)) in enumerate(GATED.items()):
        work = tmp_path / element
        work.mkdir()
        (work / "Makefile").write_text(RECIPES)
        if makefile == "GNUmakefile":
            (work / makefile).write_text("MAKEFLAGS += -j8\ninclude Makefile\n")
        fd, auth = _pool(tmp_path, f"vault-{index}", style)
        os.write(fd, b"++")
        st = os.fstat(fd)
        env = jobserver_peak.clean_env([])
        env.update(
            LD_PRELOAD=_shim_preload(bind, hook, fd), BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT=element, BGA_TOKEN=helper,
            BST_TRACE_INVOCATION=f"inv-{index}", BST_TRACE_JOBSERVER_LEDGER=str(ledger), MAKEFLAGS=f" --jobserver-auth={auth}",
            BST_TRACE_JOBSERVER_POOL=f"{st.st_dev}:{st.st_ino}", BST_TRACE_JOBSERVER_AUDITED="1",
            BGA_JSGATE_MAKE="1:2:3",  # an ancestor's: the gate strips it, so the row names this make
        )  # fmt: skip
        cmd = ["sh", "-c", "-e", command.format(make=make)]
        subprocess.run(cmd, cwd=work, env=env, pass_fds=(fd,), check=True, capture_output=True, timeout=120)
        os.close(fd)
    rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    return log, ledger, [row for row in rows if row["event"] == "attached"]


def _make_starts(log):
    """`{(inv, pid, start)}` of every make START the hook wrote."""
    out = set()
    for line in log.read_text().splitlines():
        head = tracer._parse_event_head(line) if line.startswith("START ") else None
        if head and pool_escapes.is_make(head[7], head[9]) and "start" in head[1]:
            out.add((head[3], int(head[1]["pid"]), int(head[1]["start"])))
    return out


@pytest.mark.parametrize("version", ["4.4.1", "4.3"])
def test_a_gated_make_forced_to_j8_is_inside_its_relays_pool(tmp_path, version):
    """UX-1856: forced -j8 by a GNUmakefile and by argv, each make fed by its relay: no escape row, and one `attached`
    row at width 8 naming that make's own START; read with no ledger, both are named again."""
    if version == "4.3":
        make = shutil.which("make")
        out = subprocess.run([make or "make", "--version"], capture_output=True, text=True) if make else None
        if out is None or "GNU Make 4.3" not in out.stdout:
            pytest.skip("the host's make is not 4.3")
    else:
        make = jobserver_peak.client("make")
    log, ledger, attached = _gated_capture(tmp_path, make, "fd" if version == "4.3" else "fifo")
    assert tracer.read_jobserver_escapes(str(log), str(ledger)) == {}
    assert sorted(tracer.read_jobserver_escapes(str(log))) == sorted(GATED), "the classifier ignores the rows"
    assert sorted((row["element"], row["width"]) for row in attached) == [("absolute.bst", 8), ("gnumakefile.bst", 8)]
    named = {(row["inv"], *map(int, row["make"].split(":")[:2])) for row in attached}
    assert named <= _make_starts(log), (named, _make_starts(log))
