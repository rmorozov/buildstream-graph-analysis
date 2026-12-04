"""UX-1645: the admission broker's `requests.jsonl` reader sees a truncate whatever the regrown size - shorter
than its offset, the same, or longer - and reads every new request once.
"""

import json

import pytest

from tools.jobserver import _io
from tools.jobserver import admission as admission_mod

WIDTH = 5


def _requests(generation: str, n: int) -> str:
    rows = [json.dumps({"element": f"{generation}{i}.bst", "pid": 2000 + i, "t": float(i)}) for i in range(n)]
    return "".join(f"\n{row}\n" for row in rows)


@pytest.mark.parametrize("after", [2, 4, 9], ids=["shorter", "same-size", "longer"])
def test_every_request_written_after_a_truncate_is_read_once(tmp_path, after):
    _fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    path = tmp_path / "requests.jsonl"
    path.write_text(_requests("a", 4), encoding="utf-8")
    admission = admission_mod.AdmissionBroker(vault, {}, {}, str(path), str(tmp_path / "ledger.jsonl"))
    admission._scan_requests()
    path.write_text(_requests("b", after), encoding="utf-8")  # opened `w`: truncated, then regrown
    admission._scan_requests()
    assert [row["element"] for row in admission._pending] == [f"a{i}.bst" for i in range(4)] + [
        f"b{i}.bst" for i in range(after)
    ]
