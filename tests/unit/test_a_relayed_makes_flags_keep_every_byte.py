"""UX-3661: a relayed make's MAKEFLAGS keeps every byte of every value; only its auth words and its width are bga's.

A blank in a value is written `\\ `, and make splits only on one that no backslash escapes. Each value that spells a
switch reaches a `$(MAKE) -j8` below a wrapped make as written, and seeded random MAKEFLAGS go through the wrapper's own
functions, under dash and bash, against a model of make's split.
"""

import os
import random
import re
import shutil
import subprocess

import pytest

from tests import jobserver_peak
from tests.unit.test_a_make_read_as_j1_runs_one_job import JOB, NAMES, _run
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate, helper, makes  # noqa: F401

pytestmark = pytest.mark.timeout(120)
VALUES = [
    "run -j4",
    "a -- -j3",
    "a\tb  c",
    "r --jobserver-auth=3,4 z",
    "1\\ -j2",
    "q\\",
    "1\nY=2",
    "1 2\nX+=3",
    "ninja -j3",
    "-- -k",
    "* ?",
]
#: What make reads of a value of two lines.
READ = {"1\nY=2": "1|2", "1 2\nX+=3": "1 2 3|"}


@pytest.mark.parametrize("arm", ["relayed", "gated"])
@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
@pytest.mark.parametrize("value", VALUES)
def test_a_value_below_a_wrapped_make_is_as_written(tmp_path, makes, helper, gate, version, value, arm):  # noqa: F811
    told = "".join("\\" + c if c in "\\ \t" else c for c in f"--eval=X={value}")
    text = "printf '%s|%s' \"$$X\" \"$$Y\" > said; echo \"$$MAKEFLAGS\" > flags"
    (tmp_path / "v.mk").write_text(f"export X Y\nall: {NAMES} ; @{text}\n{NAMES}: ; {JOB}\n")
    (tmp_path / "Top.mk").write_text("all: ; +@$(MAKE) -j8 -f v.mk\n")
    extra = {"LD_PRELOAD": gate} if arm == "gated" else {}
    peak, ran, flags, vault = _run(tmp_path, makes(version), helper, ["-f", "Top.mk"], f"-j4 {told} ", **extra)
    assert (tmp_path / "said").read_text() == READ.get(value, f"{value}|"), flags
    assert 2 <= peak <= 4 and (ran, sorted(vault)) == (8, sorted(b"abc")), "inside the pool, wider than one"
    assert re.search(r"--jobserver-(auth|fds)=", flags), flags


@pytest.mark.parametrize("own", [[], ["-j1"]], ids=["", "-j1"])
@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
@pytest.mark.parametrize("value", ["r --jobserver-auth=3,4 z", "a\tb  c", "x -- y --jobserver-fds=5,6"])
def test_a_value_is_as_written_to_a_make_only_the_gate_knows(tmp_path, makes, helper, gate, version, value, own):  # noqa: F811
    """The gate alone makes the pair and cuts the auths, with no wrapper on PATH."""
    told = "".join("\\" + c if c in "\\ \t" else c for c in f"--eval=X={value}")
    (tmp_path / "v.mk").write_text("export X\nall: ; @printf '%s' \"$$X\" > said\n")
    os.mkfifo(tmp_path / "vault")
    fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    try:
        os.write(fd, b"abc")
        pool = os.fstat(fd)
        env = jobserver_peak.clean_env([makes(version)])
        env.update(BGA_TOKEN=helper, LD_PRELOAD=gate, BST_TRACE_JOBSERVER_POOL=f"{pool.st_dev}:{pool.st_ino}")
        env["MAKEFLAGS"] = f" -j4 {told} --jobserver-auth=fifo:{tmp_path / 'vault'}"
        subprocess.run(["make", *own, "-f", "v.mk"], cwd=tmp_path, env=env, check=True, timeout=60)
    finally:
        os.close(fd)
    assert (tmp_path / "said").read_text() == value


PIECES = [
    "--jobserver-auth=3,4",
    "--jobserver-fds=5,6",
    "--jobserver-auth=fifo:/a-b",
    "--jobserver-x",
    "-j3",
    "--",
    "---",
]
PIECES += ["a", "\\", "\\ ", "\\\t", " ", "\t", "\n", "  ", "-", "--eval=X=", "k", "X=1", "*"]
AUTHS = ("--jobserver-auth=", "--jobserver-fds=")


def _words(flags):
    """As make's `find_char_unquote` splits it."""
    return re.findall(r"(?:\\[\s\S]|[^ \t\\]|\\$)+", flags)


def _read(flags):
    """(switches but for the auths, each auth's value, the bytes from the word `--` on)."""
    keep, auths, at = [], [], 0
    for word in _words(flags):
        at = flags.index(word, at)
        if word == "--":
            return keep, auths, flags[at:]
        at += len(word)
        auths.append(word.partition("=")[2]) if word.startswith(AUTHS) else keep.append(word)
    return keep, auths, ""


SCRIPT = (
    'bga_tool=make; . "$0"; for f do MAKEFLAGS=$f; bga_auth_read; a=$auth; bga_auth_word 7,8; '
    'printf "%s\\1%s\\2" "$a" "$MAKEFLAGS"; done'
)


@pytest.mark.parametrize("shell", ["dash", "bash"])
def test_the_wrapper_reads_and_writes_the_flags_make_reads(shell):
    if not shutil.which(shell):
        pytest.skip("this shell is not installed on the host")
    draw = random.Random(3661)
    cells = []
    while len(cells) < 600:
        flags = "".join(draw.choice(PIECES) + draw.choice(["", " ", " "]) for _ in range(draw.randint(1, 9)))
        if _read(flags)[1]:  # one with no auth has no pool to be relayed into
            cells.append(flags)
    argv = [shell, "-c", SCRIPT, str(jobserver_peak.WRAPPERS / "_common.sh"), *cells]
    ran = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    rows = [row.split("\1") for row in ran.stdout.split("\2")[:-1]]
    assert len(rows) == len(cells), ran.stderr[-500:]
    wrong = []
    for flags, (auth, written) in zip(cells, rows):
        keep, auths, tail = _read(flags)
        last = re.split("[ \t]", auths[-1])[0]  # no pool has a blank in its name: cut there, it names none
        if (auth, _read(written)) != (last, (keep, ["7,8"], tail)):
            wrong.append((flags, auth, written))
    assert not wrong, wrong[:3]
