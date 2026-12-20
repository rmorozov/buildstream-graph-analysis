"""`UX-2414`: a breaker Low is one line in the round document until a second round repeats it.

holds: rules.md#systems-code-tools-jobserver-tools-native-trace-the-tracer-gets-a-breaker-after-the-integrator-when-dev-breaker-due-py-says-due-and-again-on-each-commit-answering-a-review-finding-ux-1491-a-breakers-low-is-one-line-under-breaker-lows-until-a-second-round-repeats-it-ux-2414
"""

import hashlib
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import _close_task_checks as checks
import dev_breaker_due as breaker
import dev_close_task as tasks

LOW_A = "- low · `tools/jobserver/vault.py` · failed-write · a short write leaves a torn row · `/dev/full`"
LOW_B = "- low · `tools/jobserver/proxy.py` · capacity · a 64 KiB pipe stalls the give back · `64 KiB`"
ROUND_237 = f"# Round 237\n\n## Findings\n\nHigh: UX-2471 a refund taken twice.\n\n## Breaker Lows\n\n{LOW_A}\n{LOW_B}\n\n## Close\n"
ROUND_238 = f"# Round 238\n\n## Breaker Lows\n\n{LOW_A}\n{LOW_A}\n"
KEY_A = breaker.low_key("tools/jobserver/vault.py", "failed-write")
KEY_B = breaker.low_key("tools/jobserver/proxy.py", "capacity")


def _task(number, priority="Low", header="", found="round 237, the breaker's pass"):
    low = f"**Low:** {header}\n\n" if header else ""
    return (
        f"# UX-{number}: x\n\n**Priority:** {priority} | **Status:** \N{LARGE RED CIRCLE} Not Started"
        f" | **Found by:** {found} | **Topic:** guards | **Area:** tools\n\n{low}## Motivation\n"
    )


@pytest.fixture
def tree(tmp_path):
    scenarios, audits = tmp_path / "scenarios", tmp_path / "audits"
    scenarios.mkdir()
    audits.mkdir()
    (audits / "round-237.md").write_text(ROUND_237, encoding="utf-8")

    def write(name, text):
        (scenarios / name).write_text(text, encoding="utf-8")

    def problems():
        return checks.low_problems(scenarios, audits)

    return write, problems, audits


def test_the_key_is_the_ledgers_hash_of_path_and_class():
    want = hashlib.sha1(b"tools/jobserver/vault.py \xc2\xb7 failed-write", usedforsecurity=False).hexdigest()[:7]
    assert want == KEY_A


def test_a_report_with_one_high_and_two_lows_files_only_the_high(tree):
    write, problems, _ = tree
    write("UX-2471-a-refund-taken-twice.md", _task(2471, priority="High"))
    assert problems() == []
    assert set(breaker.low_sightings(tree[2])) == {KEY_A, KEY_B}


def test_a_second_round_repeating_a_low_needs_its_task_file(tree):
    write, problems, audits = tree
    (audits / "round-238.md").write_text(ROUND_238, encoding="utf-8")
    red = problems()
    assert len(red) == 1 and KEY_A in red[0] and "no task file" in red[0]
    write("UX-2480-a-torn-row.md", _task(2480, header="`tools/jobserver/vault.py` · failed-write"))
    assert problems() == []


def test_one_document_repeating_a_line_is_one_sighting(tree):
    write, problems, audits = tree
    (audits / "round-237.md").write_text(ROUND_237 + f"\n{LOW_A}\n", encoding="utf-8")
    assert breaker.low_sightings(audits)[KEY_A][2] == ["round-237.md"]
    assert problems() == []


def test_a_first_sighting_low_task_file_is_refused(tree):
    write, problems, _ = tree
    write("UX-2480-a-stall.md", _task(2480, header="`tools/jobserver/proxy.py` · capacity"))
    red = problems()
    assert len(red) == 1 and KEY_B in red[0] and "first-sighting" in red[0]


def test_a_breaker_low_without_its_header_is_refused(tree):
    write, problems, _ = tree
    write("UX-2480-a-stall.md", _task(2480))
    assert "no **Low:**" in problems()[0]


def test_a_breaker_found_high_or_an_earlier_row_is_not_a_low(tree):
    write, problems, _ = tree
    write("UX-2480-a-high.md", _task(2480, priority="High"))
    write("UX-2300-an-earlier-low.md", _task(2300))
    write("UX-2481-a-verifier-low.md", _task(2481, found="round 237, the verifier"))
    assert problems() == []


def test_a_low_naming_no_closed_class_is_refused(tree):
    _, problems, audits = tree
    (audits / "round-238.md").write_text(
        "## Breaker Lows\n\n- low · `a.py` · cosmic-ray · a flip · `x`\n", encoding="utf-8"
    )
    assert any("cosmic-ray" in p for p in problems())


def test_the_listing_prints_the_key_and_its_rounds(tree, monkeypatch, capsys):
    monkeypatch.setattr(breaker, "AUDITS", tree[2])
    assert breaker.main(["--lows"]) == 0
    out = capsys.readouterr().out
    assert f"{KEY_A} · 1 seen (line)" in out and "round-237.md" in out


def test_check_runs_it_on_the_real_tree():
    run = next(run for _what, run in tasks.CHECKS if "low_problems" in run.__code__.co_names)
    assert run() == []


def test_the_brief_names_the_form_and_every_class():
    brief = " ".join((REPO / ".claude/agents/breaker.md").read_text(encoding="utf-8").split())
    assert "## Breaker Lows" in brief and "- low · `path` · <class>" in brief
    assert all(f"`{name}`" in brief for name in breaker.LOW_CLASSES)


def test_a_path_spelled_two_ways_is_one_low(tree):
    write, problems, audits = tree
    (audits / "round-238.md").write_text(
        f"# Round 238\n\n## breaker lows\n\n{LOW_A.replace('`tools/', '`./tools/')}\n", encoding="utf-8"
    )
    assert breaker.low_sightings(audits)[KEY_A][2] == ["round-237.md", "round-238.md"]
    assert any(KEY_A in p for p in problems())


def test_a_low_written_off_the_form_is_malformed(tree):
    _, _, audits = tree
    off = LOW_A.replace("- low", "- Low", 1)
    (audits / "round-238.md").write_text(f"# Round 238\n\n## Breaker Lows\n\n{off}\n* low · x\n", encoding="utf-8")
    assert len(breaker.low_malformed(audits)) == 2
