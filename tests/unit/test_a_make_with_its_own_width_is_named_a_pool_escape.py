"""UX-1542: a make that sets its own width under an injected jobserver auth is named a pool escape.

The compiled hook runs over real makes (4.4.1 and 4.2.1, the pins staged on first use), one sandbox per
case, each handed one injected pool: `make -j8`, a Makefile saying `MAKEFLAGS += -j4`, a bare `make -j`
(its children get no auth: argv alone names it), and five that must not be named - a plain `make`,
`make -j1`, the wrappers' `9,9` re-export of the same pipe, a stale first auth word, and a sandbox
handed no auth at all. UX-2062: a recipe that strips MAKEFLAGS names its `make -j8` and its bare `make -j`, not its
serial make. 4.2.1 keeps a Makefile's `-j4` in the pool (4.01 s for four 1 s jobs on one
token), so it names no Makefile case. The classifier's arithmetic is held on a synthetic fold.
"""

import json
import os
import pathlib
import shutil
import subprocess

import pytest
import token_fault

from bga import findings
from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools import compat_clients, nix_store_fetch
from tools import jobserver_preflight as pre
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
    # UX-2062: a recipe that strips MAKEFLAGS below the pool; its make carries no auth word
    "strip-j8.bst": ("Makefile", "env -u MAKEFLAGS {make} -j8", ""),
    "strip-bare.bst": ("Makefile", "MAKEFLAGS= {make} -j", ""),
    "strip-serial.bst": ("Makefile", "MAKEFLAGS= {make}", ""),
}
STRIPPED = {"strip-j8.bst": [8], "strip-bare.bst": ["unlimited"]}


def _make42(monkeypatch):
    """The `make-4.2` pin staged as a compat client on first use, its shim named `make`."""
    store = nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"]
    monkeypatch.setitem(compat_clients.PINS, "make", (store, "bin/make"))
    return jobserver_peak.client("make")


# glibc 2.38+ headers redirect strtol to __isoc23_strtol, which the 4.3 pin's glibc 2.34 lacks: forwarded to the plain one
C23 = """long strtol(const char *, char **, int);
long long strtoll(const char *, char **, int);
unsigned long long strtoull(const char *, char **, int);
long __isoc23_strtol(const char *s, char **e, int b) { return strtol(s, e, b); }
long long __isoc23_strtoll(const char *s, char **e, int b) { return strtoll(s, e, b); }
unsigned long long __isoc23_strtoull(const char *s, char **e, int b) { return strtoull(s, e, b); }
"""


def _hook(tmp_path, neutral=False):
    """The hook; `neutral`: linking no libc and no GLIBC_2.38 name, so the 4.3 pin's glibc 2.34 loads it."""
    cc = shutil.which("cc") or shutil.which("gcc")
    hook = tmp_path / "hook.so"
    if neutral:
        (tmp_path / "c23.c").write_text(C23)
        argv = prebuilt.neutral_argv([cc], str(hook), "hook.c")
        argv.insert(argv.index("-lgcc"), str(tmp_path / "c23.c"))
    else:
        argv = [cc, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"]
    subprocess.run(argv, check=True)
    return prebuilt.preload(str(hook), neutral)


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
    assert _widths(escapes) == {"argv.bst": [8], "makefile.bst": [None], "unlimited.bst": ["unlimited"], **STRIPPED}
    for rows in escapes.values():
        assert os.path.basename(rows[0]["cmd"].split()[0]) == "make", rows[0]
        assert rows[0]["parent"]["cmd"].startswith("sh -c -e"), rows[0]
        assert rows[0]["descendants"] == 4 and rows[0]["descendant_cpu_us"] is not None, rows[0]
        assert len(rows[0]["descendants_top"]) == 4, rows[0]


def test_make_4_2_names_the_argv_widths_and_keeps_its_makefile_in_the_pool(tmp_path, monkeypatch):
    escapes = _capture(tmp_path, _make42(monkeypatch), "fd")
    assert _widths(escapes) == {"argv.bst": [8], "unlimited.bst": ["unlimited"], **STRIPPED}
    assert escapes["argv.bst"][0]["foreign_auths"], "4.2.1's -j8 children carry a pipe of their own"


def test_the_finding_names_each_element_its_width_its_parent_and_its_bound(tmp_path):
    escapes = _capture(tmp_path, jobserver_peak.client("make"), "fd")
    [found] = findings._pool_escape_finding({"jobserver_escapes": escapes})
    names = ["argv.bst", "makefile.bst", "strip-bare.bst", "strip-j8.bst", "unlimited.bst"]
    assert found["id"] == "pool-escape" and found["elements"] == names
    argv, makefile, bare, stripped, unlimited = found["detail"]
    assert "(width 8)" in argv and "(width unknown)" in makefile and "(width unlimited)" in unlimited
    assert "(width unlimited)" in bare and "(width 8)" in stripped, found["detail"]
    assert "parent `sh -c -e" in argv and "4 descendants" in makefile, found["detail"]
    assert "against 8 (argv)" in argv and "(observed peak)" in makefile and "idle tokens unknown" in argv


def _fold(rows, **kw):
    """A synthetic sandbox: `(pid, ppid, start, end, cmd, jsauth, cpu_s[, framing])` per process, in log order."""
    fold = pool_escapes.Fold(**kw)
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


def _attached(pid, start, t, subpool, word=None, inv=INV, width=8):
    made = f"{pid}:{start}:{round(t * 1e9)}" + (f":{word}" if word else "")
    return {
        "event": "attached",
        "tool": "make-relay",
        "tokens": 0,
        "inv": inv,
        "subpool": subpool,
        "width": width,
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


def test_a_make_fed_by_two_pools_is_over_only_the_widest():
    starts = _sandbox("a.bst", 5000, 50.0)  # four jobs at once
    wide, narrow = _attached(3, 5000, 49.99, "43:2"), _attached(3, 5000, 49.99, "43:3", width=2)
    assert _image_fold(starts, [wide, narrow]) == {}, "four jobs inside the wider pool's 8"
    assert _image_fold(starts, [narrow]) == {"a.bst": [(3, "own pool")]}, "four jobs over a pool of 2"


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


def _gated_capture(tmp_path, make, style, neutral=False, cases=GATED, gated=True):
    """Each case in a sandbox of its own under the shim's `LD_PRELOAD`, beside a relay and a booked vault of 3; not
    `gated`: under the hook alone."""
    cc, reason = prebuilt.compiler()
    assert cc, reason
    bind = tmp_path / "bind"
    bind.mkdir()
    gate, helper = str(bind / "jsgate.so"), token_fault.build_helper()
    subprocess.run(prebuilt.jsgate_argv(cc, gate), check=True, capture_output=True)
    hook, log, ledger = _hook(tmp_path, neutral), tmp_path / "plane2.log", tmp_path / "ledger.jsonl"
    for index, (element, (makefile, command, *text)) in enumerate(cases.items()):
        work = tmp_path / element
        work.mkdir(exist_ok=True)
        (work / "Makefile").write_text(*text or [RECIPES])
        if makefile == "GNUmakefile":
            (work / makefile).write_text("MAKEFLAGS += -j8\ninclude Makefile\n")
        fd, auth = _pool(tmp_path, f"vault-{index}", style)
        os.write(fd, b"++")
        st = os.fstat(fd)
        env = jobserver_peak.clean_env([])
        env.update(
            LD_PRELOAD=_shim_preload(bind, hook, fd) if gated else hook, BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT=element,
            BGA_TOKEN=helper, BGA_POOL=f"{st.st_dev}:{st.st_ino}:{tmp_path}/vault-{index}",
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
    make = jobserver_peak.pinned_make(jobserver_peak.MAKE_43) if version == "4.3" else jobserver_peak.client("make")
    log, ledger, attached = _gated_capture(
        tmp_path, make, "fd" if version == "4.3" else "fifo", neutral=version == "4.3"
    )
    assert tracer.read_jobserver_escapes(str(log), str(ledger)) == {}
    assert sorted(tracer.read_jobserver_escapes(str(log))) == sorted(GATED), "the classifier ignores the rows"
    assert sorted((row["element"], row["width"]) for row in attached) == [("absolute.bst", 8), ("gnumakefile.bst", 8)]
    named = {(row["inv"], *map(int, row["make"].split(":")[:2])) for row in attached}
    assert named <= _make_starts(log), (named, _make_starts(log))


EIGHT = "all: a b c d e f g h\na b c d e f g h:\n\t@sleep 0.2; echo $@\n"
REMADE = "first: all\ninclude inc.mk\ninc.mk: ; @echo 'X := 1' > $@\n" + EIGHT
#: UX-2044, UX-3920: every job of these is paid for, by the make's own relay or by the one above it
PAID = {
    "remade.bst": ("Makefile", "{make} -j8", REMADE),
    "borrows.bst": ("Makefile", "{make} -j2", EIGHT),
    "makefile2.bst": ("Makefile", "{make}", "MAKEFLAGS += -j2\n" + EIGHT),
    "makefile8.bst": ("Makefile", "{make}", "MAKEFLAGS += -j8\n" + EIGHT),
    "below.bst": ("Makefile", "$BGA_TOKEN relay 3 -- sh -c 'env -u MAKEFLAGS {make} -j8'", EIGHT),
}


@pytest.mark.parametrize("version", ["4.4.1", "4.3", "4.2.1"])
def test_a_make_whose_every_job_was_paid_for_is_named_nothing(tmp_path, monkeypatch, version):
    makes = {"4.3": lambda: jobserver_peak.pinned_make(jobserver_peak.MAKE_43), "4.2.1": lambda: _make42(monkeypatch)}
    make = makes.get(version, lambda: jobserver_peak.client("make"))()
    style, neutral = ("fifo", False) if version == "4.4.1" else ("fd", version == "4.3")
    log, ledger, attached = _gated_capture(tmp_path, make, style, neutral, PAID)
    assert tracer.read_jobserver_escapes(str(log), str(ledger)) == {}
    minted = {name for name in PAID if version != "4.2.1" or not name.startswith("makefile")}  # its stays in the pool
    assert {row["element"] for row in attached} == minted
    assert set(_unheld(log, ledger)) == minted & {"borrows.bst", "makefile2.bst"}, (
        "read as the width, the loan is an escape"
    )


GONE = "$BGA_TOKEN relay 3 -- sh -c '(sleep 0.5; env -u MAKEFLAGS {make} -j8; echo > done) &'; "
#: UX-3921: the gate finds no pool to feed these from, or no fd to start its relay on: each runs one job
ALONE = {
    "dead.bst": ("Makefile", "BGA_POOL=1:1:/nope env -u MAKEFLAGS {make} -j8", EIGHT),
    "gone.bst": ("Makefile", GONE + "while ! [ -e done ]; do sleep 0.05; done", EIGHT),
    "low.bst": ("Makefile", "ulimit -n 12; {make} -j3", EIGHT),
    "deep.bst": ("Makefile", "BGA_POOL=1:1:/nope env -u MAKEFLAGS {make} -j8 up", "up: ; @$(MAKE) all\n" + EIGHT),
}


@pytest.mark.parametrize("version", ["4.4.1", "4.3"])
def test_a_make_the_gate_left_on_its_own_slot_is_no_escape(tmp_path, version):
    make = jobserver_peak.pinned_make(jobserver_peak.MAKE_43) if version == "4.3" else jobserver_peak.client("make")
    log, ledger, attached = _gated_capture(
        tmp_path, make, "fd" if version == "4.3" else "fifo", neutral=version == "4.3", cases=ALONE
    )
    rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    alone = [row for row in rows if row["event"] == "alone"]
    assert tracer.read_jobserver_escapes(str(log), str(ledger)) == {}, rows
    assert sorted(row["element"] for row in alone) == sorted(ALONE) and attached == []
    assert {(row["inv"], *map(int, row["make"].split(":")[:2])) for row in alone} <= _make_starts(log)
    ledger.write_text("".join(json.dumps(row) + "\n" for row in rows if row not in alone))
    assert sorted(tracer.read_jobserver_escapes(str(log), str(ledger))) == ["dead.bst", "deep.bst", "low.bst"], (
        "orphan aside"
    )


def _unheld(log, ledger):
    """The escapes the same capture reads when no row says what its relay held."""
    rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    ledger.write_text("".join(json.dumps({k: v for k, v in row.items() if k != "held"}) + "\n" for row in rows))
    return tracer.read_jobserver_escapes(str(log), str(ledger))


def test_a_wrapped_make_that_borrows_with_no_gate_is_named_nothing(tmp_path):
    """The second make's relay is below the first's, whose rows alone count tokens: its own one row says what it held."""
    shim = pathlib.Path(jobserver_peak.client("make")).read_text().replace('--argv0 "$0"', "--argv0 make")
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "make").write_text(shim)
    (tmp_path / "bin" / "make").chmod(0o755)
    path = os.pathsep.join([str(jobserver_peak.WRAPPERS), str(tmp_path / "bin"), "/usr/bin", "/bin"])
    cases = {
        "wrapped.bst": ("Makefile", f"PATH={path} make -j2", EIGHT),
        "nested.bst": ("Makefile", f"PATH={path} make -j3", "all: ; @$(MAKE) -f eight.mk -j2\n"),
    }
    (tmp_path / "nested.bst").mkdir()
    (tmp_path / "nested.bst" / "eight.mk").write_text(EIGHT)
    log, ledger, attached = _gated_capture(tmp_path, "make", "fifo", cases=cases, gated=False)
    assert tracer.read_jobserver_escapes(str(log), str(ledger)) == {}
    assert [(row["element"], row["width"], "make" in row) for row in attached] == [("nested.bst", 2, False)], attached
    assert set(_unheld(log, ledger)) == set(cases)


def _borrowing(jobs):
    """A relay of 2 (pid 3) over a make that ran `jobs` jobs at once."""
    rows = [("a.bst", *SH), ("a.bst", 3, 2, 1.5, WRAP.format(2), "5,5@9:100", 2500)]
    rows += [("a.bst", 4, 3, 2.0, "make", "6,7@9:200", 3000)]
    return rows + [("a.bst", 10 + i, 4, 3.0 + i, f"cc {i}", "6,7@9:200", 4000 + i) for i in range(jobs)]


@pytest.mark.parametrize("event", ["acquire", "attached"])
@pytest.mark.parametrize(
    "jobs, held, named", [(4, 3, False), (5, 3, True), (3, 1, True), (3, None, True), (2, 0, False)]
)
def test_a_relays_bound_is_the_most_it_held_and_makes_own_slot(event, jobs, held, named):
    """`held` is on each row as it stood then: the largest one counts, in either order."""
    first = {"event": event, "tool": "make-relay", "inv": INV, "pid": 3, "start": 2500, "subpool": "9:200", "width": 2}
    rows = [first, {**first, "held": held}] if held is not None else [first]
    for ledger in (rows, rows[::-1]):
        assert _image_fold(_borrowing(jobs), ledger) == ({"a.bst": [(4, "own pool")]} if named else {})


def test_a_child_of_a_bound_image_that_reads_no_pool_is_that_images():
    """UX-2044: 4.3 closed the pool's fds and exec'd itself in place; its plain recipes carry the word of the pool that
    image's own row names. With that row missing they are another pool's."""
    starts = [
        ("a.bst", *SH),
        ("a.bst", 3, 2, 2.0, "make", "5,5@9:100", 3000),
        ("a.bst", 3, 2, 10.0, "make", "", 3000),
    ]
    starts += [("a.bst", 20 + i, 3, 11.0 + i, f"sh -c cc {i}", "3,4", 5000 + i) for i in range(2)]
    first, second = _attached(3, 3000, 1.99, "9:300", "3,4"), _attached(3, 3000, 9.99, "9:301", "3,4")
    assert _image_fold(starts, [first, second]) == {}
    assert _image_fold(starts, [first]) == {"a.bst": [(3, "own pool")]}


# --- UX-1859: rows from evidence only: text never creates, suppresses or labels a row -----------------------------

WRAP = "/bin/sh /.bga/wrappers/make -j{}"


def _relayed(width, tail="", relay=3, make=4, pipe="6,7@9:200", jobs=3, t=1.0):
    """A relay wrapper at `width` (its argv `tail` after), its make child on a new pipe, `jobs` cc jobs at once."""
    rows = [
        (relay, 2, 0.1, None, WRAP.format(width) + tail, "5,5@9:100", 0.0),
        (make, relay, 0.2, 9.0, "make", pipe, 0.1),
    ]
    return rows + [(make * 10 + i, make, t, t + 2.0, f"cc {i}", pipe, 1.0) for i in range(jobs)]


def test_a_make_on_a_relay_whose_job_slots_pass_the_relays_width_is_named():
    """`-j2 MAKEFLAGS=-j3` through the wrapper: the relay is told 2, the make runs 3 jobs: named by the relay's width."""
    over = _fold([ROOT, *_relayed(2, " MAKEFLAGS=-j3")])
    assert {e: [(r["pid"], r["reason"], r["width"]) for r in rows] for e, rows in over.items()} == {
        "e.bst": [(4, "own pool", None)]
    }
    assert _fold([ROOT, *_relayed(3, " MAKEFLAGS=-j3")]) == {}, "three jobs on a relay of three: inside the pool"
    assert _fold([ROOT, *_relayed(2, jobs=2)]) == {}, "two jobs on a relay of two"


def _tree_1843():
    """UX-1843: an outer `-j3` whose three recipes each run a sub-make at `-j2`, each on a relay of its own: six cc jobs
    at once, no make over its own relay's width."""
    rows = [ROOT, *_relayed(3, jobs=0)[:2]]
    for i in range(3):
        shell, relay, make = 10 + i, 20 + i, 30 + i
        rows += [(shell, 4, 0.3, 8.0, "sh -c make", "6,7@9:200", 0.0)]
        rows += [(relay, shell, 0.4, None, WRAP.format(2), "6,7@9:200", 0.0)]
        rows += [(make, relay, 0.5, 8.0, "make", f"6,7@9:30{i}", 0.1)]
        rows += [(40 + 2 * i + k, make, 1.0, 3.0, f"cc {k}", f"6,7@9:30{i}", 1.0) for k in range(2)]
    return rows


def test_ux_1843s_tree_is_named_at_sandbox_scope_with_its_makes_as_candidates():
    escapes = _fold(_tree_1843(), ceiling=4, gate="staged")
    [row] = escapes["e.bst"]
    assert (row["reason"], row["slots"], row["ceiling"], row["pid"]) == ("sandbox over the ceiling", 6, 4, 2), row
    assert [c["pid"] for c in row["candidates"]] == [4, 30, 31, 32], row["candidates"]
    assert _fold(_tree_1843()) == {}, "no ceiling handed: no sandbox rule"
    assert _fold(_tree_1843(), ceiling=6) == {}, "at the ceiling is inside it"
    [found] = findings._pool_escape_finding({"jobserver_escapes": escapes})
    assert found["elements"] == ["e.bst"]
    [line] = found["detail"]
    assert "its sandbox ran 6 job slots, 2 over the ceiling 4; makes alive then, none blamed" in line, line
    assert "(pid 30)" in line and "started a pool of its own" not in line + found["title"], (line, found["title"])
    assert "6 job slots against 4" in found["title"] and "none blamed" in found["step"]["text"], found


def test_an_interrupted_capture_with_no_end_records_reports_no_sandbox_row(tmp_path):
    """Codex on #417: STARTs swept with no ENDs settle every job unconfirmed, the total has no peak: not a crash."""
    log = tmp_path / "plane2.log"
    head = "element=e.bst inv=i jsauth=5,5@9:100 argv=whole"
    log.write_text(
        f"START pid=2 ppid=1 ts=1.000000 {head} cmd=make\n"
        f"START pid=3 ppid=2 ts=3.000000 {head} cmd=sleep 1\n"
        f"START pid=4 ppid=2 ts=5.000000 {head} cmd=sleep 1\n"
    )
    assert tracer.read_jobserver_escapes(str(log), None, 4) == {}


@pytest.mark.parametrize("named", [False, True], ids=["total", "residual"])
def test_the_candidates_are_the_makes_alive_at_the_peaks_own_instant(named):
    """Codex on #417: five jobs from A end (four at 3 s, the last at 5 s, after A and with B alive); the peak is at 1 s,
    a pending job's settling raised it, and B never overlapped it. A named make beside them takes the residual path."""
    rows = [ROOT, (30, 2, 0.5, 3.5, "make", "5,5@9:100", 0.0)]
    rows += [(40 + i, 30, 1.0, 3.0 if i < 4 else 5.0, f"cc {i}", "5,5@9:100", 0.0) for i in range(5)]
    rows += [(31, 2, 4.0, 6.0, "make", "5,5@9:100", 0.0)]
    rows += [(70, 2, 0.01, 0.09, "make -j8", "5,5@9:100", 0.0), (71, 70, 0.02, 0.08, "cc", "5,5@9:100", 0.0)][
        : 2 * named
    ]
    _, sandbox = _named(rows, slack=1.0)
    assert sandbox["slots"] == 5, sandbox
    assert [c["pid"] for c in sandbox["candidates"]] == [30], sandbox["candidates"]


def _siblings(count=3, jobs=2, first=20):
    """`count` relays of 2 beside it, each its own make running `jobs` jobs."""
    rows = []
    for i in range(count):
        rows += _relayed(2, relay=first + i, make=first + 10 + i, pipe=f"6,7@9:3{i}", jobs=jobs)
    return rows


def test_a_sandbox_row_counts_only_the_slots_no_named_make_accounts_for():
    """A make over its relay's width takes its own slots out of the sum; a second escaper past the ceiling still shows."""
    named = [ROOT, *_relayed(2, " MAKEFLAGS=-j3", jobs=5)]
    assert [r["reason"] for r in _fold(named, ceiling=4)["e.bst"]] == ["own pool"], "5 slots, all accounted"
    both = _fold([ROOT, *_relayed(2, " MAKEFLAGS=-j3"), *_siblings()], ceiling=4)["e.bst"]
    assert sorted(r["reason"] for r in both) == ["own pool", "sandbox over the ceiling"], both
    sandbox = next(r for r in both if r["argv"] == "sandbox")
    assert (sandbox["slots"], sandbox["total_slots"], sandbox["ceiling"]) == (6, 9, 4), sandbox
    [found] = findings._pool_escape_finding({"jobserver_escapes": {"e.bst": both}})
    assert "ran 9 job slots, 6 in no named make, 2 over the ceiling 4" in " ".join(found["detail"]), found["detail"]
    quiet = _fold([ROOT, *_relayed(2, " MAKEFLAGS=-j3"), *_siblings(jobs=1)], ceiling=4)["e.bst"]
    assert [r["pid"] for r in quiet] == [4], "three more slots: 6 in all, 3 of them accounted, 3 left under 4"


def _early_make(jobs, start=0.06, end=0.25):
    """`make -j8` on the root's pool (named by its argv width), `jobs` cc jobs at once from `start` to `end`."""
    rows = [(70, 2, start - 0.05, end + 0.4, "make -j8", "5,5@9:100", 0.1)]
    return rows + [(71 + i, 70, start, end, f"cc e{i}", "5,5@9:100", 0.3) for i in range(jobs)]


@pytest.mark.parametrize("jobs", [3, 7])
def test_a_named_make_in_another_phase_hides_no_slots(jobs):
    """Codex on #417: a named make's jobs before UX-1843's six leave those six unaccounted at the instant they ran (a
    named peak subtracted from the sandbox's read 6 - 3 or 8 - 7, no row); overlapping, they are subtracted then."""
    named, sandbox = _named([*_tree_1843(), *_early_make(jobs)], gate="staged")
    assert named == {2: "sandbox over the ceiling", 70: "own pool"}, named
    assert (sandbox["slots"], sandbox["total_slots"]) == (6, max(6, jobs)), sandbox
    assert [c["pid"] for c in sandbox["candidates"]] == [4, 30, 31, 32], sandbox["candidates"]
    named, sandbox = _named([*_tree_1843(), *_early_make(jobs, start=1.0, end=3.0)])
    assert (sandbox["slots"], sandbox["total_slots"]) == (6, 6 + jobs), sandbox


def test_two_sibling_makes_past_the_ceiling_say_only_what_is_measured():
    """3 and 2 jobs from two top-level makes, ceiling 4: the element ran 5 slots; no pool is said to be left."""
    rows = [ROOT, *_relayed(3, jobs=3), *_relayed(2, relay=20, make=30, pipe="6,7@9:300", jobs=2)]
    escapes = _fold(rows, ceiling=4)
    [row] = escapes["e.bst"]
    assert (row["reason"], row["slots"]) == ("sandbox over the ceiling", 5), row
    [found] = findings._pool_escape_finding({"jobserver_escapes": escapes})
    text = " ".join([found["title"], *found["detail"], found["step"]["text"]])
    assert "5 job slots, 1 over the ceiling 4" in text and "none blamed" in text, text
    assert "left the" not in text and "started a pool" not in text, text


FOREIGN = "fifo:/g@9:7"


def _named(rows, **kw):
    """`{pid: reason}` and the sandbox row, if any, of the fold at ceiling 4."""
    out = _fold(rows, ceiling=4, **kw).get("e.bst", [])
    return {r["pid"]: r["reason"] for r in out}, next((r for r in out if r["argv"] == "sandbox"), None)


def test_a_slot_named_inside_another_named_subtree_is_subtracted_once():
    """A (a shell with a foreign-pool child) holds a relay of 2 whose make runs 3 jobs; beside it three -j2 relays with 2
    jobs each: 9 slots, the 3 named once (not twice), 6 left against 4."""
    inner = [(10, 2, 0.1, 9.0, "sh -c a", "5,5@9:100", 0.0), (11, 10, 0.2, 9.0, "cc x", FOREIGN, 0.1)]
    inner += [(r[0], 10, *r[2:]) if r[1] == 2 else r for r in _relayed(2, relay=5, make=7, pipe="6,7@9:500", jobs=3)]
    rows = [ROOT, *inner, *_siblings()]
    named, sandbox = _named(rows)
    assert named == {2: "sandbox over the ceiling", 7: "own pool", 10: "own pool"}, named
    assert (sandbox["slots"], sandbox["total_slots"]) == (6, 9), sandbox


def test_a_relay_makes_own_jobs_are_not_its_subtrees():
    """P is over its relay of 2 by its own 3 jobs; a sub-make's 2 more are below it, not in that count: 8 slots in all, 3
    named, 5 left against 4 (counting the subtree would leave 3, no row)."""
    rows = [ROOT, *_relayed(2, jobs=3)]
    rows += [
        (50, 4, 1.0, 3.0, "sh -c make", "6,7@9:200", 0.0),
        *_relayed(2, relay=51, make=52, pipe="6,7@9:520", jobs=2)[:2],
    ]
    rows = [(r[0], 50, *r[2:]) if r[0] == 51 else r for r in rows]
    rows += [(520 + i, 52, 1.0, 3.0, f"cc {i}", "6,7@9:520", 1.0) for i in range(2)]
    rows += _relayed(3, relay=60, make=61, pipe="6,7@9:610", jobs=3)
    named, sandbox = _named(rows)
    assert named[4] == "own pool" and sandbox is not None and (sandbox["slots"], sandbox["total_slots"]) == (5, 8), (
        named,
        sandbox,
    )


def test_a_make_named_for_a_foreign_child_accounts_its_whole_subtree():
    """P on a relay of 8 has one job, a shell that runs a make of a pool of its own with 4 jobs: P is named by that
    child, and its subtree's 4 slots are accounted, not just its one own job; 7 slots in all, 3 left under 4."""
    rows = [ROOT, *_relayed(8, jobs=0)]
    rows += [(5, 4, 0.3, 8.0, "sh -c make", FOREIGN, 0.0), (6, 5, 0.4, 8.0, "make", FOREIGN, 0.1)]
    rows += [(60 + i, 6, 1.0, 3.0, f"cc {i}", FOREIGN, 1.0) for i in range(4)]
    rows += _relayed(3, relay=20, make=30, pipe="6,7@9:300", jobs=3)
    named, sandbox = _named(rows)
    assert named == {4: "own pool"} and sandbox is None, (named, sandbox)


def test_a_make_named_for_its_argv_width_accounts_its_whole_subtree():
    """`make -j8` on the root's own pool, its one job a shell running a make with 6 jobs: named by its argv, its 6 slots
    all accounted (own count 0), so no slots are left to name the sandbox."""
    rows = [ROOT, (3, 2, 0.1, 9.0, "make -j8", "5,5@9:100", 0.1), (4, 3, 0.2, 8.0, "sh -c make", "5,5@9:100", 0.0)]
    rows += [(5, 4, 0.3, 8.0, "make", "5,5@9:100", 0.1)]
    rows += [(10 + i, 5, 1.0, 3.0, f"cc {i}", "5,5@9:100", 1.0) for i in range(6)]
    named, sandbox = _named(rows)
    assert named == {3: "own pool"} and sandbox is None, (named, sandbox)


@pytest.mark.parametrize("framing", ["unread", "cut", "whole"])
def test_a_sandbox_row_carries_no_process_framing(framing):
    """J5: the first process's argv framing never relabels an element-scope row as one whose argv went unread."""
    rows = [(*ROOT, framing), *_tree_1843()[1:]]
    escapes = _fold(rows, ceiling=4)
    [row] = escapes["e.bst"]
    assert (row["argv"], row["slots"], row["ceiling"], len(row["candidates"])) == ("sandbox", 6, 4, 4), row
    [found] = findings._pool_escape_finding({"jobserver_escapes": escapes})
    assert "its sandbox ran 6 job slots" in found["detail"][0] and "could not read" not in found["title"], found


def test_a_makeflags_assignment_never_creates_suppresses_or_labels_a_row():
    """UX-1919 (a): `MAKEFLAGS=-j8 $(X) X=-j1` runs at 1; the text read as 8 and named it."""
    cmd = "make MAKEFLAGS=-j8 $(X) X=-j1"
    rows = [ROOT, (3, 2, 0.1, 9.0, cmd, "5,5@9:100", 0.1), (4, 3, 1.0, 3.0, "cc", "5,5@9:100", 1.0)]
    assert _fold(rows) == {} and pool_escapes.width(cmd) is None
    assert pool_escapes.jobs_word(["MAKEFLAGS=-j8"]) == "" and pool_escapes.jobs_word(["-j3", "MAKEFLAGS=-j8"]) == "3"
    named = [ROOT, (3, 2, 0.1, 9.0, "make -j8", "5,5@9:100", 0.1), (4, 3, 1.0, 3.0, "cc", "5,5@9:100", 1.0)]
    assert _widths(_fold(named)) == {"e.bst": [8]}, "an option's -j8 beside the root's auth is still named"


@pytest.mark.parametrize(
    "args, reported",
    [
        (["MAKEFLAGS=-j"], True),
        (["MAKEFLAGS+=-k -j"], True),
        (["MAKEFLAGS=-j8 -j"], True),
        (["MAKEFLAGS=-j8"], False),
        (["MAKEFLAGS=-j$(N)"], False),
        (["MAKEFLAGS=-j $(X)"], False),
        (["MAKEFLAGS=$(J) -j"], False),
        (["MAKEFLAGS=-j", "MAKEFLAGS+=$(X)"], False),
        (["-j2", "MAKEFLAGS=-j"], False),
        (["-j", "all"], False),
    ],
    ids=repr,
)
def test_a_literal_bare_j_in_a_makeflags_assignment_is_reported_and_names_no_row(args, reported):
    cmd = " ".join(["make", *[arg.replace(" ", "\\x20") for arg in args]])  # framed: one word per arg
    rows = [ROOT, (3, 2, 0.1, 9.0, cmd, "5,5@9:100", 0.1), (4, 3, 1.0, 3.0, "cc", "5,5@9:100", 1.0)]
    fold = pool_escapes.Fold()
    for pid, ppid, start, _end, line, auth, _cpu in rows:
        fold.start("inv", ("e.bst", pid, ppid, start, line, auth, "whole"))
    assert pool_escapes.assigned_bare_j(args) is reported
    assert [found["pid"] for found in fold.notes()["bare_j_assigned"]] == ([3] if reported else [])
    if reported:
        assert fold.escapes() == {}, "reported residue is no row"


def test_a_cut_argv_reports_no_bare_j():
    fold = pool_escapes.Fold()
    for pid, ppid, auth in ((2, 1, "5,5@9:100"), (3, 2, "5,5@9:100")):
        fold.start("inv", ("e.bst", pid, ppid, 1.0, "make MAKEFLAGS=-j", auth, "cut"))
    assert fold.notes()["bare_j_count"] == 0
    fold.start("inv", ("e.bst", 4, 2, 1.0, "make MAKEFLAGS=-j", "5,5@9:100", "whole"))
    assert fold.notes()["bare_j_count"] == 1


def test_a_reused_pid_is_another_make_and_the_residue_list_is_bounded():
    fold = pool_escapes.Fold()
    for i in range(pool_escapes.RESIDUE + 5):
        fold.start("inv", ("e.bst", 7, 2, float(i), "make MAKEFLAGS=-j", "5,5@9:100", "whole"))
    notes = fold.notes()
    assert notes["bare_j_count"] == pool_escapes.RESIDUE + 5 and len(notes["bare_j_assigned"]) == pool_escapes.RESIDUE


def test_the_capture_records_the_ceiling_and_the_gates_state_once(tmp_path):
    log = tmp_path / "plane2.log"
    log.write_text(
        "START pid=2 ppid=1 ts=1.000000 element=e.bst inv=i jsauth=5,5@9:100 argv=whole cmd=make MAKEFLAGS=-j\n"
    )
    notes: dict = {}
    assert tracer.read_jobserver_escapes(str(log), None, 4, "staged", notes) == {}
    assert (notes["ceiling"], notes["gate"], notes["bare_j_count"]) == (4, "staged", 1), notes
    gate = tmp_path / "jsgate_state"
    assert tracer.read_gate_state(str(gate)) == "unrecorded"
    words = ["--setenv", "BGA_TOKEN", "x", "--setenv", "BST_TRACE_JOBSERVER_POOL", "1:2"]
    bwrap_shim.record_gate_state(words[:3], str(tmp_path))
    first = gate.read_text()
    assert "BST_TRACE_JOBSERVER_POOL" in first and first.count("\n") == 1, first
    (tmp_path / "jsgate.so").write_text("")
    bwrap_shim.record_gate_state(words, str(tmp_path))
    assert gate.read_text() == first, "the first sandbox's state stands: once per capture"
    gate.unlink()
    bwrap_shim.record_gate_state(words, str(tmp_path))
    assert tracer.read_gate_state(str(gate)) == "staged" and bwrap_shim.gate_reason(words, str(tmp_path)) is None
    gate.unlink()
    bwrap_shim.record_gate_state([], str(tmp_path))
    assert not gate.exists(), "a sandbox handed no pool says nothing about the gate"


def test_a_gate_state_that_cannot_be_written_never_stops_a_build(tmp_path, monkeypatch):
    """Recording the state is best effort: ENOSPC on its write leaves it unrecorded, raising nothing."""
    words = ["--setenv", "BGA_TOKEN", "x", "--setenv", "BST_TRACE_JOBSERVER_POOL", "1:2"]
    real = os.open
    monkeypatch.setattr(bwrap_shim.os, "open", lambda path, *a, **k: real("/dev/full", os.O_WRONLY))
    bwrap_shim.record_gate_state(words, str(tmp_path))
    monkeypatch.undo()
    assert tracer.read_gate_state(str(tmp_path / "jsgate_state")) == "unrecorded"


def test_gate_reason_names_each_way_the_gate_does_not_load(tmp_path):
    words = ["--setenv", "BGA_TOKEN", "x", "--setenv", "BST_TRACE_JOBSERVER_POOL", "1:2"]
    assert "BGA_TOKEN" in bwrap_shim.gate_reason(words[:3], str(tmp_path))
    assert "jsgate.so is not staged in the bind" in bwrap_shim.gate_reason(words, str(tmp_path))
    (tmp_path / "jsgate.so").write_text("")
    assert bwrap_shim.gate_reason(words, str(tmp_path)) is None


def test_a_state_line_is_read_back_bounded(tmp_path):
    state = tmp_path / "jsgate_state"
    state.write_text("x" * 100_000)
    assert len(tracer.read_gate_state(str(state))) == tracer.GATE_STATE_MAX


def _main_report(tmp_path, monkeypatch, state):
    """`tracer.main` with `--jobserver 16`, its build faked: the fake writes `state` where `main` says the shim's line goes."""
    seen = {}

    def fake_build(project_dir, cmd, raw_log_path, wrapped_log_path=None, **kwargs):
        seen["path"] = kwargs.get("jsgate_state_path")
        if state is not None and seen["path"]:
            pathlib.Path(seen["path"]).write_text(state)
        return 0

    monkeypatch.setattr(tracer, "read_jobserver_metadata_for_build", lambda *a: (8, None, None, {}, {}))
    monkeypatch.setattr(tracer, "run_traced_build", fake_build)
    raw = tmp_path / "raw.log"
    raw.write_text(
        "START pid=2 ppid=1 ts=1.000000 element=e.bst inv=i jsauth=5,5@9:100 argv=whole cmd=make MAKEFLAGS=-j\n"
    )
    output = tmp_path / "report.json"
    argv = ["run", "--raw-log", str(raw), "--jobserver", "16", "--jobserver-seed", "15"]
    assert tracer.main([*argv, str(tmp_path), str(output), "--", "bst", "build", "app.bst"]) == 0
    return json.loads(output.read_text())


def test_the_tracer_reads_the_ceiling_and_the_gates_state_into_the_report(tmp_path, monkeypatch):
    report = _main_report(tmp_path, monkeypatch, "staged\n")
    gate = report["jobserver_gate"]
    assert (gate["ceiling"], gate["gate"], gate["bare_j_count"]) == (16, "staged", 1), gate
    assert report["jobserver_escapes"] == {}


def test_a_report_with_no_jsauth_read_has_no_gate_block(tmp_path):
    raw = tmp_path / "raw.log"
    raw.write_text("START pid=2 ppid=1 ts=1.0 element=e.bst inv=i argv=whole cmd=make\n")
    report: dict = {}
    tracer.report_escapes(report, 16, str(raw), None, None)
    assert report == {"jobserver_escapes": None, "jobserver_gate": None}


def _build_copying(tmp_path, monkeypatch, put):
    """`run_traced_build` with no hook or sandbox; `put(bind_src)` places the shim's state in the bind."""
    from tests.unit.test_the_raw_log_is_moved_out_of_the_scratch import _stub_build

    def make_log(path):
        pathlib.Path(path).write_text("")
        put(pathlib.Path(path).parent)

    project, raw = _stub_build(tmp_path, monkeypatch, make_log, lambda: None)
    state = tmp_path / "state-out"
    tracer.run_traced_build(str(project), ["bst", "build", "x.bst"], str(raw), jsgate_state_path=str(state))
    return tracer.read_gate_state(str(state))


def test_the_builds_copy_out_takes_the_shims_line_and_only_a_regular_file(tmp_path, monkeypatch):
    def regular(bind):
        (bind / "jsgate_state").write_text("staged\n")

    def link(bind):
        (tmp_path / "secret").write_text("staged\n")
        (bind / "jsgate_state").symlink_to(tmp_path / "secret")

    def directory(bind):
        (bind / "jsgate_state").mkdir()

    assert _build_copying(tmp_path, monkeypatch, regular) == "staged"
    for put in (link, directory):
        sub = tmp_path / put.__name__
        sub.mkdir()
        assert _build_copying(sub, monkeypatch, put) == "unrecorded", put.__name__


def test_the_preflight_reads_a_j1_beside_an_append_from_its_text():
    """UX-1849: an assignment's `-j1` pins the make, and UX-1844: any other finds the pool by name, so no hazard."""
    element = {"name": "x.bst", "kind": "manual", "env": {}, "public": ""}
    for build in ("make MAKEFLAGS+=-j1", "make -j1 MAKEFLAGS+=-k", "make MAKEFLAGS+=-j8"):
        found, _ = pre.scan_element({**element, "config": {"build-commands": [build]}})
        assert list(found) == [], (build, found)
