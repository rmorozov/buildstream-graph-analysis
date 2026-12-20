"""UX-2286: the CI lab smoke's notice names each reading, the refusals and `unattributed`, and reds only on a fail."""

from tools.vcpu import checks, smoke


def _doc(c1, refused=False):
    run = {"id": "normal-n4-auto-s1-r0", "kind": "normal", "n": 4, "arm": "auto", "checks": {"C1": {"verdict": c1}}}
    run["tool_costs"] = {"unattributed": {"count": 3}}
    other = {"id": "normal-n13-auto-s1-r0", "kind": "normal", "n": 13, "arm": "auto", "verdict": "refused"}
    if refused:
        other["verdict"] = "refused"
    return {"runs": [run, other], "verdicts": checks.summarize([run])}


def test_a_failing_checker_reds_and_a_passing_one_does_not():
    line, failed = smoke.notice(_doc("fail"))
    assert failed and "C1 1 of 1 runs failed" in line
    line, failed = smoke.notice(_doc("pass"))
    assert not failed and "C1 no failure in 1 of 1 runs" in line


def test_the_notice_names_refusals_and_unattributed_records():
    line, _ = smoke.notice(_doc("unjudged", refused=True))
    assert line.startswith("::notice title=UX-2286 lab smoke::")
    assert "refused 1 of 2: ['normal-n13-auto-s1-r0']" in line and "unattributed 3" in line
    assert "not judged: unjudged" in line
