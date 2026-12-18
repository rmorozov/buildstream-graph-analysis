"""UX-1551: the ninja wrapper's auth append keeps MAKEFLAGS within execve's MAX_ARG_STRLEN (131072 bytes with
`MAKEFLAGS=` and the NUL), so wrapped ninja 1.13 runs wherever bare ninja does. At 131,001 characters: as given
when no variable holds an auth word, the earlier auth dropped when one does (ninja still reads ours: 12 edges peak
at most 4 under a pool of 4), and past the limit even then, as given and said. Bytes, not characters, under bash
in a UTF-8 locale. The note is not fatal to the `set -eu` wrapper when stderr is full. UX-1635: an environment padded
to 1000 bytes under where bare ninja stops, and an auth 3000 bytes long, runs ninja on MAKEFLAGS as given, said.
"""

import os
import shutil
import subprocess

import pytest

from tests import jobserver_peak

pytestmark = pytest.mark.timeout(120)
LIMIT = 131061  # MAX_ARG_STRLEN less `MAKEFLAGS=` and the NUL
EDGES = 12
GONE = "x\\ --jobserver-auth=fifo:/gone W="


def _flags(fifo, n, var="", spelling="auth", fill="x"):
    head = f"-j4 --jobserver-{spelling}=fifo:{fifo} -- V={var}"
    count, rest = divmod(n - len(head.encode()), len(fill.encode()))
    flags = head + fill * count + "x" * rest
    assert len(flags.encode()) == n, (len(flags.encode()), n)
    return flags


def _run(tmp_path, flags, wrapped=True, shell=None, env_extra=None, stderr=subprocess.PIPE):
    """ninja over EDGES fake tools and one edge writing the MAKEFLAGS it got, on a FIFO pool of 4."""
    fifo = tmp_path / "f"
    if not fifo.exists():
        os.mkfifo(fifo)
    keep = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(keep, b"abc")
    bin_dir, real, log = tmp_path / "bin", tmp_path / "real", tmp_path / "widths.log"
    jobserver_peak.fake_tool(bin_dir, "fakecc", log)
    real.mkdir(exist_ok=True)
    if not (real / "ninja").exists():
        os.symlink(jobserver_peak.client("ninja"), real / "ninja")
    rules = "rule cc\n  command = fakecc\nrule mf\n  command = sh -c 'printf %s \"$$MAKEFLAGS\" > mf.txt'\n"
    edges = "".join(f"build o{i}: cc\n" for i in range(EDGES))
    (tmp_path / "build.ninja").write_text(f"{rules}{edges}build mf: mf\n")
    for stale in [log, tmp_path / "mf.txt", tmp_path / ".ninja_log", tmp_path / ".ninja_deps"]:
        stale.unlink(missing_ok=True)
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, bin_dir, real] if wrapped else [bin_dir, real])
    env.update(MAKEFLAGS=flags, **(env_extra or {}))
    argv = [shell, str(jobserver_peak.WRAPPERS / "ninja")] if shell else ["ninja"]
    done = subprocess.run(argv, cwd=tmp_path, env=env, stdout=subprocess.PIPE, stderr=stderr, text=True, timeout=100)
    os.close(keep)
    seen = (tmp_path / "mf.txt").read_bytes().decode() if (tmp_path / "mf.txt").exists() else None
    peak = jobserver_peak.peak(log)[0] if log.exists() else None
    return done, seen, peak


def test_wrapped_ninja_runs_at_131001_characters_as_bare_does(tmp_path):
    flags = _flags(tmp_path / "f", 131001)
    bare, _, _ = _run(tmp_path, flags, wrapped=False)
    wrapped, seen, peak = _run(tmp_path, flags)
    assert (bare.returncode, wrapped.returncode) == (0, 0), wrapped.stderr[-300:]
    assert seen == flags, "no variable holds an auth word: ninja's last auth is already ours, MAKEFLAGS as given"
    assert peak <= 4, peak


def test_a_variables_auth_word_drops_the_earlier_auth_and_ninja_reads_ours(tmp_path):
    flags = _flags(tmp_path / "f", 131001, var=GONE)
    done, seen, peak = _run(tmp_path, flags)
    assert done.returncode == 0, done.stderr[-300:]
    head, _, tail = flags.partition(" -- ")
    assert seen == f"-j4 -- {tail} --jobserver-auth=fifo:{tmp_path / 'f'}", seen[:120]
    assert peak <= 4, f"{peak} at once under a pool of 4: ninja read the variable's auth"


def test_past_the_limit_after_the_drop_ninja_reads_makeflags_as_given_and_it_is_said(tmp_path):
    # `--jobserver-fds=` is a byte shorter than the `--jobserver-auth=` that replaces it.
    flags = _flags(tmp_path / "f", LIMIT, var=GONE, spelling="fds")
    bare, _, _ = _run(tmp_path, flags, wrapped=False)
    done, seen, _ = _run(tmp_path, flags)
    assert (bare.returncode, done.returncode) == (0, 0), done.stderr[-300:]
    assert seen == flags
    assert "pass execve's 131072-byte string limit: ninja reads MAKEFLAGS as given" in done.stderr, done.stderr[-300:]


@pytest.mark.skipif(not shutil.which("bash"), reason="this shell is not installed on the host")
def test_bash_in_a_utf8_locale_counts_bytes(tmp_path):
    flags = _flags(tmp_path / "f", LIMIT - 1, var=GONE, fill="é")
    done, seen, _ = _run(tmp_path, flags, shell="bash", env_extra={"LC_ALL": "C.UTF-8"})
    assert done.returncode == 0, done.stderr[-300:]
    assert seen is not None and len(seen.encode()) <= LIMIT


def test_the_note_to_a_full_stderr_is_not_fatal(tmp_path):
    flags = _flags(tmp_path / "f", LIMIT, var=GONE, spelling="fds")
    with open("/dev/full", "w") as full:
        done, seen, _ = _run(tmp_path, flags, stderr=full)
    assert done.returncode == 0 and seen == flags


def _padded(n):
    """`n` bytes of environment strings (`PADi=...` and its NUL), each under MAX_ARG_STRLEN."""
    pads, i = {}, 0
    while n > 0:
        name = f"PAD{i}"
        size = min(n, 100000)
        pads[name] = "x" * max(size - len(name) - 2, 0)
        n, i = n - size, i + 1
    return pads


def _bare_runs(tmp_path, flags, padding):
    try:
        return _run(tmp_path, flags, wrapped=False, env_extra=_padded(padding))[0].returncode == 0
    except OSError as error:  # E2BIG from execve, raised in this process
        assert error.errno == 7, error
        return False


def test_past_arg_max_with_the_environment_ninja_reads_makeflags_as_given_and_it_is_said(tmp_path):
    deep = tmp_path
    for part in range(12):
        deep = deep / (chr(97 + part) * 250)
    deep.mkdir(parents=True)
    fifo = deep / "f"
    os.mkfifo(fifo)
    (tmp_path / "f").symlink_to(fifo)
    flags = f"-j4 --jobserver-auth=fifo:{fifo} -- V=x"
    assert len(flags) > 3000
    low, high = 0, 8 << 20  # bare ninja runs at `low`; at `high` it does not
    while high - low > 64:
        mid = (low + high) // 2
        low, high = (mid, high) if _bare_runs(tmp_path, flags, mid) else (low, mid)
    assert low > 0 and not _bare_runs(tmp_path, flags, high)
    done, seen, _ = _run(tmp_path, flags, env_extra=_padded(low - 1000))
    assert done.returncode == 0, done.stderr[-300:]
    assert seen == flags, "the auth's append alone passes ARG_MAX: MAKEFLAGS as given"
    assert "past execve's ARG_MAX: ninja reads MAKEFLAGS as given" in done.stderr, done.stderr[-300:]
    done, seen, _ = _run(tmp_path, flags, env_extra=_padded(low - 100000))
    assert done.returncode == 0 and seen == f"{flags} --jobserver-auth=fifo:{fifo}", "room for it: appended"


@pytest.mark.parametrize("extra", [{"BASH": "/nonexistent"}, {"BASH_ENV": "/nonexistent/exit1"}], ids=repr)
def test_the_size_probe_runs_no_shell_the_environment_names(tmp_path, extra):
    """Breaker, round 194: an exported BASH chose the probe's shell (rc 127 read as "past ARG_MAX")."""
    flags = f"-j4 --jobserver-auth=fifo:{tmp_path / 'f'} -- V=x"
    done, seen, _ = _run(tmp_path, flags, env_extra=extra)
    assert done.returncode == 0 and seen == f"{flags} --jobserver-auth=fifo:{tmp_path / 'f'}", done.stderr[-300:]
    assert "ARG_MAX" not in done.stderr
