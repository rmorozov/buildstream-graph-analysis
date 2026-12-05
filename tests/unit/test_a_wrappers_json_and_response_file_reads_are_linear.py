"""UX-1630/1713/1714: `bga_json` and `bga_rsp` are linear in their input under dash and bash.

`bga_json` escapes by one split per special and a buffered join, the seven controls no IFS splits exactly by two
splits zipped (one fork, once); `bga_rsp` splits a line on `"`, `'` and `\\` in turn and keeps its words in one
buffered string. 40000 characters cost under 8x 10000 (a copy of the rest per special was 14x to 15x); the escape
is `json.dumps`'s, a control character `?`.
"""

import json
import resource
import shutil
import subprocess

import pytest

from tests import jobserver_peak

COMMON = jobserver_peak.WRAPPERS / "_common.sh"
SHELLS = [sh for sh in ("dash", "bash") if shutil.which(sh)]
JSON = '. "$1"; shift; for x do bga_json "$x"; printf "%s\\036" "$bga_s"; done'
RSP = (
    '. "$1"; bga_gram=$2 bga_mode=collect bga_k=0 bga_ddk=0 bga_size=0 bga_ats=0 bga_ta= bga_tw= bga_w1= bga_w2= '
    'bga_wc1=0 bga_wc2=0; bga_at "$3" 0; bga_tw=$bga_tw$bga_w2$bga_w1; [ "$bga_size" -le 1048576 ] || exit 3\n'
    'set -f; IFS=$bga_us; for w in $bga_tw; do printf "%s\\037" "$w"; done'
)
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}


def _cpu(argv):
    """The child's CPU seconds and its output: a loaded runner stretches the wall, not the CPU (UX-1670)."""
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    done = subprocess.run(argv, capture_output=True, env=ENV, timeout=240)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    assert done.returncode == 0, done.stderr
    return (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime), done.stdout


def _escaped(text):
    controls = {chr(c) for c in range(32)} | {"\x7f"}
    return json.dumps("".join("?" if c in controls else c for c in text), ensure_ascii=False)[1:-1]


@pytest.mark.parametrize("shell", SHELLS)
def test_json_escapes_as_json_dumps_with_a_control_written_as_a_question_mark(shell):
    texts = ["", "plain", '"', "\\", '\\"', '"\\', 'a"b\\c"', "\t\n\r\x0b\x0c", "\x01\x7f", "x\x01\x01", "\x1fé\x02"]
    texts += ["".join(chr(c) for c in range(1, 128)), '"' * 300 + "\\" * 300 + "\x02" * 300 + "\t" * 30]
    # UX-1714: leading and doubled blanks beside the seven, which the zip's first split reads as white space.
    texts += [" \x01a", "  \t  b\n ", "\t" * 300, "\x7f\n\x01", "a\t\tb\x0b\x0c\rc", "\x81\t\x88 \x01\xff"]
    _, out = _cpu([shell, "-c", JSON, shell, str(COMMON), *texts])
    assert out.decode().split("\x1e")[:-1] == [_escaped(t) for t in texts]


@pytest.mark.parametrize("shell", SHELLS)
def test_json_escapes_the_same_whatever_ifs_the_caller_left(shell):
    """Breaker, round 203: bash built the seven's cache under a caller's IFS holding \\001, and every later call lost it."""
    texts = ["a\x01b", "\x7fc\td", "e\x02f"]
    script = '. "$1"; IFS=$(printf "\\001x"); bga_json "a\tb"; IFS=$(printf " \\t\\n"); ' + JSON.removeprefix(
        '. "$1"; '
    )
    _, out = _cpu([shell, "-c", script, shell, str(COMMON), *texts])
    assert out.decode().split("\x1e")[:-1] == [_escaped(t) for t in texts]


JSON_INPUTS = {
    "every 10th a quote": 'abcdefghi"',
    "quotes and backslashes": 'a\\b"',
    "a control": "abcdefghi\x02",
    "a tab": "abcdefghi\t",
    "a \\001": "abcdefghi\x01",
}


@pytest.mark.parametrize("kind", JSON_INPUTS)
@pytest.mark.parametrize("shell", SHELLS)
def test_json_is_linear_in_its_input(shell, kind):
    unit = JSON_INPUTS[kind]
    small, _ = _cpu([shell, "-c", JSON, shell, str(COMMON), unit * (10000 // len(unit))])
    large, out = _cpu([shell, "-c", JSON, shell, str(COMMON), unit * (40000 // len(unit))])
    assert out.decode()[:-1] == _escaped(unit * (40000 // len(unit)))
    assert large < 8 * max(small, 0.05), (small, large)


@pytest.mark.parametrize("shell", SHELLS)
def test_json_of_one_special_at_its_end_is_linear_in_its_input(shell):
    small, _ = _cpu([shell, "-c", JSON, shell, str(COMMON), "a" * 10000 + '"'])
    large, out = _cpu([shell, "-c", JSON, shell, str(COMMON), "a" * 40000 + '"'])
    assert out.decode()[:-1] == "a" * 40000 + '\\"'
    assert large < 8 * max(small, 0.05), (small, large)


RSP_LINES = {
    "quoted words, two spaces apart": ('"o.o"  ', ["o.o"]),
    "one long quoted word with escapes": ('ab\\"c', None),
    "single-quoted runs": ("'ab'c", None),
    "escaped blanks": ("ab\\ c", None),
}


@pytest.mark.parametrize("gram", ["old", "new"])
@pytest.mark.parametrize("kind", RSP_LINES)
@pytest.mark.parametrize("shell", SHELLS)
def test_a_response_file_line_is_read_in_linear_time(tmp_path, shell, kind, gram):
    unit, words = RSP_LINES[kind]

    def read(n):
        line = unit * (n // len(unit))
        if words is None:
            line = f'"{line}"' if '"' in unit else line
        (tmp_path / f"{n}.rsp").write_text(line + "\n")
        return _cpu([shell, "-c", RSP, shell, str(COMMON), gram, str(tmp_path / f"{n}.rsp")])

    small, _ = read(10000)
    large, out = read(40000)
    got = out.decode().split("\x1f")[:-1]
    if words is not None:
        assert got == words * (40000 // len(unit))
    else:
        assert len(got) == 1 and len(got[0]) > 20000, got[:1]
    assert large < 8 * max(small, 0.05), (small, large)


@pytest.mark.skipif("dash" not in SHELLS, reason="this shell is not installed on the host")
def test_a_response_file_is_linear_in_its_word_count_under_dash(tmp_path):
    """dash chains a `local` with no global behind it after every `bga_t_N`: 4x the words cost 24x to 28x the CPU.

    The `bga_t_N` themselves cost 5x to 6x per 4x in dash; the best of two runs against 12x keeps load out.
    """

    def read(n):
        (tmp_path / f"{n}.rsp").write_text('"a b"\n' * n)
        runs = [_cpu(["dash", "-c", RSP, "dash", str(COMMON), "new", str(tmp_path / f"{n}.rsp")]) for _ in range(2)]
        return min(r[0] for r in runs), runs[0][1]

    small, _ = read(10000)
    large, out = read(40000)
    assert out.decode().split("\x1f")[:-1] == ["a b"] * 40000
    assert large < 12 * max(small, 0.05), (small, large)


@pytest.mark.skipif("dash" not in SHELLS, reason="this shell is not installed on the host")
def test_a_response_file_of_two_words_a_line_is_linear_in_its_words_under_dash(tmp_path):
    """UX-1713: a variable per word walked dash's chains, x18.7 CPU from 20000 to 80000 words; best of two."""

    def read(n):
        (tmp_path / f"{n}.rsp").write_text("a b\n" * (n // 2))
        runs = [_cpu(["dash", "-c", RSP, "dash", str(COMMON), "new", str(tmp_path / f"{n}.rsp")]) for _ in range(2)]
        return min(r[0] for r in runs), runs[0][1]

    small, _ = read(20000)
    large, out = read(80000)
    assert out.decode().split("\x1f")[:-1] == ["a", "b"] * 40000
    assert large < 8 * max(small, 0.05), (small, large)
