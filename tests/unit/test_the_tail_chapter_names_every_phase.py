"""`UX-1442`: the native-trace chapter's tail phases, their stages and parts are `tail.json`'s vocabularies."""

import pathlib
import re

from bga import disclosure

REPO = pathlib.Path(__file__).resolve().parents[2]
CHAPTER = REPO / "docs" / "design" / "areas" / "tools-native_trace.md"


def _phases_paragraph():
    text = CHAPTER.read_text()
    start = text.index("**Phases.**")
    return " ".join(text[start : text.index("\n\n", start)].split())


def _group(paragraph, pattern):
    match = re.search(pattern, paragraph)
    assert match, f"the Phases paragraph has no {pattern}"
    return re.findall(r"`([^`]+)`", match.group(1))


def test_the_phases_are_the_vocabulary():
    paragraph = _phases_paragraph()
    before = _group(paragraph, r"`before` \(([^)]*)\)")
    after = _group(paragraph, r"`after` \(([^)]*)\)")
    assert set(before) | set(after) == set(disclosure.VOCABULARIES["tail_phase"].allowed)
    assert not set(before) & set(after)


def test_the_stages_are_the_vocabulary():
    paragraph = _phases_paragraph()
    stages = set(re.findall(r"`(\w+)` \(", paragraph))
    assert stages == set(disclosure.VOCABULARIES["tail_stage"].allowed), stages


def test_the_parts_are_the_vocabulary():
    parts = _group(_phases_paragraph(), r"has parts: (.*)\.$")
    assert set(parts) == set(disclosure.VOCABULARIES["tail_part"].allowed), parts


def test_the_before_phase_is_the_one_timed_before_the_build():
    before = _group(_phases_paragraph(), r"`before` \(([^)]*)\)")
    sources = "".join(path.read_text() for path in sorted((REPO / "tools").glob("*.py")))
    timed = set(re.findall(r'progress\.timed\("([^"]+)"[^)]*before_build=True', sources))
    assert timed and set(before) == timed, (before, timed)
