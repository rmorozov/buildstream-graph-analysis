"""UX-1545 review 3: the shim-file cursor keeps at most 16 bytes a row it applied, read whole and again after a
restart (a copy of the file renamed over it), measured by `tracemalloc` in a fresh interpreter, never by wall clock.
"""

import json
import os
import subprocess
import sys

ROWS = 50_000
MEASURE = """
import json, os, sys, tracemalloc
from tools.jobserver._io import _START, _complete_rows
path = sys.argv[1]
tracemalloc.start()
base = tracemalloc.get_traced_memory()[0]
cursor, read = _START, 0
rows, cursor = _complete_rows(path, cursor)
read += len(rows)
rows = None
first = tracemalloc.get_traced_memory()[0] - base
os.replace(path + ".copy", path)
rows, cursor = _complete_rows(path, cursor)
again = len(rows)
rows = None
second = tracemalloc.get_traced_memory()[0] - base
print(json.dumps({"read": read, "again": again, "first": first, "second": second}))
"""


def test_the_cursor_keeps_at_most_16_bytes_a_row(tmp_path):
    path = tmp_path / "decisions.jsonl"
    text = "".join(
        f"\n{json.dumps({'element': f'e{i % 500}.bst', 'pid': 1000 + i, 't': 1.0 + i})}\n" for i in range(ROWS)
    )
    path.write_text(text, encoding="utf-8")
    (tmp_path / "decisions.jsonl.copy").write_text(text, encoding="utf-8")
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    run = subprocess.run(
        [sys.executable, "-c", MEASURE, str(path)], cwd=repo, capture_output=True, text=True, check=True, timeout=120
    )
    got = json.loads(run.stdout)
    assert (got["read"], got["again"]) == (ROWS, 0), got  # every row once; the copy re-applies none
    per_row = {"first": got["first"] / ROWS, "second": got["second"] / ROWS}
    assert max(per_row.values()) <= 16, per_row
