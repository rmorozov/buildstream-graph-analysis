"""`UX-1493`: the verifier tries every fault class before the gates, at the writer's strength.

holds: rules.md#the-verifier-attacks-before-it-conforms-one-line-per-fault-class-per-state-the-diff-takes-and-gives-back-a-blank-class-a-finding-an-opus-track-in-systems-code-is-read-at-opus-ux-1493
"""

import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
VERIFIER = REPO / ".claude/agents/verifier.md"
FAULTS = (
    "a signal",
    "a failed write",
    "an identity that collides",
    "a capacity edge",
    "scale",
    "a mode the guards never run",
    "two orders of the same two events",
)


def _body():
    return " ".join(VERIFIER.read_text(encoding="utf-8").split()).replace("**", "")


def test_the_attack_comes_before_the_acceptance_test():
    body = _body()
    assert "## Break it first" in body
    assert body.index("## Break it first") < body.index("Run the Acceptance Test command verbatim")


@pytest.mark.parametrize("fault", FAULTS)
def test_each_fault_class_is_tried(fault):
    attack = _body().split("## Break it first", 1)[1].split("## What to do", 1)[0]
    assert f"- {fault}" in attack, fault


def test_a_skipped_class_needs_its_reason():
    body = _body()
    assert "not applicable: and the reason" in body
    assert "A blank class is a finding" in body


def test_an_opus_track_in_systems_code_is_read_by_opus():
    body = _body()
    assert "launched with `model: opus`" in body
    assert "the blind Haiku pass stays beside it" in body


def test_the_breaker_and_the_verifier_try_the_same_classes():
    breaker = " ".join((REPO / ".claude/agents/breaker.md").read_text(encoding="utf-8").split()).replace("**", "")
    assert all(f"- {fault}" in breaker for fault in FAULTS)
