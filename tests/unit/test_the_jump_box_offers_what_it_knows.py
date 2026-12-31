"""UX-223: the jump box as an index over what the page can already do.

Every answer is a place that exists elsewhere in the page: substring matching over a list the page
already holds, no fuzzy matching and no search index. `UX-4654`: an element's answer is the element
itself, so the actions listed under it (show, focus, blast, Perfetto) are its own card's controls.

* **the numbers beside an element are read, never recomputed**, and the slowest is first;
* **nothing is offered that the page cannot do.**
"""

import json
import os
import re
import shutil
import subprocess

import pytest

node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_PAYLOAD = {
    "total_duration_us": 100_000_000,
    "critical_path_detail": [
        {"element_uid": "openssl.bst", "duration_us": 672_000_000, "share_of_path": 0.186},
        {"element_uid": "zlib.bst", "duration_us": 12_000_000, "share_of_path": 0.02},
    ],
    "elements": {
        "element_durations": {"openssl.bst": 672_000_000, "zlib.bst": 12_000_000, "docs.bst": 900_000},
    },
    "headline": {
        "top_actions": [{"element_uid": "openssl.bst", "saving_us": 522_000_000}],
    },
}

_TARGETS = [
    {"kind": "element", "key": "openssl.bst", "text": "openssl.bst"},
    {"kind": "element", "key": "zlib.bst", "text": "zlib.bst"},
    {"kind": "element", "key": "docs.bst", "text": "docs.bst"},
    {"kind": "section", "key": "findings", "text": "Findings"},
    {"kind": "section", "key": "signals", "text": "Critical path"},
]


def _js(body):
    result = subprocess.run(
        [node, "--input-type=module", "-e", body], capture_output=True, text=True, cwd=REPO, timeout=60
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _palette(query):
    return _js(f'''
      const {{ paletteResults }} = await import("./bga/viewer/nav.js");
      console.log(JSON.stringify(paletteResults({json.dumps(_TARGETS)}, {json.dumps(query)}, {json.dumps(_PAYLOAD)})));
    ''')


@needs_node
class TestTheResultsAreGrouped:
    def test_an_element_query_yields_its_element(self):
        out = _palette("openssl")
        assert [e["key"] for e in out["elements"]] == ["openssl.bst"]

    def test_sections_are_their_own_group(self):
        out = _palette("path")
        assert [s["key"] for s in out["sections"]] == ["signals"]
        assert out["elements"] == []

    def test_an_empty_query_offers_nothing(self):
        out = _palette("")
        assert out == {
            "elements": [],
            "sections": [],
            "binaries": [],
            "found": {"elements": 0, "sections": 0, "binaries": 0},
        }

    def test_a_query_matching_nothing_offers_nothing(self):
        out = _palette("nothing-like-this")
        assert not any(out[group] for group in ("elements", "sections", "binaries")), out

    def test_a_cut_group_says_how_many_it_is_cut_from(self):
        """`UX-208`: six elements of nine are drawn, and nine are said."""
        many = [{"kind": "element", "key": f"lib{n}.bst", "text": f"lib{n}.bst"} for n in range(9)]
        out = _js(f'''
          const {{ paletteResults }} = await import("./bga/viewer/nav.js");
          console.log(JSON.stringify(paletteResults({json.dumps(many)}, "lib", {{}})));
        ''')
        assert (len(out["elements"]), out["found"]["elements"]) == (6, 9), out

    def test_the_slowest_element_is_first(self):
        """`docs.bst` is listed last and took least; `openssl.bst` took most."""
        assert [e["key"] for e in _palette(".bst")["elements"]] == ["openssl.bst", "zlib.bst", "docs.bst"]


@needs_node
class TestTheNumbersAreRead:
    def test_the_element_row_carries_its_published_numbers(self):
        out = _palette("openssl")
        facts = out["elements"][0]["facts"]
        assert facts["duration_us"] == 672_000_000
        assert facts["share_of_path"] == 0.186
        assert facts["saving_us"] == 522_000_000

    def test_they_are_the_payloads_and_not_derived(self):
        """The mutation this task names: compute the shown duration in
        the palette instead of reading it. This fixture separates the
        two - `total_duration_us` is 100 s while `openssl.bst` alone is
        672 s, so anything derived from the total cannot match."""
        out = _palette("openssl")
        assert out["elements"][0]["facts"]["duration_us"] == _PAYLOAD["critical_path_detail"][0]["duration_us"]
        assert out["elements"][0]["facts"]["duration_us"] != _PAYLOAD["total_duration_us"]

    def test_an_element_off_the_path_has_no_share_of_it(self):
        out = _palette("docs")
        facts = out["elements"][0]["facts"]
        assert facts["duration_us"] == 900_000
        assert facts["share_of_path"] is None, "zero would read as on the path"

    def test_an_element_with_nothing_published_has_no_facts(self):
        out = _js('''
          const { paletteFacts } = await import("./bga/viewer/nav.js");
          console.log(JSON.stringify(paletteFacts({}, "unknown.bst")));
        ''')
        assert out is None


@needs_node
class TestNothingIsOfferedThatThePageCannotDo:
    def test_every_answer_is_a_place_the_page_has(self):
        """`UX-194`: a row for a timeline or a server the run lacks was a dead affordance; now no row needs either."""
        kept = {(one["kind"], one["key"]) for one in _TARGETS}
        for query in ("openssl", "bst", "path", "s"):
            out = _palette(query)
            offered = [
                (one["kind"], one["key"]) for group in ("elements", "sections", "binaries") for one in out[group]
            ]
            assert offered and set(offered) <= kept, out


class TestTheAnchorIsNotSpeltTwice:
    def test_the_search_goes_to_the_anchor_views_draws(self):
        """`UX-216` made a link and its target one expression, and the search must not spell a second."""
        for name in ("nav.js", "app.js"):
            source = open(os.path.join(REPO, "bga/viewer", name), encoding="utf-8").read()
            code = "\n".join(line for line in source.splitlines() if not line.lstrip().startswith("//"))
            assert "function cssId" not in code and "function elementAnchor" not in code
            assert "`element-${" not in code and '"element-" +' not in code, name
        assert re.search(r'import \{[^}]*\belementAnchor\b[^}]*\} from "\./primitives\.js"', code)
        assert "joinHash(elementAnchor(target.key)" in code


class TestTheFlattenedExportHasNoDuplicateNames:
    """The failure this item hit: the export concatenates every module
    into one scope, so two modules exporting the same top-level name is
    a `SyntaxError` in the shipped page - UX-199's defect, by a new
    route. `paletteFacts` is named for its module for that reason.
    """

    def test_no_two_modules_export_the_same_top_level_name(self):
        import re

        import tools.bga_view as view

        seen = {}
        clashes = []
        for name in view._module_order():
            source = open(os.path.join(view.ASSET_DIR, name), encoding="utf-8").read()
            for match in re.finditer(r"^export\s+(?:async\s+)?(?:function|const|let|class)\s+(\w+)", source, re.M):
                symbol = match.group(1)
                if symbol in seen:
                    clashes.append(f"{symbol}: {seen[symbol]} and {name}")
                seen[symbol] = name
        assert clashes == [], (
            "the export flattens every module into one scope, so these "
            f"would be a SyntaxError in the shipped page: {clashes}"
        )
