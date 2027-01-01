"""`UX-4659`, `UX-4660`, `UX-4663`, `UX-4665`: a figure measured on a part of the work stands beside that part alone, and says what part it is."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

_DRAW = r"""
const { installDocument } = await import(process.env.BGA_REPO + "/tests/dom_shim.mjs");
installDocument();
const { partMachine } = await import(process.env.BGA_REPO + "/bga/viewer/part_machine.js");
const { partTime, partElements } = await import(process.env.BGA_REPO + "/tests/viewer.mjs");
const { mostlyRead, recipeSentences } = await import(process.env.BGA_REPO + "/bga/viewer/recipe.js");
const many = await import(process.env.BGA_REPO + "/bga/viewer/many_page.js");
const { payload, id, make, value } = JSON.parse(process.env.BGA_ASK);
if (make === "map") console.log(JSON.stringify(value.map((one) => mostlyRead(one) ?? null)));
else if (make === "recipe") console.log(JSON.stringify({ text: recipeSentences({ names: {}, usual: {} }, {}, value).join(" ") }));
else {
  const row = make ? many[make](value) : [partMachine, partTime, partElements].flatMap((part) => part.draw({ payload, run: {}, schemas: {}, ask: () => null })).find((one) => one?.id === id);
  const fold = row.querySelector("details");
  fold.open = true;
  fold.dispatchEvent({ type: "toggle" });
  console.log(JSON.stringify({ text: row.textContent, bars: row.querySelectorAll(".track").map((bar) => bar.children.map((one) => ["--from", "--w"].map((edge) => Number(one.style.getPropertyValue(edge) || 0).toFixed(1)))) }));
}
"""


def _drawn(**asked):
    env = dict(os.environ, BGA_REPO=str(REPO), BGA_ASK=json.dumps(asked))
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _DRAW], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _joined(uid, cpu, ran, waited, of, without):
    return {
        "element": uid,
        "cpu_us": cpu * 10**6,
        "runq_cpu_us": ran if ran is None else ran * 10**6,
        "runq_us": waited if waited is None else waited * 10**6,
        "runq_measured": of,
        "runq_unmeasured": without,
    }


pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def test_a_wait_for_a_core_stands_beside_the_cpu_of_the_same_processes():
    rows = [
        _joined("some.bst", 100, 1, 9, 2, 38),
        _joined("all.bst", 5, 5, 3, 4, 0),
        _joined("none.bst", 7, None, None, 0, 6),
    ]
    drawn = _drawn(payload={"element_join": rows}, id="cores-asked")
    text = drawn["text"]
    assert drawn["bars"] == [[["0.0", "0.1"], ["0.1", "0.9"]], [["0.0", "0.5"], ["0.5", "0.3"]]], drawn
    assert "1.0 s9.0 s" in text and "1m 40s" not in text and "100" not in text, text
    assert "read for 2 of 40 processes" in text and text.count("read for") == 1, text
    assert "The wait of 1 element was not read." in text, text
    assert "was not read" not in _drawn(payload={"element_join": rows[1:2]}, id="cores-asked")["text"]


def test_memory_says_how_many_elements_it_was_read_from():
    evidence = {
        "envelope_bytes": 2**30,
        "host_memory_bytes": 2**33,
        "builders": 4,
        "fits": True,
        "share_of_host": 0.125,
    }
    finding = {"id": "memory-envelope", "evidence": {**evidence, "elements_measured": 3}}
    assert (
        "Read from the 3 elements whose memory was measured."
        in _drawn(payload={"findings": [finding]}, id="peak_memory")["text"]
    )


@pytest.mark.parametrize(("without", "who"), [(6, "2 of its 8 processes waited"), (0, "Its programs waited")])
def test_a_recipe_says_whose_wait_it_is(without, who):
    said = _drawn(make="recipe", value={"rows": [], "queue": {"ran": 1, "waited": 9_000_000, "of": 2, "not": without}})
    assert f"{who} 9.0 s in all for a free core." in said["text"], said


def test_the_map_holds_no_wait_read_from_the_smaller_part():
    rows = [_joined("a", 1, 1, 2, 5, 5), _joined("b", 1, 1, 2, 4, 5), _joined("c", 1, None, None, 0, 0), None]
    assert _drawn(make="map", value=rows) == [2_000_000, None, None, None]


def test_the_page_for_all_builds_says_how_many_a_figure_is_from():
    cache = {"builds": 7, "newest": 0.9, "lowest": 0.5, "highest": 0.9, "judged": True, "worse": []}
    release = {"release": "R1", "finished": 30, "read": 20, "duration_us": 10**9, "longest_us": 2 * 10**9}
    trend = {
        "kinds": [{"kind": "night", "builds": 9, "cache": cache}],
        "releases": [
            {
                "kind": "night",
                "host_class": "fast",
                "changes": [],
                "releases": [release, {**release, "release": "R2", "read": 30}],
            }
        ],
    }
    text = _drawn(make="manyTrend", value=trend)["text"]
    assert (
        text.count("with a reading") == 1 and "the newest 20 of 30 builds" in text and text.count("the newest") == 1
    ), text
    trend["kinds"][0]["builds"] = 7
    assert "with a reading" not in _drawn(make="manyTrend", value=trend)["text"]


@pytest.mark.parametrize("builders", [None, 7])
def test_a_search_that_stopped_is_not_a_number_that_does_not_exist(builders):
    rate = {"arrivals_per_day": 400, "builders": builders, "rows": []}
    fleet = {"target_wait_us": 300_000_000, "needs_runs": 10, "most_machines": 500}
    text = _drawn(make="manyFleet", value={"fleet": {**fleet, "machines": [{"host_class": "fast", "rates": [rate]}]}})[
        "text"
    ]
    assert text.count("more than 500") == (0 if builders else 2) and "no number" not in text, text


@pytest.mark.parametrize(("count", "said"), [(3, ", and 2 more."), (5, ", and at least 4 more.")])
def test_a_list_that_is_full_may_have_more(count, said):
    rows = [{"element_uid": f"{n}.bst", "duration_us": 10**7 - n} for n in range(count)]
    assert said in _drawn(payload={"latent_heavies": rows}, id="latent_heavies")["text"]


@pytest.mark.parametrize(
    ("read", "said"),
    [
        (None, "This run does not say."),
        ({"rows": [], "unreadable": {"a.bst": "no ref"}}, "No source that was read is taken by two elements."),
        ({"rows": []}, "No source is taken by two elements."),
    ],
)
def test_a_source_nobody_read_is_not_one_nobody_shares(read, said):
    assert said in _drawn(payload={"resource_blast": read} if read else {}, id="resource_blast")["text"]


def test_moves_too_small_to_rank_are_not_none_at_all():
    text = _drawn(make="manyMoves", value={"moves": []})["text"]
    assert "would spare enough rebuilds to matter" in text, text


def test_a_cause_nobody_timed_is_not_one_that_cost_nothing():
    causes = [
        {"name": "a.bst", "commits": 2, "rekeyed_builds": 9, "build_us": 36 * 10**8},
        {"name": "b.bst", "commits": 1, "rekeyed_builds": 4, "build_us": None},
    ]
    commits = {"replayed": 5, "keying": 3, "rekeying_half": 1, "rekeyed_builds": 13}
    text = _drawn(
        make="manyYear",
        value={"commits": commits, "build_us": 36 * 10**8, "priced_elements": 1, "priced_share": 0.7, "causes": causes},
    )["text"]
    assert text.count("not known") == 1, text
    year = {"build_us": None, "not_priced": "no run", "causes": []}
    for unread, said in ((0, False), (2, True)):
        text = _drawn(make="manyYear", value={**year, "commits": {**commits, "not_judged": unread}})["text"]
        assert ("2 more changes could not be judged." in text) is said, text
    move = {
        "move": "cutoff",
        "name": "a.bst",
        "does": "",
        "evidence": "seen",
        "builds": 9,
        "build_us": 36 * 10**8,
        "share": 1,
    }
    ranked = {"moves": [move], "moves_found": 1, "before": move, "after": move}
    known = "Only elements whose length is known are in it."
    assert known in _drawn(make="manyMoves", value={**ranked, "ranked_by": "build_us"})["text"]
    assert known not in _drawn(make="manyMoves", value={**ranked, "ranked_by": "builds"})["text"]
