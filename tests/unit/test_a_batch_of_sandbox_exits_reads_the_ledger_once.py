"""UX-1455 review: every `note_done` re-read the whole ledger to close its
holders, so 96 exits over 12,000 acquire/release pairs took 6.8-7.1 s
before the broker could grant again. The count is ledger rows parsed.
"""

import json
import time

from tools.jobserver import _io, audit
from tools.jobserver import broker as broker_mod

ELEMENTS = 96
PAIRS = 12_000


def test_a_batch_of_exits_parses_each_ledger_row_about_once(tmp_path, monkeypatch):
    names = [f"e{i:02d}.bst" for i in range(ELEMENTS)]
    _, vault, _ = _io.open_jobserver(4, str(tmp_path))
    proxies_dir = tmp_path / "px"
    proxies = _io.create_jobserver_proxies(str(proxies_dir), dict.fromkeys(names, "make"))
    ledger = tmp_path / "ledger.jsonl"
    broker = broker_mod.Broker(
        vault, proxies, dict.fromkeys(names, 1), ledger_path=str(ledger), scratch={"proxies_dir": str(proxies_dir)}
    )
    with open(ledger, "w", encoding="utf-8") as handle:
        for i in range(PAIRS):
            row = {"tool": "ld.lld", "pid": 10_000 + i, "tokens": 1, "t": time.time(), "element": names[i % ELEMENTS]}
            handle.write(json.dumps({"event": "acquire", **row}) + "\n")
            handle.write(json.dumps({"event": "release", **row}) + "\n")
    parsed = []
    real = audit._HolderTail._apply
    monkeypatch.setattr(audit._HolderTail, "_apply", lambda self, line: parsed.append(1) or real(self, line))
    for name in names:
        broker.note_running(name)
        (proxies_dir / f"{name}.0123456789abcdef.done").touch()
    broker._scan_done()
    assert broker.running == set(), "every exit was seen"
    assert len(parsed) <= 2 * (2 * PAIRS), f"{len(parsed)} rows parsed for {2 * PAIRS} in the ledger"
