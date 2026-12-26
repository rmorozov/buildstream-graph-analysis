"""UX-2042: the wrapper leaves a command-line MAKEFLAGS word to make, and make is never wider for that than on its own.

8 jobs beside a pool of 4 through the wrapper. Ungated, the option's `-j3` wins whatever the word spells, as in plain
make: relayed without it, make ran at the word's 8. Gated, a word that may carry a width still finds the live pool behind
a refused auth (`UX-2391`). Many `+=` words are read in linear time.
"""

import pytest

from tests.unit.test_a_make_read_as_j1_runs_one_job import _run
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate, helper, makes  # noqa: F401
from tests.unit.test_the_make_scan_is_linear_in_a_words_length_and_the_argument_count import SHELLS, SRC, _timed

pytestmark = pytest.mark.timeout(120)
WORDS = {
    "read": ["MAKEFLAGS=-k -j8"],
    "blank before =": ["MAKEFLAGS =-k -j8"],
    "blank before the name": [" MAKEFLAGS=-k -j8"],
    "escaped blank": ["MAKEFLAGS=-k\\ -j8"],
    "past make's range": ["MAKEFLAGS=-k -j9999999999"],
    "expanded": ["MAKEFLAGS=-k -j$(N)", "N=8"],
    "expanded name": ["MAKE$(E)FLAGS=-k -j8"],
    "other name": ["GNUMAKEFLAGS=-j8", "MAKEFLAGS=-k"],
    "shell": ["MAKEFLAGS!=echo -k -$(E)j8"],
    "append with no width": ["MAKEFLAGS+=-k"],
    "past --": ["--", "MAKEFLAGS=-k -j8"],
    "behind an ignored letter": ["MAKEFLAGS=-hj8"],
    "behind a comma": ["MAKEFLAGS=-k,-j8"],
    "behind an equals sign": ["MAKEFLAGS=-k=j8"],
    "newline before the name": ["\nMAKEFLAGS=-j8"],
    "conditional": ["GNUMAKEFLAGS?=-j8"],
    "-- an earlier word takes": ["MAKEFLAGS=-I", "MAKEFLAGS+=-- -j8"],
}


@pytest.mark.parametrize("cell", WORDS)
@pytest.mark.parametrize("version", ["4.3", "4.4.1"])
def test_the_options_width_stands_with_no_gate(tmp_path, makes, helper, version, cell):  # noqa: F811
    peak, ran, _, vault = _run(tmp_path, makes(version), helper, ["-j3", *WORDS[cell]])
    most = 4 if cell == "append with no width" else 3  # relayed: past its 3 only on the pool's idle tokens
    assert (peak <= most, ran, sorted(vault)) == (True, 8, sorted(b"abc")), peak


@pytest.mark.parametrize(
    "word",
    [
        "AM_MAKEFLAGS=-j4",
        "MAKEFLAGS=-k -I/usr/java",
        "MAKEFLAGS=-k --jobserver-style=pipe",
        "MAKEFLAGS=k -- CFLAGS=-O2\\ -g",
        "MAKEFLAGS=k --no-print-directory -- CFLAGS=-O2\\ -g",
    ],
)
def test_a_word_with_no_width_keeps_the_relay(tmp_path, makes, helper, word):  # noqa: F811
    """Breaker pass 2: handed on as written, `-j8` beside each ran 8 at once under a pool of 4."""
    peak, ran, _, vault = _run(tmp_path, makes("4.4.1"), helper, ["-j8", word])
    assert (peak <= 4, ran, sorted(vault)) == (True, 8, sorted(b"abc")), peak


def test_a_bare_j_beside_a_words_width_joins_the_pool(tmp_path, makes, helper):  # noqa: F811
    """Handed on as written, plain make's `-j` took all 8 at once."""
    peak, ran, _, vault = _run(tmp_path, makes("4.4.1"), helper, ["-j", "MAKEFLAGS=-k -j2"])
    assert (peak <= 4, ran, sorted(vault)) == (True, 8, sorted(b"abc")), peak


@pytest.mark.parametrize("word", ["MAKEFLAGS=-k -j8", "MAKEFLAGS=-k -j$(N)", "MAKEFLAGS=-hj8"])
def test_a_refused_auth_gives_way_to_the_live_pool(tmp_path, makes, helper, gate, word):  # noqa: F811
    behind = f"--jobserver-auth=fifo:{tmp_path / 'vault'} --jobserver-auth=fifo:/nonexistent "
    peak, ran, _, _ = _run(tmp_path, makes("4.4.1"), helper, [word, "N=8"], refused=behind, LD_PRELOAD=gate)
    assert 2 <= peak <= 4 and ran == 8, peak


@pytest.mark.parametrize("shell", SHELLS)
def test_many_appends_are_read_in_linear_time(shell):
    script = SRC + ' MAKEFLAGS=; bga_make_scan "$@"; bga_mf_args; printf "%s" "$bga_aw"'

    def appends(n):
        return _timed(shell, script, [*["MAKEFLAGS+=-k V=" + "a" * 43] * n, "MAKEFLAGS+=-j8"], bound=40)

    small, _ = appends(4000)
    took, found = appends(16000)
    assert found == "8" and took < 8 * max(small, 0.05), (small, took, found)
