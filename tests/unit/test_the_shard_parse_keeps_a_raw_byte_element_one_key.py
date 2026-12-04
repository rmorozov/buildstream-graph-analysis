"""UX-1600: the capture report takes its pid and tool maps from the shard parse (`JobserverReads`, UX-1440), so a
raw-byte element reads there, per process, as the ledger keeps it (`surrogateescape`, UX-1512): one key in the token
table, in one shard or across two, while every other Plane 2 consumer keeps the `ignore` form it read before.
"""

import gzip

import pytest

from tests.unit.test_a_raw_byte_element_name_is_one_key import NAME, _captured
from tools import bst_native_build_tracer as tracer
from tools.jobserver.ledger import LedgerRows, summarize_jobserver_tokens_by_element

RAW = NAME.decode("utf-8", "surrogateescape")


def _reads(raw, shards):
    merged = tracer.JobserverReads()
    for shard in range(shards):
        merged.merge(tracer.shard_records(raw, shard, shards, reads=True)[4])
    return merged.finish()


@pytest.mark.parametrize("shards", [1, 2])
@pytest.mark.parametrize("packed", [False, True], ids=["plain", "gzipped"])
def test_a_raw_byte_element_is_one_key_in_the_reports_token_table(tmp_path, shards, packed):
    raw, ledger = _captured(tmp_path)
    if packed:
        with open(raw, "rb") as plain, gzip.open(raw + ".gz", "wb") as out:
            out.write(plain.read())
        raw += ".gz"
    tool_pids, ends, pid_to_element = _reads(raw, shards)
    assert (pid_to_element, tool_pids, ends) == ({5: RAW}, {RAW: {5}}, {RAW: 4_000_000})
    with LedgerRows(ledger) as rows:
        by_element, unmapped = summarize_jobserver_tokens_by_element(rows, pid_to_element, tool_pids, ends)
    assert (list(by_element), unmapped) == ([RAW], 0), by_element


def test_the_records_keep_the_ignore_form(tmp_path):
    raw, _ledger = _captured(tmp_path)
    store = tracer.shard_records(raw, reads=True)[0]
    assert {record["element"] for record in store.merged()} == {"e.bst"}


def test_a_plain_name_and_its_raw_forms_stay_apart_as_the_serial_reader_keeps_them(tmp_path):
    """The round-196 breaker's log: `e.bst` beside `e\\xff.bst` and `e\\xfe.bst`, three keys in both readers."""
    raw = tmp_path / "raw.log"
    lines = []
    for pid, name in ((5, b"e.bst"), (6, b"e\xff.bst"), (7, b"e\xfe.bst")):
        head = b"pid=%d ppid=1 ts=%s element=" % (pid, b"%s") + name + b" inv=i%d src=hook" % pid
        lines.append(b"START " + head % b"1.000000" + b" cmd=/usr/bin/make\n")
        lines.append(b"END " + head % b"2.000000" + b" exit=0 utime=0.1 stime=0.0 maxrss_kb=9 cmd=/usr/bin/make\n")
    raw.write_bytes(b"".join(lines))
    want = {5: "e.bst", 6: "e\udcff.bst", 7: "e\udcfe.bst"}
    assert _reads(str(raw), 1)[2] == tracer.read_pid_to_element(str(raw)) == want
    assert _reads(str(raw), 1)[0] == tracer.read_jobserver_tool_pids(str(raw))[0] == {e: {p} for p, e in want.items()}
