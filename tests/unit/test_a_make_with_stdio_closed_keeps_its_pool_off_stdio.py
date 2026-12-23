"""UX-2063, UX-2290..2296: a make with stdio closed keeps its pool's width, and a recipe still fails.

Real make behind the wrappers under a FIFO pool of 4 (three bytes): a top `-j8` runs two sub-makes `-j8` of six 0.4 s
jobs each, on `+` lines (4.2.1, 4.3) and on `+` and plain lines (4.4.1), under -O none, target and recurse, with fds 0,
1, 2, 0+1, 0+2, 1+2 or 0+1+2 closed: gated (jsgate preloaded, the probe saying yes, every wrapped make gated), past a
clean or a dead auth word, and relayed (no preload), each peaks at most 4, rc 0, and the vault gets its three bytes
back; gated, 4.4.1's plain line under -Otarget with fds 1+2 closed ends rc 2, no job run, as plain make. A make that
prints its own lines with two of fds 0-2 closed keeps the same width; a relayed `make -Orecurse` with no -jN (the `as
--hold` route) on 4.2.1 and 4.3 with fds 1+2 closed ends rc 0. A recipe's shell `echo x` with stdout closed ends make rc
2 under -O none, target, line and recurse, gated or relayed, on 4.2.1, 4.3 and 4.4.1; gated, `echo x >&2` ends as plain
make with stderr closed under every -O mode. A gated make with fds 1+2 closed holds neither but fd 2 read-only (4.2.1, 4.3); a stand-in GNU make's FIFOs from
pipe, pipe2, dup, open and openat land above 2, a regular file low. Every cell runs under RLIMIT_AS 2 GiB: a 4.2.1
recursing under -O grows until it is killed. Every width cell that runs jobs peaks above 1: a relay that never answers
is not one. A gated 4.4.1 joining the pool past a dead `/dev/stderr` word (fds 0+1 closed) or nine dead words (fds 0+2)
keeps it off stdio; one whose backslashed auth word, or relative word after -C, names /dev/stdout, fd 1 closed, runs as
plain, no spin. UX-2391: a dead `3,4` after the live word peaks at 4 on every route, by path too. UX-2390: where jsgate is
loaded, a held or relayed 4.4.1 with fds 1+2 closed ends `echo x >&2` rc 2 under every -O mode. UX-2393: a held or
gated make whose pair names a closed fd 2, in any spelling, leaves every token where it was and does not spin, under -O,
with a makefile remade, and with a `+` sub-make, a 4.4.1 too; under -O its jobs keep a stderr to write to.
"""

import os
import resource
import subprocess
import sys
import time

import pytest

from tests import jobserver_peak
from tests.unit import test_a_make_that_mints_its_own_pool_is_fed_from_ours as minted
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate, helper, makes  # noqa: F401
from tools.native_trace import prebuilt

pytestmark = pytest.mark.timeout(240)
O_ACCMODE = os.O_RDONLY | os.O_WRONLY | os.O_RDWR
CLEAN = " --jobserver-auth=fifo:{vault}"
DEAD = " --jobserver-auth=fifo:/nonexistent/GMfifo1 --jobserver-auth=fifo:{vault}"
VERSIONS = ["4.2.1", "4.3", "4.4.1"]
CLOSES = [(0,), (1,), (2,), (0, 1), (0, 2), (1, 2), (0, 1, 2)]
MODES = [(), ("-Otarget",), ("-Orecurse",)]


def _pool(tmp_path):
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+++")
    return vault


def _env(tmp_path, make_dir, helper, gate, flags):  # noqa: F811
    env = minted._env(make_dir, helper, gate, flags.format(vault=tmp_path / "vault"))
    env["PATH"] = f"{jobserver_peak.WRAPPERS}:{env['PATH']}"
    return env


def _closing(close):
    def pre():
        resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
        for fd in close:
            os.close(fd)

    return pre


def _sync_cell(tmp_path, make_dir, helper, gate, flags, close, line="+", opts=("-Orecurse",), top=("-j8",), talk=""):  # noqa: F811
    """(rc, peak, jobs run, vault bytes back, stderr) of two sub-makes on `line` recipe lines under a `top opts` make;
    a gated cell first asserts the probe says yes, then that every wrapped make took the gate."""
    if gate:
        minted.gate_says_yes(make_dir / "make", helper, gate, tmp_path)
    token, verdicts = minted._counted(tmp_path, helper)
    minted._jobs(tmp_path / "in.mk", 6, f"LOG := {tmp_path / 'jobs.log'}\n{talk}", tail="x:\n\t@:\n")
    sub = "make -f in.mk -j8 && make -f in.mk x x" if talk else "make --no-print-directory -f in.mk -j8"
    (tmp_path / "o.mk").write_text(f"all: s0 s1\ns0 s1: ; {line}@{sub}\n")
    vault = _pool(tmp_path)
    try:
        proc = subprocess.run(
            ["make", "-f", "o.mk", *top, *opts], cwd=tmp_path, capture_output=True, text=True, timeout=120,
            env=_env(tmp_path, make_dir, token, gate, flags), preexec_fn=_closing(close),
        )  # fmt: skip
        minted._quiet(tmp_path / "vault")
        time.sleep(0.2)
        try:
            back = os.read(vault, 64)
        except BlockingIOError:
            back = b""
    finally:
        os.close(vault)
    peak, ran, running = minted._peak(tmp_path / "jobs.log")
    assert running == 0, proc.stderr
    said = set(verdicts.read_text().split("\n")[:-1]) if verdicts.exists() else set()
    assert not gate or said == {"gate 0"}, (said, proc.stderr)
    return proc.returncode, peak, ran, sorted(back), proc.stderr


def _walk(routes):
    """(route, version, line, opts, close): `+` lines on 4.2.1 and 4.3 (a plain line there gets no pool before 4.4)."""
    return [
        (r, v, ln, o, c) for r in routes for v in VERSIONS for ln in (("+", "") if v == "4.4.1" else ("+",))
        for o in MODES for c in CLOSES
    ]  # fmt: skip


def _ids(cells):
    return [
        f"{r}-{v}-{'plus' if ln else 'plain'}-{o[0] if o else 'noO'}-fds {'+'.join(map(str, c))}"
        for r, v, ln, o, c in cells
    ]


def _whole(route, version, line, opts, close):
    """(rc, jobs run): gated, 4.4.1's plain line under -Otarget with fds 1+2 closed runs nothing, rc 2, as plain make;
    relayed with no jsgate loaded, stdio_hold's read-only fd 2 runs it whole (UX-2390's residual)."""
    stops = version == "4.4.1" and not line and opts == ("-Otarget",) and {1, 2} <= set(close)
    return (2, 0) if stops and route != "relay" else (0, 12)


RELAYED = _walk(["relay"])
GATED = _walk(["gated, clean", "gated, dead word"])


def _width(tmp_path, makes, helper, gate, cell, **kw):  # noqa: F811
    route, version, line, opts, close = cell
    preload = gate if route.startswith("gated") else None
    flags = DEAD if route == "gated, dead word" else CLEAN
    rc, peak, ran, back, err = _sync_cell(tmp_path, makes(version), helper, preload, flags, close, line, opts, **kw)
    whole = _whole(*cell) if "talk" not in kw else (0, 12)
    assert (rc, ran, back) == (*whole, sorted(b"+++")) and (peak <= 4, peak > 1 or not ran) == (True, True), (
        cell, rc, peak, ran, back, err,
    )  # fmt: skip


@pytest.mark.parametrize("cell", RELAYED, ids=_ids(RELAYED))
def test_a_relayed_make_with_stdio_closed_keeps_its_pools_width(tmp_path, makes, helper, cell):  # noqa: F811
    _width(tmp_path, makes, helper, None, cell)


@pytest.mark.parametrize("cell", GATED, ids=_ids(GATED))
def test_a_gated_make_with_stdio_closed_keeps_its_pools_width(tmp_path, makes, helper, gate, cell):  # noqa: F811
    _width(tmp_path, makes, helper, gate, cell)


TALK = "$(info hello from make)$(warning hello on stderr)\n"
TALKS = [
    (r, v, "+", (), c) for r in ["gated, clean", "relay"] for v in VERSIONS for c in [(0, 1), (0, 2), (1, 2), (0, 1, 2)]
]


@pytest.mark.parametrize("cell", TALKS, ids=_ids(TALKS))
def test_a_make_printing_its_own_lines_with_stdio_closed_keeps_its_pools_width(tmp_path, makes, helper, gate, cell):  # noqa: F811
    _width(tmp_path, makes, helper, gate, cell, talk=TALK)


@pytest.mark.parametrize("version", ["4.2.1", "4.3"])
def test_a_relayed_make_with_no_width_and_stdio_closed_ends_whole(tmp_path, makes, helper, version):  # noqa: F811
    rc, peak, ran, back, err = _sync_cell(tmp_path, makes(version), helper, None, CLEAN, (1, 2), top=())
    assert (rc, ran, back) == (0, 12, sorted(b"+++")) and peak <= 4, (version, rc, peak, ran, back, err)


@pytest.mark.parametrize("opts", ["", "-Otarget", "-Oline", "-Orecurse"])
@pytest.mark.parametrize("close", [(1,), (1, 2)], ids=["fd 1", "fds 1+2"])
@pytest.mark.parametrize("version", VERSIONS)
@pytest.mark.parametrize("route", ["gated, clean", "gated, dead word", "relay"])
def test_a_recipe_writing_to_a_closed_stdout_still_fails(tmp_path, makes, helper, gate, version, close, route, opts):  # noqa: F811
    (tmp_path / "M").write_text("all: ; @echo x;\n")  # `;` runs the shell's echo: uutils' /bin/echo exits 0 on EBADF
    preload = gate if route.startswith("gated") else None
    flags = DEAD if route == "gated, dead word" else CLEAN
    vault = _pool(tmp_path)
    try:
        proc = subprocess.run(
            ["make", "-f", "M", "-j4", *filter(None, [opts])], cwd=tmp_path,
            env=_env(tmp_path, makes(version), helper, preload, flags),
            capture_output=True, text=True, timeout=60, preexec_fn=_closing(close),
        )  # fmt: skip
    finally:
        os.close(vault)
    assert proc.returncode == 2, (proc.returncode, proc.stderr)


@pytest.mark.parametrize("opts", ["", "-Otarget", "-Oline", "-Orecurse"])
@pytest.mark.parametrize("close", [(2,), (1, 2)], ids=["fd 2", "fds 1+2"])
@pytest.mark.parametrize("version", VERSIONS)
def test_a_recipe_writing_to_a_closed_stderr_ends_as_plain(tmp_path, makes, helper, gate, version, close, opts):  # noqa: F811
    """rc 2, but 0 where plain 4.2.1/4.3 copy -O's output to a closed fd 2 and ignore the error (fds 1+2 closed)."""
    (tmp_path / "M").write_text("all: ; @echo x >&2\n")
    vault = _pool(tmp_path)
    try:
        proc = subprocess.run(
            ["make", "-f", "M", "-j4", *filter(None, [opts])], cwd=tmp_path, capture_output=True, text=True,
            env=_env(tmp_path, makes(version), helper, gate, CLEAN), timeout=60, preexec_fn=_closing(close),
        )  # fmt: skip
    finally:
        os.close(vault)
    plain = 0 if version != "4.4.1" and close == (1, 2) and opts else 2
    assert proc.returncode == plain, (proc.returncode, proc.stderr)


PAIRS = {
    "MAKEFLAGS": {"MAKEFLAGS": " -j --jobserver-auth=3,2"},
    "backslashed, past a dead fifo word": {
        "MAKEFLAGS": " -j --jobserver-auth=fifo:/nonexistent/x --jobserver\\-auth=3,2"
    },
    "a getopt prefix": {"MAKEFLAGS": " -j --jobserver-a=3,2"},
    "GNUMAKEFLAGS": {"GNUMAKEFLAGS": "-j --jobserver-auth=3,2"},
}


@pytest.mark.parametrize("route", ["held", "as is"])
@pytest.mark.parametrize("spelling", PAIRS)
@pytest.mark.parametrize("version", VERSIONS)
def test_a_pair_naming_a_closed_fd_2_loses_no_token(tmp_path, makes, helper, gate, version, spelling, route):  # noqa: F811
    """UX-2393: `3,2`, fds 1+2 closed, the pool on 3: make is not told of jsgate's read-only fd 2 (4.2.1, 4.3), and
    `as --hold` fills nothing in a make jsgate is loaded in."""
    make = minted.gate_says_yes(makes(version) / "make", helper, gate, tmp_path)
    (tmp_path / "M").write_text("J := a b c d\nall: $(J)\n$(J): ; @sleep 0.2\n")
    env = dict(minted._env(tmp_path, helper, gate), **PAIRS[spelling])
    env.pop("BGA_TOKEN")
    argv = [helper, "as", "make", "--hold", "--", make] if route == "held" else [make]
    r, w = os.pipe()
    os.write(w, b"+++")
    try:
        proc = subprocess.run(
            ["bash", "-c", f'exec 3<>/proc/self/fd/{r} {r}<&- 1>&- 2>&-; exec "$@"', "sh", *argv, "-s", "-f", "M"],
            cwd=tmp_path, env=env, pass_fds=(r,), capture_output=True, text=True, timeout=60,
        )  # fmt: skip
        os.set_blocking(r, False)
        back = os.read(r, 64)
    finally:
        os.close(r)
        os.close(w)
    assert (proc.returncode, back) == (0, b"+++"), (proc.returncode, back)


JOBS = "J := a b c d e f\nall: $(J)\n$(J): ; @sleep 0.2; echo j >> ran\n"
REMADE = "-include gen.mk\ngen.mk: q1 q2\n\t@echo X:=1 > $@\nq1 q2: ; @sleep 0.1; touch $@\n"


@pytest.mark.parametrize(
    ("pair", "shape"),
    [
        ("3,2", "plus"),
        ("3,2", "4.4.1 below"),
        ("3,2", "a client below"),
        ("3,2", "remake"),
        ("3,2", "-Otarget"),
        ("2,3", "flat"),
        ("2,2", "flat"),
    ],
)
@pytest.mark.parametrize("version", ["4.2.1", "4.3"])
def test_a_pair_naming_the_filled_fd_2_is_refused_in_every_shape(tmp_path, makes, gate, version, pair, shape):  # noqa: F811
    """UX-2393: taken for open, a 4.4.1 below loses the pool's tokens, and a pair that reads fd 2 polls /dev/null's end
    of file for as long as a job runs."""
    (tmp_path / "in").write_text(JOBS)
    below = f"{makes('4.4.1')}/make" if shape == "4.4.1 below" else "make"
    sub = f"all: ; +@{below} -s -f in\n"
    client = "import os; os.fstat(2); os.read(3, 1)"
    seen = f"all: ; +@{sys.executable} -c '{client}' || for k in a b c d e f; do echo j >> ran; done\n"
    (tmp_path / "M").write_text(
        {"plus": sub, "4.4.1 below": sub, "a client below": seen, "remake": JOBS + REMADE}.get(shape, JOBS)
    )
    opts = ["-Otarget"] if shape == "-Otarget" else []
    env = {"PATH": f"{makes(version)}:{os.environ['PATH']}", "MAKEFLAGS": f" -j --jobserver-auth={pair}"}
    r, w = os.pipe()
    os.write(w, b"+++")
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    try:
        proc = subprocess.run(
            ["bash", "-c", f'exec 3<>/proc/self/fd/{r} {r}<&- 1>&- 2>&-; exec "$@"', "sh", "make", "-s", "-f", "M", *opts],
            cwd=tmp_path, env=dict(env, LD_PRELOAD=gate), pass_fds=(r,), timeout=60,
        )  # fmt: skip
        os.set_blocking(r, False)
        back = os.read(r, 64)
    finally:
        os.close(r)
        os.close(w)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    spent = after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime
    ran = (tmp_path / "ran").read_text().count("j")
    assert (proc.returncode, back, ran) == (0, b"+++", 6), (proc.returncode, back, ran)
    assert spent < 0.5, f"{spent:.2f} s of CPU for six sleeps"


TELLS = "@echo t >&2 && echo $@ >> ran\n"
SAYS = {  # jobs that write to stderr, and how many
    "at once": (f"all: a b c d\na b c d: ; {TELLS}", 4),
    "in turn": (f"all: b\na: ; {TELLS}b: a ; {TELLS}", 2),
    "$(shell)": ("X := $(shell echo y >&2 && echo x >> ran)\nall: ; @:\n", 1),
    "remade include": (
        "all: ; @:\ninclude i.mk\ni.mk: ; "
        "@echo t >&2 && echo g >> ran && echo '$$(shell echo y >&2 && echo x >> ran)' > $@\n",
        2,
    ),
}


@pytest.mark.parametrize("opts", ["-Otarget", "-Oline", "-Orecurse"])
@pytest.mark.parametrize("close", [(1, 2), (0, 1, 2)], ids=["fds 1+2", "fds 0+1+2"])
@pytest.mark.parametrize("shape", SAYS)
@pytest.mark.parametrize("version", ["4.2.1", "4.3"])
def test_a_job_under_o_keeps_the_stderr_the_filled_fd_2_gives_it(tmp_path, makes, gate, version, shape, close, opts):  # noqa: F811
    """make finds fd 2 open for each job, though its output lock is on fd 2 and its temp files may sit on fd 1."""
    text, jobs = SAYS[shape]
    jobs -= opts == "-Orecurse" and "shell" in text  # make gives a $(shell) no stderr there, plain make neither
    (tmp_path / "M").write_text(text)
    env = {"PATH": f"{makes(version)}:{os.environ['PATH']}", "LD_PRELOAD": gate}  # a remade make re-execs `make`
    argv = [makes(version) / "make", "-f", "M", "-j2", opts]
    proc = subprocess.run(argv, cwd=tmp_path, env=env, timeout=60, preexec_fn=_closing(close))
    ran = (tmp_path / "ran").read_text().split() if (tmp_path / "ran").exists() else []
    assert (proc.returncode, len(ran)) == (0, jobs), (proc.returncode, ran)


@pytest.mark.parametrize("version", VERSIONS)
def test_a_held_sub_make_below_an_unwrapped_top_keeps_its_width(tmp_path, makes, helper, gate, version):  # noqa: F811
    """UX-2393: the top, by path with fds 1+2 closed, mints its own pool of 4; its `+` sub-make -Orecurse is held."""
    make = minted.gate_says_yes(makes(version) / "make", helper, gate, tmp_path)
    minted._jobs(tmp_path / "in.mk", 12, f"LOG := {tmp_path / 'jobs.log'}\n")
    (tmp_path / "M").write_text("all: ; +@make -f in.mk -Orecurse\n")
    env = dict(_env(tmp_path, makes(version), helper, gate, ""), MAKEFLAGS="")
    proc = subprocess.run(
        [make, "-j4", "-f", "M"], cwd=tmp_path, env=env, capture_output=True, timeout=60, preexec_fn=_closing((1, 2))
    )
    peak, ran, _ = minted._peak(tmp_path / "jobs.log")
    assert (proc.returncode, ran) == (0, 12) and 1 < peak <= 4, (proc.returncode, peak, ran)


@pytest.mark.parametrize("spelled", [["--jobserver-auth=2,3"], []], ids=["argv", "backslashed"])
def test_a_live_pool_on_fd_2_is_still_makes(tmp_path, makes, gate, spelled):  # noqa: F811
    """A pool whose read end is fd 2, open, named where no reader of MAKEFLAGS' words sees it: still make's pool."""
    minted._jobs(tmp_path / "in.mk", 8, f"LOG := {tmp_path / 'jobs.log'}\n")
    env = {
        "PATH": f"{makes('4.3')}:{os.environ['PATH']}",
        "MAKEFLAGS": " -j" if spelled else " -j --jobserver\\-auth=2,3",
        "LD_PRELOAD": gate,
    }
    r, w = os.pipe()
    os.write(w, b"+++")
    line = f'exec 3>&{w} 2<&{r}; exec "$@"'
    argv = ["bash", "-c", line, "sh", str(makes("4.3") / "make"), "-s", "-f", "in.mk", *spelled]
    try:
        proc = subprocess.run(argv, cwd=tmp_path, env=env, pass_fds=(r, w), timeout=60)
    finally:
        os.close(r)
        os.close(w)
    peak, ran, _ = minted._peak(tmp_path / "jobs.log")
    assert (proc.returncode, ran) == (0, 8) and 1 < peak <= 4, (proc.returncode, peak, ran)


def _one_make(tmp_path, make_dir, helper, gate, flags, route, width, fds=()):  # noqa: F811
    """(rc, peak, jobs run, vault bytes back, stderr) of one make on 12 jobs; `route` by path has no wrapper."""
    make = minted.gate_says_yes(make_dir / "make", helper, gate, tmp_path)
    minted._jobs(tmp_path / "in.mk", 12, f"LOG := {tmp_path / 'jobs.log'}\n")
    vault = _pool(tmp_path)
    env = _env(tmp_path, make_dir, helper, gate, flags)
    argv = [make if "by path" in route else "make", *width, "-f", "in.mk"]
    proc = subprocess.run(argv, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60, pass_fds=fds)
    minted._quiet(tmp_path / "vault")
    back = sorted(os.read(vault, 64))
    os.close(vault)
    peak, ran, _ = minted._peak(tmp_path / "jobs.log")
    return proc.returncode, peak, ran, back, proc.stderr


DEAD_LAST = " --jobserver-auth=fifo:{vault} --jobserver-auth=3,4"
REVIVED = {
    "the older spelling": DEAD_LAST.replace("auth=fifo", "fds=fifo"),
    "an empty word between": DEAD_LAST.replace(" --jobserver-auth=3", " --jobserver-auth= --jobserver-auth=3"),
    "an earlier live one": " --jobserver-auth=fifo:{other}" + DEAD_LAST,
}
UNREVIVED = {
    "fifo:{vault}, below -2,-2": CLEAN + " --jobserver-auth=-2,-2",
    "the same, a dead pair last": CLEAN + " --jobserver-auth=-2,-2 --jobserver-auth=990,991",
    "a pair": " --jobserver-auth={rw},{rw} --jobserver-auth=990,991",
    "no FIFO there": " --jobserver-auth=fifo:/nonexistent/x --jobserver-auth=990,991",
}


@pytest.mark.parametrize("route", ["wrapped", "by path"])
@pytest.mark.parametrize("earlier", list(UNREVIVED))
def test_a_pool_make_refused_or_named_by_fds_is_not_revived(tmp_path, makes, helper, gate, earlier, route):  # noqa: F811
    """`-2,-2` is a make's own word for no pool; a pair's numbers may since be another pipe's: its bytes are not ours."""
    r, w = os.pipe()
    os.write(w, b"+++")
    rw = os.open(f"/proc/self/fd/{r}", os.O_RDWR)
    words = UNREVIVED[earlier].replace("{rw}", str(rw))
    try:
        got = _one_make(tmp_path, makes("4.4.1"), helper, gate, words, route, ["-j8"], (rw,))
        os.set_blocking(r, False)
        left = os.read(r, 64)
    finally:
        for fd in (r, w, rw):
            os.close(fd)
    rc, peak, ran, back, err = got
    assert (rc, ran, back, left) == (0, 12, sorted(b"+++"), b"+++") and peak > 4, (*got, left)


@pytest.mark.parametrize("route", ["wrapped", "by path"])
@pytest.mark.parametrize("words", list(REVIVED))
def test_the_last_live_fifo_is_the_pool_however_the_words_stand(tmp_path, makes, helper, gate, route, words):  # noqa: F811
    os.mkfifo(tmp_path / "other")
    other = os.open(tmp_path / "other", os.O_RDWR)  # live and empty: a make fed from it runs one job
    version = "4.3" if "empty" in words else "4.4.1"  # 4.4.1 itself ends on an empty one
    words = REVIVED[words].replace("{other}", str(tmp_path / "other"))
    rc, peak, ran, back, err = _one_make(tmp_path, makes(version), helper, gate, words, route, ["-j8"])
    os.close(other)
    assert (rc, ran, back) == (0, 12, sorted(b"+++")) and 1 < peak <= 4, (rc, peak, ran, back, err)


@pytest.mark.parametrize("route", ["wrapped", "by path"])
@pytest.mark.parametrize("version", ["4.3", "4.4.1"])
def test_a_make_with_no_width_below_a_dead_word_stays_serial(tmp_path, makes, helper, gate, version, route):  # noqa: F811
    rc, peak, ran, back, err = _one_make(tmp_path, makes(version), helper, gate, DEAD_LAST, route, [])
    assert (rc, peak, ran, back) == (0, 1, 12, sorted(b"+++")), (rc, peak, ran, back, err)


@pytest.mark.parametrize("route", ["relay", "gated", "gated, by path"])
@pytest.mark.parametrize("version", VERSIONS)
def test_a_dead_last_word_leaves_the_live_one_the_pool(tmp_path, makes, helper, gate, version, route):  # noqa: F811
    """UX-2391: make's own last word names fds it does not hold; its -j8 ran 8 beside the pool of 4."""
    if route != "gated, by path":
        preload = gate if route == "gated" else None
        rc, peak, ran, back, err = _sync_cell(tmp_path, makes(version), helper, preload, DEAD_LAST, (), opts=())
    else:
        rc, peak, ran, back, err = _one_make(tmp_path, makes(version), helper, gate, DEAD_LAST, route, ["-j8"])
    assert (rc, ran, back) == (0, 12, sorted(b"+++")) and 1 < peak <= 4, (rc, peak, ran, back, err)


@pytest.mark.parametrize("opts", ["-Otarget", "-Oline", "-Orecurse"])
@pytest.mark.parametrize("width", [[], ["-j1000000"]], ids=["held, no -jN", "relayed past the gate's width"])
def test_a_4_4_jsgate_is_loaded_in_reads_both_streams_closed(tmp_path, makes, helper, gate, width, opts):  # noqa: F811
    """UX-2390: nothing fills fd 2 there, so -O runs off and a recipe's write to it fails as in plain make."""
    (tmp_path / "M").write_text("all: ; @echo x >&2\n")
    vault = _pool(tmp_path)
    try:
        proc = subprocess.run(
            ["make", "-f", "M", *width, opts], cwd=tmp_path, capture_output=True, text=True,
            env=_env(tmp_path, makes("4.4.1"), helper, gate, CLEAN), timeout=60, preexec_fn=_closing((1, 2)),
        )  # fmt: skip
        minted._quiet(tmp_path / "vault")
        back = os.read(vault, 64)
    finally:
        os.close(vault)
    assert (proc.returncode, len(back)) == (2, 3), (proc.returncode, back, proc.stderr)


#: A stand-in GNU make by jsgate's image test: each fd its pipe, pipe2, dup, FIFO open, openat and a regular file's
#: open return, then F_GETFD of the pipe's and pipe2's read ends.
STANDIN = r"""#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>
const char *marks[] = {"GNU Make", "jobserver-auth"};
int main(int argc, char **argv) {
    int p[2], q[2];
    if (argc < 2 || pipe(p) || pipe2(q, O_CLOEXEC) || mkfifo("f", 0600))
        return 3;
    int d = dup(p[0]), r = open("f", O_RDONLY | O_NONBLOCK), a = openat(AT_FDCWD, "f", O_WRONLY), g = open(argv[0], 0);
    FILE *out = fopen(argv[1], "w");
    fprintf(out, "%d %d %d %d %d %d %d %d %d %d\n", p[0], p[1], q[0], q[1], d, r, a, g, fcntl(p[0], F_GETFD),
            fcntl(q[0], F_GETFD));
    return fclose(out) != 0 || marks[0][0] != 'G';
}
"""


@pytest.fixture(scope="module")
def standin(tmp_path_factory):
    cc, reason = prebuilt.compiler()
    assert cc, reason
    out = tmp_path_factory.mktemp("standin")
    (out / "make.c").write_text(STANDIN)
    built = subprocess.run(
        [*cc, "-O0", "-Werror=implicit-function-declaration", "-o", str(out / "make"), str(out / "make.c")],
        capture_output=True,
        text=True,
    )
    assert built.returncode == 0, built.stderr
    return str(out / "make")


@pytest.mark.parametrize("close", [(0,), (1,), (2,), (0, 1, 2)], ids=lambda c: "fds " + "+".join(map(str, c)))
def test_a_fifo_a_gnu_make_opens_on_a_closed_stdio_fd_is_lifted(tmp_path, gate, standin, close):  # noqa: F811
    """pipe, pipe2, dup, open and openat of a FIFO land above 2, CLOEXEC as asked; a regular file keeps its low fd."""
    env = dict(jobserver_peak.clean_env([]), LD_PRELOAD=gate)
    proc = subprocess.run(
        [standin, str(tmp_path / "fds")], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30,
        preexec_fn=_closing(close),
    )  # fmt: skip
    assert proc.returncode == 0, proc.stderr
    *fifos, regular, p_cloexec, q_cloexec = map(int, (tmp_path / "fds").read_text().split())
    assert min(fifos) > 2 and regular == min(close) and (p_cloexec, q_cloexec) == (0, 1), (fifos, regular, close)


@pytest.mark.parametrize("version", VERSIONS)
def test_a_gated_make_holds_no_stdio_fd_but_a_read_only_fd_2(tmp_path, makes, gate, version):  # noqa: F811
    """fds 1+2 closed, make's fds 1 and 2 as its recipe reads them: no pipe and no /dev/null, but 4.2.1 and 4.3 hold fd
    2 on /dev/null, O_RDONLY | O_CLOEXEC (fd 0 closed too, plain make shows /dev/null there: not a cell)."""
    held = "for k in 1 2; do echo $$k $$(readlink /proc/$$PPID/fd/$$k); done > fds"
    (tmp_path / "M").write_text(f"all: ; @{held}; grep flags /proc/$$PPID/fdinfo/2 > fd2 || :\n")
    env = minted._env(makes(version), "", gate)
    env.pop("BGA_TOKEN")
    proc = subprocess.run(
        ["make", "-f", "M"], executable=str(makes(version) / "make"), cwd=tmp_path, env=env, capture_output=True,
        text=True, timeout=60, preexec_fn=_closing((1, 2)),
    )  # fmt: skip
    held = [int(k) for k, *link in map(str.split, (tmp_path / "fds").read_text().splitlines()) if link and (
        link[0] == "/dev/null" or link[0].startswith("pipe:"))]  # fmt: skip
    flags = [int(f, 8) & (O_ACCMODE | os.O_CLOEXEC) for f in (tmp_path / "fd2").read_text().split()[-1:]]
    want = ([2], [os.O_RDONLY | os.O_CLOEXEC]) if version != "4.4.1" else ([], [])
    assert (proc.returncode, held, flags) == (0, *want), (proc.returncode, held, flags, proc.stderr)


def _word_cell(tmp_path, make_dir, helper, gate, flags, close, chdir=False):  # noqa: F811
    """(rc, peak, jobs run, vault bytes back, CPU seconds, stderr) of a gated 4.4.1 `make` (no -j: it joins the pool)
    of eight 0.4 s jobs, each starting with a line on each stream from make, under MAKEFLAGS `flags`; `chdir`: `-C sub`, sub/js a link
    to /dev/stdout beside a live top-level FIFO js of three bytes."""
    make = minted.gate_says_yes(make_dir / "make", helper, gate, tmp_path)
    work = tmp_path / "sub" if chdir else tmp_path
    work.mkdir(exist_ok=True)
    jobs = " ".join(f"t{i}" for i in range(8))
    (work / "in.mk").write_text(
        f"LOG := {tmp_path / 'jobs.log'}\nJ := {jobs}\nall: $(J)\n$(J): ; @$(info $@ out)$(warning $@ err){minted.JOB}\n"
    )
    vault, js = _pool(tmp_path), None
    if chdir:
        os.mkfifo(tmp_path / "js")
        js = os.open(tmp_path / "js", os.O_RDWR | os.O_NONBLOCK)
        os.write(js, b"+++")
        os.symlink("/dev/stdout", work / "js")
    env = minted._env(make_dir, helper, gate, flags.format(vault=tmp_path / "vault"))
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    try:
        proc = subprocess.run(
            ["make", "-f", "in.mk", *(["-C", "sub"] if chdir else [])], executable=make, cwd=tmp_path, env=env,
            capture_output=True, text=True, timeout=60, preexec_fn=_closing(close),
        )  # fmt: skip
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        try:
            back = os.read(vault, 64)
        except BlockingIOError:
            back = b""
    finally:
        os.close(vault)
        if js is not None:
            os.close(js)
    cpu = after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime
    peak, ran, _ = minted._peak(tmp_path / "jobs.log")
    return proc.returncode, peak, ran, back, cpu, proc.stderr


DEAD_STDERR = " --jobserver-auth=fifo:/dev/stderr --jobserver-auth=fifo:{vault}"


def test_a_dead_word_naming_stderr_ahead_of_the_live_word_keeps_the_pool_off_stdout(tmp_path, makes, helper, gate):  # noqa: F811
    """UX-2292: fds 0+1 closed (fd 1 alone takes only the read end), 4.4.1 opens the live word's FIFO onto both and
    jsgate lifts each, so make's lines on stdout are never tokens."""
    rc, peak, ran, back, cpu, err = _word_cell(tmp_path, makes("4.4.1"), helper, gate, DEAD_STDERR, (0, 1))
    assert (rc, ran, back) == (0, 8, b"+++") and 1 < peak <= 4, (rc, peak, ran, back, err)


NINE_DEAD = (
    "".join(f" --jobserver-auth=fifo:/nonexistent/GMfifo{i}" for i in range(9)) + " --jobserver-auth=fifo:{vault}"
)


def test_nine_dead_words_ahead_of_the_live_word_keep_the_pool_off_stderr(tmp_path, makes, helper, gate):  # noqa: F811
    """UX-2294: fds 0+2 closed, no bound on dead words: the live word's FIFO is lifted, make's warnings never tokens."""
    rc, peak, ran, back, cpu, err = _word_cell(tmp_path, makes("4.4.1"), helper, gate, NINE_DEAD, (0, 2))
    assert (rc, ran, back) == (0, 8, b"+++") and 1 < peak <= 4, (rc, peak, ran, back, err)


BACKSLASHED = " --jobserver-auth=fifo:{vault} --jobserver\\-auth=fifo:/dev/stdout"


def test_a_backslashed_auth_word_naming_a_closed_stdout_runs_as_plain(tmp_path, makes, helper, gate):  # noqa: F811
    """UX-2295: make drops the backslash, its auth is /dev/stdout on a closed fd 1: it cannot open it, as plain, no spin."""
    rc, peak, ran, back, cpu, err = _word_cell(tmp_path, makes("4.4.1"), helper, gate, BACKSLASHED, (1,))
    assert (rc, ran, cpu < 0.5) == (0, 8, True) and "cannot open jobserver" in err, (rc, ran, f"{cpu:.2f} s", err)


def test_a_relative_auth_word_naming_stdout_after_make_s_chdir_runs_as_plain(tmp_path, makes, helper, gate):  # noqa: F811
    """UX-2296: `fifo:js` live at the top, sub/js -> /dev/stdout under -C sub, fd 1 closed: as plain, no spin."""
    rc, peak, ran, back, cpu, err = _word_cell(
        tmp_path, makes("4.4.1"), helper, gate, " --jobserver-auth=fifo:js", (1,), True
    )
    assert (rc, ran, cpu < 0.5) == (0, 8, True) and "cannot open jobserver" in err, (rc, ran, f"{cpu:.2f} s", err)


def test_jsgate_answers_a_large_file_makes_fcntl_too(gate):  # noqa: F811
    """A make built with 64-bit file offsets on glibc 2.28 or later calls `fcntl64`; none staged here does."""
    with open(gate, "rb") as f:
        assert b"\0fcntl64\0" in f.read(), "not an exported name"
