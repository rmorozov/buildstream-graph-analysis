"""UX-1293: `directions.md`'s `##` headings are its Directions, in numeric order, and nothing else.

`UX-3340`: and the page stays short, its map lists each Direction once, and each one's argument is kept.
"""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
DIRECTIONS = REPO / "docs/design/directions.md"
HISTORY = REPO / "docs/audits/directions-history.md"
ARGUMENTS = REPO / "docs/audits/directions-arguments.md"
#: Words, not lines: a table row and a wrapped paragraph count alike. The longest is Direction 20's.
SECTION_WORDS = 450


def _headings():
    in_fence = False
    found = []
    for line in DIRECTIONS.read_text(encoding="utf-8").splitlines():
        if line.startswith("```"):
            in_fence = not in_fence
        elif not in_fence and line.startswith("## "):
            found.append(line)
    return found


def test_every_heading_is_a_direction_in_order():
    headings = _headings()
    numbers = [re.match(r"## Direction (\d+):", h) for h in headings]
    strays = [h for h, m in zip(headings, numbers) if m is None]
    assert strays == [], f"directions.md carries non-Direction chapters - they belong in {HISTORY.name}: {strays}"
    order = [int(m.group(1)) for m in numbers]
    assert len(order) >= 20, order
    assert order == list(range(1, len(order) + 1)), f"Directions out of order: {order}"


def test_the_history_holds_the_chapters_that_left():
    text = HISTORY.read_text(encoding="utf-8")
    for heading in ("## Round history", "## Verification Log", "## Implementation status"):
        assert heading in text, f"{HISTORY.name} lost {heading!r}"


def _sections():
    """`{number: section text}`, from the headings the order guard reads."""
    text = DIRECTIONS.read_text(encoding="utf-8")
    parts = re.split(r"^## Direction (\d+):", text, flags=re.M)
    return {int(n): body for n, body in zip(parts[1::2], parts[2::2])}


def test_no_section_grows_back_into_its_argument():
    long = {n: len(body.split()) for n, body in _sections().items() if len(body.split()) > SECTION_WORDS}
    assert long == {}, (
        f"Direction(s) over {SECTION_WORDS} words: {long} - keep the decision here and move the argument to a page of its own"
    )


def test_the_map_lists_every_direction_once():
    preamble = DIRECTIONS.read_text(encoding="utf-8").split("\n## ", 1)[0]
    listed = [int(n) for n in re.findall(r"^\|[^|]*\| (\d+) \|", preamble, re.M)]
    assert sorted(listed) == sorted(_sections()), f"the map lists {sorted(listed)}"


def test_the_arguments_that_left_are_still_kept():
    kept = {int(n) for n in re.findall(r"^## Direction (\d+):", ARGUMENTS.read_text(encoding="utf-8"), re.M)}
    assert kept == set(range(1, 22)), sorted(kept)
    assert ARGUMENTS.name in DIRECTIONS.read_text(encoding="utf-8").split("\n## ", 1)[0]
