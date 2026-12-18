"""UX-1536: a row `_common.sh` writes never carries tokens - the invariant that makes losing one (bash's two writes,
a torn helper frame between them) cost that row alone. Read from the script, every `tokens` it writes is a
literal 0; run under dash and bash with a held count set, the row it writes still says 0.
"""

import os
import pathlib
import re
import shutil
import subprocess

import pytest

from tools.jobserver._jsonl import iter_jsonl_rows

COMMON = pathlib.Path(__file__).resolve().parents[2] / "tools/jobserver/client/wrappers/_common.sh"


def test_every_tokens_field_the_shell_writes_is_a_literal_zero():
    fields = re.findall(r'\\?"tokens\\?":([^,}\s]*)', COMMON.read_text(encoding="utf-8"))
    assert fields and set(fields) == {"0"}, f"a shell row carries tokens: {fields}"


@pytest.mark.parametrize("shell", ["dash", "bash"])
def test_the_row_the_shell_writes_carries_no_tokens(tmp_path, shell):
    if not shutil.which(shell):
        pytest.skip("this shell is not installed on the host")
    ledger = tmp_path / "ledger.jsonl"
    env = {**os.environ, "BST_TRACE_JOBSERVER_LEDGER": str(ledger)}
    script = f'. "{COMMON}"; bga_tool=make; bga_held=3; bga_ledger unavailable'
    subprocess.run([shell, "-c", script], env=env, check=True, timeout=30)
    assert [row["tokens"] for row in iter_jsonl_rows(str(ledger))] == [0]
