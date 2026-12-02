"""UX-1514 review: a helper that read no token from an empty vault writes `acquire 0` then `release 0`
(docs/design/jobserver-protocol.md: `tokens` possibly 0); the hold reader pairs them as nothing - no hold,
no `unpaired` - whether the rows come from the real `bga-token` or sit beside a real hold of the same holder.
"""

import os
import subprocess

import pytest
import token_fault

from tools.jobserver.ledger import read_jobserver_ledger, summarize_jobserver_holds


@pytest.fixture(scope="module")
def helper():
    built = token_fault.build_helper()
    if built is None:
        pytest.fail("this tree's token.c did not build")
    return built


def test_the_real_helper_on_an_empty_vault_books_nothing(tmp_path, helper):
    vault, ledger = tmp_path / "vault", tmp_path / "ledger.jsonl"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)  # open, and empty
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{vault}"}
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(ledger), BST_TRACE_ELEMENT="e.bst")
    try:
        argv = [helper, "run", "--tool", "ninja", "--cap", "4", "--budget-ms", "10", "--", "true"]
        assert subprocess.run(argv, env=env, check=False).returncode == 0
    finally:
        os.close(fd)
    rows = read_jobserver_ledger(str(ledger))
    assert [(row["event"], row["tokens"]) for row in rows] == [("acquire", 0), ("release", 0)], rows
    holds = summarize_jobserver_holds(rows)
    assert (holds["unpaired"], holds["by_tool"], holds["by_element"]) == (0, {}, {}), holds


def _row(event, tokens, t):
    return {"event": event, "tool": "ninja", "pid": 7, "tokens": tokens, "t": t, "inv": "i", "element": "e.bst"}


@pytest.mark.parametrize(
    "events",
    [
        [("acquire", 2, 1.0), ("release", 2, 2.0), ("acquire", 0, 3.0), ("release", 0, 4.0)],
        [("acquire", 0, 1.0), ("release", 0, 2.0), ("acquire", 2, 3.0), ("release", 2, 5.0)],
        [("acquire", 0, 1.0), ("acquire", 2, 2.0), ("release", 0, 3.0), ("release", 2, 4.0)],
    ],
    ids=["zero-after", "zero-before", "zero-inside"],
)
def test_a_zero_pair_beside_a_real_hold_leaves_one_hold(events):
    holds = summarize_jobserver_holds([_row(*event) for event in events])
    assert holds["unpaired"] == 0 and holds["by_tool"]["ninja"]["holds"] == 1, holds
    assert holds["by_tool"]["ninja"]["open"] == 0, holds
