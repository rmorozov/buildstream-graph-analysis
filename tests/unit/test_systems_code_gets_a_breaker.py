"""`UX-1491`: systems code is attacked from its invariants by a reader that cannot edit.

holds: rules.md#systems-code-tools-jobserver-tools-native-trace-the-tracer-gets-a-breaker-after-the-integrator-when-dev-breaker-due-py-says-due-and-again-on-each-commit-answering-a-review-finding-ux-1491-a-breakers-low-is-one-line-under-breaker-lows-until-a-second-round-repeats-it-ux-2414
"""

import pathlib
import re
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools import dev_breaker_due as breaker

BRIEF = REPO / ".claude/agents/breaker.md"
#: The fault classes rounds 179-180's review used; the verifier carries the same list (`UX-1493`).
FAULTS = (
    "a signal",
    "a failed write",
    "an identity that collides",
    "a capacity edge",
    "scale",
    "a mode the guards never run",
    "two orders of the same two events",
)


def _head():
    return re.match(r"^---\n(.*?)\n---\n", BRIEF.read_text(encoding="utf-8"), re.S).group(1)


def _body():
    return " ".join(BRIEF.read_text(encoding="utf-8").split()).replace("**", "")


@pytest.mark.parametrize(
    "path",
    (
        "tools/jobserver/broker.py",
        "tools/jobserver/client/wrappers/_common.sh",
        "tools/native_trace/hook.c",
        "tools/bst_native_build_tracer.py",
    ),
)
def test_a_systems_path_makes_it_due(path):
    assert breaker.due(["docs/audits/round-182.md", path]) == [path]


def test_the_rest_of_the_tree_does_not():
    assert breaker.due(["bga/viewer/page.py", "tools/dev_sizes.py", "docs/contributing/rules.md"]) == []


def test_it_runs_on_opus_at_high_and_cannot_edit():
    head = _head()
    assert re.search(r"^model:\s*opus\s*$", head, re.M)
    assert re.search(r"^effort:\s*high\s*$", head, re.M)
    tools = re.search(r"^tools:\s*(.+)$", head, re.M).group(1)
    assert not {"Edit", "Write"} & set(re.findall(r"\w+", tools))


@pytest.mark.parametrize("fault", FAULTS)
def test_the_brief_names_each_fault_class(fault):
    assert f"- {fault}" in _body(), f"breaker.md does not try {fault!r}"


def test_it_reproduces_before_it_reports_and_reads_invariants_not_rows():
    body = _body()
    assert "Reproduce before you report" in body
    assert "with the task files closed" in body
    assert "every commit that answers a review finding" in body


def test_the_pipeline_names_it_where_it_runs():
    text = " ".join((REPO / "CLAUDE.md").read_text(encoding="utf-8").split())
    assert "`breaker`" in text and "dev_breaker_due.py" in text
