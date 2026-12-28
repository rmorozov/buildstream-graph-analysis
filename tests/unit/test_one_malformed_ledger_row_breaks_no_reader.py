"""UX-1514 review: a sandbox writes the ledger, so any row may be malformed; every reader skips it and reads
the rest unchanged. Each bad row is added to one good ledger; every reader of `tools/jobserver/ledger.py`,
`audit._refills_by_cause` and `report_block` must return what the good ledger alone gives for its good rows.
"""

import json

import pytest

from tools.jobserver import audit
from tools.jobserver import ledger as L

GOOD = [
    {"t_us": 1, "pool": 4, "action": "add", "cause": "idle", "reason": "x"},
    {"t_us": 2, "pool": 5, "action": "hold", "cause": "no_sample", "reason": "rss 1"},
    {"event": "acquire", "tool": "ninja", "pid": 7, "tokens": 2, "t": 1.0, "inv": "i", "element": "e.bst"},
    {
        "event": "acquire",
        "tool": "cc",
        "pid": 6,
        "tokens": 1,
        "t": 1.5,
        "element": "e.bst",
        "want": 2,
        "got": 1,
        "wait_s": 0.25,
    },
    {"event": "release", "tool": "cc", "pid": 6, "tokens": 1, "t": 2.0, "element": "e.bst"},
    {"event": "release", "tool": "ninja", "pid": 7, "tokens": 2, "t": 3.0, "inv": "i", "element": "e.bst"},
    {"event": "admission_wait", "element": "e.bst", "pid": 3, "wait_us": 100, "t": 1.0},
    {"event": "leaked", "tool": "ld", "pid": 9, "tokens": 1, "t": 2.0},
    {"event": "repaid", "element": "e.bst", "tokens": 1, "t": 2.5, "cause": "sandbox_exit"},
]
#: A holder on the projected element, so a reader that takes a bad row changes what `_read` sees.
HOLDER = '{"event":"acquire","tool":"bad","pid":8,"tokens":2,"t":1.0,"inv":"j","element":"e.bst","want":2,"got":2,"wait_s":0.5}'
#: UX-1517 breaker: a measured acquire with no element and no invocation reaches the waits reader's pid map.
UNOWNED = '{"event":"acquire","tool":"cc","pid":%s,"tokens":1,"t":1.0,"want":1,"got":1,"wait_s":0.5}'
BIG = "1" + "0" * 400


def _holder(**bad):
    row = json.loads(HOLDER)
    text = json.dumps({key: row[key] for key in row if key not in bad})[:-1]
    return text + "".join(f', "{key}": {value}' for key, value in bad.items()) + "}"


#: A hold reader takes these three (an absent `t`, a finite one, a count): they go to `x.bst`, off the projection.
ELSEWHERE = '"x.bst"'
#: One raw line each; the value is written as JSON text, so `1e400` reads back as inf and BIG as a 401-digit int.
BAD = {
    "t empty": _holder(t='""', element=ELSEWHERE),
    "t 400 digits": _holder(t=BIG),
    "t 1e308": _holder(t="1e308", element=ELSEWHERE),
    "t inf": _holder(t="1e400"),
    "t string inf": _holder(t='"1e400"'),
    "t list": _holder(t="[1]"),
    "t string": _holder(t='"x"'),
    "pid null": _holder(pid="null"),
    "tokens string": _holder(tokens='"2"'),
    "tokens list": _holder(tokens="[2]"),
    "tokens inf": _holder(tokens="1e400"),
    "tokens 400 digits": _holder(tokens=BIG, element=ELSEWHERE),
    "pid list": _holder(pid="[8]"),
    "pid list, unowned wait": UNOWNED % "[8]",
    "pid dict, unowned wait": UNOWNED % '{"a": 1}',
    "tool int": _holder(tool="7"),
    "element int": _holder(element="7"),
    "element list": _holder(element="[7]"),
    "cause int": '{"t_us":3,"pool":5,"action":"hold","cause":7,"reason":"x"}',
    "cause list": '{"t_us":3,"pool":5,"action":"hold","cause":[7],"reason":"x"}',
    "action list": '{"t_us":3,"pool":5,"action":["add"],"cause":"idle"}',
    "action int": '{"t_us":3,"pool":5,"action":7,"cause":"idle"}',
    "pool string": '{"t_us":3,"pool":"5","action":"hold","cause":"no_sample"}',
    "pool list": '{"t_us":3,"pool":[5],"action":"hold","cause":"no_sample"}',
    "wait string": '{"event":"admission_wait","element":"x.bst","pid":4,"wait_us":"x","t":1.0}',
    "wait inf": '{"event":"admission_wait","element":"x.bst","pid":4,"wait_us":1e400,"t":1.0}',
    "wait element list": '{"event":"admission_wait","element":["x"],"pid":4,"wait_us":5,"t":1.0}',
    "leaked tokens inf": '{"event":"leaked","tool":"ld","pid":10,"tokens":1e400,"t":2.0}',
    "repaid cause list": '{"event":"repaid","element":"x.bst","tokens":1,"t":2.5,"cause":["sandbox_exit"]}',
    "a list": "[1, 2]",
    "element lone surrogate": _holder(element=r'"\ud800x.bst"'),
    "wait element lone surrogate": r"""{"event":"admission_wait","element":"\ud800","pid":4,"wait_us":5,"t":1.0}""",
    "a string": '"acquire"',
    "a number": "7",
    "null": "null",
}


def _read(path) -> dict:
    """Every reader, projected onto what the good rows give."""
    rows = L.read_jobserver_ledger(str(path))
    holds = L.summarize_jobserver_holds(rows, {})
    waits = L.summarize_jobserver_waits(rows, {6: "e.bst"})
    by_element, _unmapped = L.summarize_jobserver_tokens_by_element(rows, {}, None, {"e.bst": 9_000_000})
    decisions = L.summarize_jobserver_decisions(str(path))
    capture = {
        "jobserver": 6,
        "jobserver_seed": 5,
        "jobserver_auth": "fd",
        "jobserver_pool_mode": "dynamic",
        "capacity": 6,
        "jobserver_ledger_path": str(path),
        "jobserver_status_path": None,
        "plan_path": None,
        "broker_status_path": None,
        "element_kinds_present": True,
        "jobserver_decisions_path": None,
        "jobserver_wrappers": [],
    }
    block = L.report_block(capture)
    return {
        "holds": (holds["by_tool"].get("ninja"), holds["by_element"].get("e.bst"), holds["unpaired"]),
        "tokens": by_element.get("e.bst"),
        "admission": L.ledger_reductions(rows, 4)["jobserver_admission_wait_by_element"].get("e.bst"),
        "ledger": L.summarize_jobserver_ledger(str(path), 6),
        "decisions": (
            [c for c in decisions["by_cause"] if c["cause"] in ("idle", "no_sample")],
            decisions["reversals"],
        ),
        "leaks": L.summarize_jobserver_leaks(str(path)),
        "rss": L.count_rss_withheld(str(path)),
        "books": L.summarize_jobserver_books(str(path)),
        "refills": audit._refills_by_cause(str(path)),
        "report holds": block["jobserver_holds"]["by_tool"].get("ninja"),
        "waits": waits["by_element"].get("e.bst"),
        "report waits": block["jobserver_waits"]["by_element"].get("e.bst"),
    }


@pytest.fixture(scope="module")
def baseline(tmp_path_factory):
    path = tmp_path_factory.mktemp("good") / "ledger.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in GOOD))
    return _read(path)


@pytest.mark.parametrize("name", sorted(BAD))
def test_a_malformed_row_is_skipped_by_every_reader(tmp_path, baseline, name):
    path = tmp_path / "ledger.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in GOOD) + BAD[name] + "\n")
    assert _read(path) == baseline, BAD[name]


def _acquire(text):
    row = json.loads(text)
    return row if isinstance(row, dict) and row.get("event") == "acquire" else None


@pytest.mark.parametrize("name", sorted(name for name in BAD if _acquire(BAD[name])))
def test_the_wait_reader_refuses_what_the_hold_reader_refuses(name):
    """UX-1517 breaker: one acquire, its wait fields agreeing with its tokens - the readers agree on malformed and
    on taking it."""
    row = _acquire(BAD[name])
    if isinstance(row.get("tokens"), int) and row["tokens"] > 0:
        row["want"] = row["got"] = row["tokens"]
    rows = [row]
    holds, waits = L.summarize_jobserver_holds(rows), L.summarize_jobserver_waits(rows)
    assert waits["malformed"] == holds["malformed"], BAD[name]
    assert bool(waits["by_element"]) == bool(holds["by_element"] or holds["by_tool"]), BAD[name]


@pytest.mark.parametrize("name", ["t 400 digits", "t inf", "t list", "tokens string", "tool int", "element int"])
def test_a_malformed_holder_row_is_counted(name):
    rows = [json.loads(BAD[name])]
    assert L.summarize_jobserver_holds(rows)["malformed"] == 1, BAD[name]
