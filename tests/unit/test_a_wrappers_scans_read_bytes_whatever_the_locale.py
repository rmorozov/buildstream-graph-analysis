"""UX-1712: the wrappers' scans read bytes, and the tool they exec keeps the locale it was given.

bash 5.2 under a UTF-8 locale returned heap bytes from `${x%%\\\\*}` on an invalid UTF-8 byte; `_common.sh` sets
`LC_ALL=C` when sourced and `bga_exec` gives the locale back before every exec.
"""

import re
import shutil
import subprocess

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
COMMON = WRAPPERS / "_common.sh"
SHELLS = [sh for sh in ("dash", "bash") if shutil.which(sh)]
JSON = '. "$1"; bga_json "$2"; printf %s "$bga_s"'
RSP = (
    '. "$1"; bga_gram=new bga_mode=collect bga_k=0 bga_ddk=0 bga_size=0 bga_ats=0 bga_ta= bga_tw= bga_w1= bga_w2= '
    'bga_wc1=0 bga_wc2=0; bga_at "$2" 0; printf %s "$bga_tw$bga_w2$bga_w1"'
)
INVALID = b"\xc3\\\r"


def _runs(shell, script, arg, locale, n):
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": locale}
    return {
        subprocess.run([shell, "-c", script, shell, str(COMMON), arg], capture_output=True, env=env).stdout
        for _ in range(n)
    }


@pytest.mark.parametrize("shell", SHELLS)
def test_json_reads_an_invalid_utf8_byte_as_the_c_locale_does(shell):
    assert _runs(shell, JSON, INVALID, "C.UTF-8", 10) == _runs(shell, JSON, INVALID, "C", 1) == {b"\xc3\\\\?"}


@pytest.mark.parametrize("shell", SHELLS)
def test_a_response_file_reads_an_invalid_utf8_byte_as_the_c_locale_does(shell, tmp_path):
    (tmp_path / "a.rsp").write_bytes(INVALID + b"\n")
    rsp = str(tmp_path / "a.rsp")
    assert _runs(shell, RSP, rsp, "C.UTF-8", 10) == _runs(shell, RSP, rsp, "C", 1) == {b"\xc3\r\x1f"}


@pytest.mark.parametrize("locale", ["C.UTF-8", None], ids=["set", "unset"])
@pytest.mark.parametrize("tool", ["make", "ld.lld"])
@pytest.mark.parametrize("shell", SHELLS)
def test_the_tool_keeps_the_locale_it_was_given(tmp_path, shell, tool, locale):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / tool).write_text('#!/bin/sh\nprintf "%s" "${LC_ALL-unset}"\n')
    (bin_dir / tool).chmod(0o755)
    env = jobserver_peak.clean_env([WRAPPERS, bin_dir])
    env.pop("LC_ALL", None)
    if locale:
        env["LC_ALL"] = locale
    out = subprocess.run([shell, str(WRAPPERS / tool)], capture_output=True, text=True, env=env, check=True)
    assert out.stdout == (locale or "unset"), out


@pytest.mark.skipif("bash" not in SHELLS, reason="this shell is not installed on the host")
def test_an_uninstalled_locale_is_given_back_with_no_second_warning(tmp_path):
    """Steward's breaker, round 203: bash warned again on `bga_exec`'s restore (2 stderr lines, 1 before)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "make").write_text('#!/bin/sh\nprintf "%s" "${LC_ALL-unset}"\n')
    (bin_dir / "make").chmod(0o755)
    env = jobserver_peak.clean_env([WRAPPERS, bin_dir]) | {"LC_ALL": "xx_YY.UTF-8"}
    out = subprocess.run(["bash", str(WRAPPERS / "make")], capture_output=True, text=True, env=env, check=True)
    assert out.stdout == "xx_YY.UTF-8" and out.stderr.count("setlocale") <= 1, out


def test_every_exec_of_a_tool_gives_the_locale_back():
    """A bare `exec cmd` in `_common.sh` runs a tool under `LC_ALL=C`: only `bga_exec`'s own and `bga_fits`' probe."""
    bare = [
        line.strip()
        for line in COMMON.read_text().splitlines()
        if re.search(r"(?<!bga_launch )\bexec\s+[^\s<>0-9]", line) and not line.lstrip().startswith("#")
    ]
    assert bare == ['exec "$@"', 'exec /bin/sh -c : "$real" "$real" "$bga_pad256" "$@"'], bare
