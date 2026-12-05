"""UX-1562: `bga_make_scan` reads a word, an argument list and a MAKEFLAGS assignment in linear time, dash and bash.

A 131000-letter cluster and 32000 `-j8` arguments finish inside a bound set from the first measured run (cluster:
dash 0.011 s, bash 0.10 s; arguments: dash 0.28 s, bash 2.56 s, 1.0 s of it bash sourcing the file under 32000
positional parameters; UX-1559: `-j\\v8` dash 0.54 s, bash 4.09 s), and 30000 letters cost under 4x 10000 (a
per-letter copy of the rest was 7.6x).
"""

import resource
import shutil
import subprocess

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
SHELLS = [sh for sh in ("dash", "bash") if shutil.which(sh)]
SRC = "_s() { . ./_common.sh; }; _s;"  # UX-1631: bash's `.` under 32000 positional parameters is quadratic
SCAN = SRC + ' bga_make_scan "$@"; printf %s "$bga_mw"'
ARGS = SRC + ' bga_make_scan "$@"; eval "set -- $(bga_make_refs "$@")"; printf "%s|%s" "$bga_mw" "$#"'
# the refs counted, not evaluated: bash's `${N}` lookup is O(N), so an `eval` of 32000 is quadratic (9.3x) in itself
REFS = SRC + ' bga_make_scan "$@"; r=$(bga_make_refs "$@"); set -f; set -- $r; printf "%s|%s" "$bga_mw" "$#"'


def _cpu():
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return used.ru_utime + used.ru_stime


def _timed(shell, script, argv, bound):
    """The scan's CPU seconds, held to `bound`: a loaded runner stretches the wall, not the CPU (UX-1670)."""
    start = _cpu()
    try:
        out = subprocess.run(
            [shell, "-euc", script, "make", *argv], cwd=WRAPPERS, capture_output=True, text=True, timeout=8 * bound
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f"{shell}: past {8 * bound} s of wall, a hang")
    took = _cpu() - start
    assert out.returncode == 0, out.stderr
    assert took < bound, f"{shell}: {took:.2f} s of CPU, past the {bound} s bound"
    return took, out.stdout


@pytest.mark.parametrize("shell", SHELLS)
def test_a_131000_letter_cluster_is_read_inside_its_bound(shell):
    took, found = _timed(shell, SCAN, ["-" + "k" * 131000 + "j8"], bound=3)
    assert found == "8", (took, found)


@pytest.mark.parametrize("word", ["-j8", "-j\v8", "-j \t8"], ids=repr)
@pytest.mark.parametrize("shell", SHELLS)
def test_32000_arguments_are_read_inside_their_bound(shell, word):
    # the runner's CPU ran bash 2.4x this container's (9.93 s), so the bound is the ratio to 8000 (quadratic: 16x)
    small, _ = _timed(shell, ARGS, [word] * 8000, bound={"dash": 10, "bash": 40}[shell])
    took, found = _timed(shell, ARGS, [word] * 32000, bound={"dash": 10, "bash": 40}[shell])
    assert found == "8|0", (took, found)
    assert took < 8 * max(small, 0.05), (small, took)


@pytest.mark.parametrize("shell", SHELLS)
def test_thirty_thousand_letters_cost_under_four_times_ten_thousand(shell):
    def best(n):
        return min(_timed(shell, SCAN, ["-" + "k" * n + "j8"], bound=30)[0] for _ in range(3))

    small, large = best(10000), best(30000)
    assert large < 4 * small, (small, large)


@pytest.mark.parametrize("shell", SHELLS)
def test_32000_words_past_a_double_dash_are_read_inside_their_bound(shell):
    """UX-1632: the words past `--` are read for a MAKEFLAGS assignment; an `eval` of `${i}` each was 15x in bash."""
    small, _ = _timed(shell, REFS, ["-j8", "--", *["t"] * 8000], bound={"dash": 10, "bash": 40}[shell])
    took, found = _timed(shell, REFS, ["-j8", "--", *["t"] * 32000], bound={"dash": 10, "bash": 40}[shell])
    assert found == "8|32001", (took, found)
    assert took < 8 * max(small, 0.05), (small, took)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_40000_word_makeflags_assignment_is_rewritten_in_linear_time(shell):
    """UX-1668: a command-line `MAKEFLAGS=` whose -j is dropped is rewritten word by word; a per-word append was 10.8x."""
    script = SRC + ' bga_make_scan "$@"; eval "set -- $(bga_make_refs "$@")"; printf "%s|%s" "$bga_mw" "${1%% *}"'

    def assignment(n):
        return _timed(shell, script, ["MAKEFLAGS=-j8 " + " ".join(["-k"] * n)], bound={"dash": 10, "bash": 40}[shell])

    small, _ = assignment(10000)
    took, found = assignment(40000)
    assert found == "8|MAKEFLAGS=-k", (took, found)
    assert took < 8 * max(small, 0.05), (small, took)
