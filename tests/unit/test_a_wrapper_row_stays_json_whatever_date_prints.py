"""A sandbox's `date` may not know `%N`; the wrapper's ledger row must parse anyway."""

import json
import os
import pathlib
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
COMMON = REPO / "tools/jobserver/client/wrappers/_common.sh"

DATES = {
    "gnu": None,
    "literal_n": 'case "$1" in +%s.%N) echo 1764660000.%N ;; *) echo 1764660000 ;; esac',
    "empty_n": 'case "$1" in +%s.%N) echo 1764660000. ;; *) echo 1764660000 ;; esac',
    "broken": "echo garbage; exit 0",
    "absent": "exit 127",
}


@pytest.mark.parametrize("kind", sorted(DATES))
def test_the_row_parses_and_its_time_is_a_number(tmp_path, kind):
    path = os.environ.get("PATH", "")
    if DATES[kind] is not None:
        fake = tmp_path / "bin"
        fake.mkdir()
        (fake / "date").write_text("#!/bin/sh\n" + DATES[kind] + "\n")
        (fake / "date").chmod(0o755)
        path = f"{fake}:{path}"
    ledger = tmp_path / "ledger.jsonl"
    script = f'. "{COMMON}"; bga_tool=make; bga_held=1; bga_ledger acquire'
    env = {**os.environ, "PATH": path, "BST_TRACE_JOBSERVER_LEDGER": str(ledger)}
    subprocess.run(["sh", "-c", script], env=env, check=True, timeout=30)
    row = json.loads(ledger.read_text().splitlines()[-1])
    assert isinstance(row["t"], (int, float)), row
    if kind in ("literal_n", "empty_n"):
        assert row["t"] == 1764660000, row
