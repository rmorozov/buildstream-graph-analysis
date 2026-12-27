"""UX-1844, UX-3783, UX-1848, UX-3662: a make whose flags lost the pool, or would read it twice, stays inside it.

Real makes (4.2.1, 4.3, 4.4.1; pins staged on first use) under a pool of 4, ten jobs, by path with this tree's jsgate and
behind the `make` wrapper with and without it. Each cell reads the most jobs at once, the jobs run, the exit and the
pool's bytes; one job is a make that found no pool. The inputs are the task files' commands and the design's attacks, by number.
"""

import os
import subprocess

import pytest

from tests import jobserver_peak
from tests.unit import test_a_wrapped_make_ends_as_it_does_with_no_pool as cells
from tests.unit.test_a_wrapped_make_ends_as_it_does_with_no_pool import (  # noqa: F401
    cell,
    make_dir,
    tools_built,
)

pytestmark = pytest.mark.timeout(120)
SUB = "all: ; @$(MAKE) --no-print-directory -f jobs.mk {}\n"
JOBS = """\
J := j0 j1 j2 j3 j4 j5 j6 j7 j8 j9
all: $(J)
$(J): ; @echo "$$(date +%s.%N) +1" >> $(LOG); sleep 0.3; echo "$$(date +%s.%N) -1" >> $(LOG)
"""
FLAT = "make -f jobs.mk "
CEILING = "BST_TRACE_JOBSERVER_SUBPOOL=ceiling "
DEEP = "all: ; @$(MAKE) --no-print-directory two\ntwo: ; @$(MAKE) --no-print-directory -f jobs.mk\n"
STRIPPED = "env -u MAKEFLAGS " + FLAT + "-j8"
#: name: (the step, the Makefile, the most it may run)
HIDDEN = {
    "UX-1844": ("make MAKEFLAGS=-j3", SUB.format("-j6"), 4),
    "UX-1844 -k": ("make -j3 MAKEFLAGS=-k", SUB.format("-j6"), 4),
    "UX-3783 -j3": (FLAT + "-j3 MAKEFLAGS+=-k", "", 4),
    "UX-3783 -j8": (FLAT + "-j8 MAKEFLAGS+=-k", "", 4),
    "UX-3783 =": ("make MAKEFLAGS=-j8", SUB.format(""), 4),
    "UX-1848": (FLAT + "'MAKEFLAGS=-j$(N)' N=8", "", 4),
    "UX-1848 !=": (FLAT + "'MAKEFLAGS!=echo -j8'", "", 4),
    "UX-1844 deep": ("make MAKEFLAGS=-j8", DEEP, 4),
    "UX-1844 ceiling": (CEILING + "make MAKEFLAGS=-j3", SUB.format(""), 3),
    "UX-1844 deep ceiling": (CEILING + "make MAKEFLAGS=-j3", DEEP, 3),
    "UX-1848 GNUMAKEFLAGS": (FLAT + "'GNUMAKEFLAGS=-j$(N)' N=8", "", 4),
    "UX-1848 backslash": (FLAT + "'MAKEFLAGS=-\\j8'", "", 4),
    "UX-1848 beside -j3": (FLAT + "-j3 'MAKEFLAGS=-j$(N)' N=8", "", 4),
    "UX-1848 depth": ("make 'GNUMAKEFLAGS=$(J)'", "all: ; @J=-j8 $(MAKE) --no-print-directory -f jobs.mk\n", 4),
    "UX-3662": ("make -j1", "all: ; @$(MAKE) --no-print-directory -f own.mk\n", 4),
    "stripped": (STRIPPED, "", 4),
    "attack 1": ("make", SUB.format('-j3 MAKEFLAGS="$(MAKEFLAGS)"'), 4),
    "attack 1 top": (FLAT + '-j3 MAKEFLAGS="$MAKEFLAGS -k"', "", 4),
    "attack 2": ("GNUMAKEFLAGS=MAKEFLAGS+=-k " + FLAT + "-j3", "", 4),
    "attack 3": (FLAT + "-j3 A=MAKE '$(A)FLAGS+=-k'", "", 4),
    "a blank before =": (FLAT + '-j3 "MAKEFLAGS = $MAKEFLAGS"', "", 4),
    "a blank before =, below": ("make", SUB.format("-j3 'GNUMAKEFLAGS := $(MAKEFLAGS)'"), 4),
    "a blank before +=, below -j2": ("make -j2", SUB.format("-j8 'MAKEFLAGS += -k'"), 4),
    "attack 1 inherited": ('make GNUMAKEFLAGS="-k $MAKEFLAGS"', SUB.format("-j3"), 4),
    "attack 1 GNU": (FLAT + '-j3 GNUMAKEFLAGS="$MAKEFLAGS -k"', "", 4),
    "nothing but the auth": (FLAT + '-j3 MAKEFLAGS+="$MAKEFLAGS"', "", 4),
    "nothing but the auth, blanks": (FLAT + '-j3 "MAKEFLAGS += $MAKEFLAGS"', "", 4),
    "in GNUMAKEFLAGS": ('GNUMAKEFLAGS="MAKEFLAGS+=${MAKEFLAGS# }" ' + FLAT + "-j3", "", 4),
    "escaped in GNUMAKEFLAGS": (
        "GNUMAKEFLAGS=\"MAKEFLAGS+=-k\\\\ $(echo $MAKEFLAGS | grep -o '[-]-jobserver-auth=[^ ]*')\" " + FLAT + "-j3",
        "",
        4,
    ),
    "in --eval=": (FLAT + '-j3 --eval="MAKEFLAGS += $MAKEFLAGS"', "", 4),
    "a tab-like blank": (FLAT + '-j3 "$(printf \'\\v\\f\\rMAKEFLAGS\')+=$MAKEFLAGS"', "", 4),
    "emptied in the recipe": ("MAKEFLAGS= " + FLAT + "-j8", "", 4),
    "reset in the recipe": ("export MAKEFLAGS=-k; " + FLAT + "-j6 MAKEFLAGS+=-k", "", 4),
    "GNUMAKEFLAGS in the environment": ("GNUMAKEFLAGS=-k " + FLAT + "-j8", "", 4),
    "a long inherited value": ("make -j2 \"X=$(seq -s ' ' 20000)\"", SUB.format("-j2"), 4),
    "attack 11": ("BST_TRACE_JOBSERVER_SUBPOOL=off " + FLAT + "-j3 MAKEFLAGS+=-k", "", 3),
    "attack 15": (FLAT + "-j3 MAKEFLAGS+=-k X=$(printf %0100000d 0) Y=$(printf %0100000d 0)", "", 4),
    "attack 26": ("make CFLAGS=-O2", SUB.format('-j8 MAKEFLAGS="$(MAKEFLAGS)"'), 4),
    "attack 27 -k": ("make -j2", SUB.format('-j8 MAKEFLAGS="$(MAKEFLAGS) -k"'), 4),
    "UX-2042, a sub-make's hang": ("timeout 60 make MAKEFLAGS=-j100000", SUB.format(""), 4),
    "attack 27": ("make -j2", SUB.format('-j8 MAKEFLAGS="$(MAKEFLAGS)"'), 4),
}
RELAY = "$BGA_TOKEN relay 3 --mode ceiling -- sh -c "
#: a name that is no pool any more: its relay killed, its path empty, its path another FIFO's
DEAD = {
    "attack 4": f"{RELAY}'(sleep 0.5; {STRIPPED} 2>late; echo > done) & kill -9 $PPID'",
    "attack 16 gone": f"mv vault away; {STRIPPED} 2>late; echo > done",
    "attack 5": f"{RELAY}'(sleep 0.5; {STRIPPED} 2>late; echo > done) &'",
    "attack 16 other": f"mv vault away; mkfifo vault; {STRIPPED} 2>late; echo > done",
    "attack 16 file": f"mv vault away; echo +++ > vault; {STRIPPED} 2>late; echo > done",
}


def _named(made, step, makefile="", gated=True, wrapped=False):
    """`(peak, jobs, exit, stderr)` of `step` beside a pool the environment names as the shim does."""
    pool = os.fstat(made.fd)
    work, env = made.work, made.env
    (work / "Makefile").write_text(makefile)
    (work / "jobs.mk").write_text(JOBS)
    (work / "own.mk").write_text(f"MAKEFLAGS += -j8\n{JOBS}")
    (work / "log").write_text("")
    env.update(LOG=str(work / "log"), BGA_POOL=f"{pool.st_dev}:{pool.st_ino}:{work / 'vault'}")
    if not wrapped:
        env["PATH"] = env["PATH"].split(os.pathsep, 1)[1]
    if not gated:
        env.pop("LD_PRELOAD")
    done = subprocess.run(["sh", "-c", step], cwd=work, env=env, pass_fds=made.fds, capture_output=True, text=True)
    peak, widths, left = jobserver_peak.peak(work / "log")
    assert left == 0, "every job that started ended"
    return peak, len(widths), done.returncode, done.stderr


@pytest.mark.parametrize("case", HIDDEN)
@pytest.mark.parametrize("wrapped", [False, True], ids=["path", "wrapped"])
def test_no_flag_takes_a_gated_make_out_of_the_pool(cell, tools_built, make_dir, case, wrapped):  # noqa: F811
    step, makefile, most = HIDDEN[case]
    made = cell(tools_built, "fifo" if wrapped else "pair")
    peak, jobs, code, said = _named(made, step, makefile, wrapped=wrapped)
    least = 1 if case == "UX-3662" and "4.2.1" in make_dir.name else 2  # 4.2.1 reads no width in a Makefile
    assert (least <= peak <= most, jobs, code) == (True, 10, 0), (peak, jobs, code, said)
    assert made.home() == len(cells.SEED)


@pytest.mark.parametrize("append", ["", " MAKEFLAGS+=-k"])
def test_a_wrapped_make_with_no_gate_joins_the_named_pool(cell, tools_built, append):  # noqa: F811
    made = cell(tools_built, "pair")
    peak, jobs, code, said = _named(made, STRIPPED + append, gated=False, wrapped=True)
    assert (1 < peak <= 4, jobs, code) == (True, 10, 0), (peak, said)
    assert made.home() == len(cells.SEED)


def test_a_word_that_may_give_a_width_joins_nothing_with_no_gate(cell, tools_built):  # noqa: F811
    """Joined, a make that keeps its own argv would read the auth a second time and run with no limit."""
    step = f"env -u MAKEFLAGS {FLAT}-j3 'MAKEFLAGS+=-k$(E)'"
    peak, jobs, code, said = _named(cell(tools_built, "pair"), step, gated=False, wrapped=True)
    assert (1 < peak <= 3, jobs, code) == (True, 10, 0), (peak, said)


@pytest.mark.parametrize("name", [True, False], ids=["named", "no name"])
def test_a_make_below_a_pin_joins_the_pool(cell, tools_built, name):  # noqa: F811
    """The shim sets no BGA_POOL where the bind's FIFO is another pool: the pin's word is then the pool."""
    step = ("" if name else "unset BGA_POOL; ") + "make -j1"
    peak, jobs, code, said = _named(cell(tools_built, "pair"), step, SUB.format("-j8"), gated=False, wrapped=True)
    assert (1 < peak <= 4, jobs, code) == (True, 10, 0), (peak, said)


def test_a_recipe_of_a_make_cut_from_the_pool_holds_none_of_its_fds(cell, tools_built):  # noqa: F811
    made = cell(tools_built, "pair")
    _named(made, "make -j3", "all: ; @readlink /proc/self/fd/* > fds 2>/dev/null || :\n")
    held = (made.work / "fds").read_text().splitlines()
    assert held and str(made.work / "vault") not in held, held


@pytest.mark.parametrize("gated", [False, True])
def test_a_make_left_beside_the_pool_joins_nothing(cell, tools_built, gated):  # noqa: F811
    """`off`, attack 10: joined, it would read the auth a second time and run with no limit."""
    step = "BST_TRACE_JOBSERVER_SUBPOOL=off env -u MAKEFLAGS " + FLAT + "-j3 MAKEFLAGS+=-k"
    peak, jobs, code, said = _named(cell(tools_built, "pair"), step, gated=gated, wrapped=True)
    assert (1 < peak <= 3, jobs, code) == (True, 10, 0), (peak, said)


def test_a_make_below_a_relay_is_held_by_the_relays_pool(cell, tools_built):  # noqa: F811
    made = cell(tools_built, "pair")
    peak, jobs, code, said = _named(made, f"{RELAY}'{STRIPPED}'")
    assert (1 < peak <= 3, jobs, code) == (True, 10, 0), (peak, said)
    assert made.home() == len(cells.SEED)


@pytest.mark.parametrize("case", DEAD)
def test_a_name_that_is_no_longer_the_pool_leaves_one_job(cell, tools_built, case):  # noqa: F811
    made = cell(tools_built, "pair")
    peak, jobs, *_ = _named(made, DEAD[case] + "; while ! [ -e done ]; do sleep 0.05; done")
    said = (made.work / "late").read_text()
    assert (peak, jobs) == (1, 10), said
    assert said.count("runs on its own slot") == 1, said


def test_a_variable_of_the_users_own_keeps_the_pools_word(cell, tools_built):  # noqa: F811
    """Only what make itself reads is cut: a recipe is handed the flags it was given by another name."""
    made = cell(tools_built, "pair")
    _named(made, 'make -j3 MINE="$MAKEFLAGS"', "all: ; @echo '$(MINE)' > mine\n")
    assert "--jobserver-auth=" in (made.work / "mine").read_text()


@pytest.mark.parametrize("named", ["another", "the pool"])
def test_a_fifo_auth_the_relay_refuses_leaves_make_its_own_width(cell, tools_built, named):  # noqa: F811
    """UX-1932: judged after `-j2` was dropped, a refused auth ran the make on that pool with no ceiling."""
    made = cell(tools_built, "fifo")
    pool = os.fstat(made.fd)
    relay = f"{pool.st_dev}:{pool.st_ino}" if named == "the pool" else "1:1"
    auth = "BST_TRACE_JOBSERVER_SUBPOOL=ceiling MAKEFLAGS=' --jobserver-auth=fifo:/proc/self/fd/9'"
    step = f"exec 9<>vault; {auth} BGA_TOKEN_RELAY=4@{relay} {FLAT}-j2"
    peak, jobs, code, said = _named(made, step, gated=False, wrapped=True)
    assert (peak, jobs, code) == (2, 10, 0), said
    assert "uncapped" not in said and made.home() == len(cells.SEED), said
