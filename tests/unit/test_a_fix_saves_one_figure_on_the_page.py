"""`UX-4670`: what a fix of an element saves is one figure on the first screen, its card and its own page (styleguide §3o).

Where the builders set the wall, a fix is a replay at them; the critical path's saving is another question.
"""

import json
import os
import pathlib
import shutil
import subprocess

import pytest

import tools.bga_view as view
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.fixtures import topologies
from tests.unit.test_a_capacity_bound_run_is_priced_at_its_builders import _full_slots
from tests.unit.test_a_trial_is_bgas_own_answer import write_programs

REPO = pathlib.Path(__file__).resolve().parents[2]

_SAID = """(async () => {
  const wait = async (find) => { for (let i = 0; i < 200 && !find(); i += 1) await new Promise((go) => setTimeout(go, 25)); return find(); };
  await wait(() => document.documentElement.dataset.bgaBooted);
  const payload = JSON.parse(document.getElementById("bga-report").textContent), out = {}, titles = [];
  for (const one of ["big.bst", "chain1.bst", "crowd0.bst"]) {
    location.hash = "element-" + one.replace(".", "-");
    const card = await wait(() => document.getElementById("element-" + one.replace(".", "-"))?.querySelector('[data-role="verdict"]'));
    const said = card?.textContent;
    const saves = () => document.getElementById("element-" + one.replace(".", "-")).querySelector('dd[data-field="realizable_saving_us"]');
    if (one === "chain1.bst") titles.push((await wait(saves))?.previousElementSibling.textContent);
    location.hash = "recipe-" + one.replace(".", "-");
    await wait(() => document.querySelector("#recipe h2")?.textContent === one && document.querySelector("#recipe .diagnosis"));
    out[one] = [said, document.querySelector("#recipe .diagnosis")?.textContent];
  }
  const head = payload.analyze?.headline ?? payload.headline;
  return { out, titles, diagnosis: head.diagnosis, first: head.top_actions, screen: document.querySelector(".decision-fix")?.textContent };
})()"""


@pytest.mark.skipif(not find_chrome(), reason=NO_BROWSER)
def test_where_slots_set_the_wall_the_card_and_the_recipe_say_the_first_screens_figure(tmp_path):
    """`big.bst` is off the path and the first fix: its page said that making it faster saves nothing now."""
    run, page = topologies.write_run_dir(tmp_path, _full_slots()), tmp_path / "report.html"
    write_programs(run, {uid: {"cc1": 9} for uid in ("big.bst", "chain1.bst", "crowd0.bst")})
    view.export(str(run), str(page))
    with Browser(find_chrome()) as browser:
        got = browser.measure(page.as_uri(), _SAID)
    assert got["diagnosis"] == "capacity_bound", got
    first = {one["element_uid"]: one["replayed_delta_us"] for one in got["first"] if "element_uid" in one}
    assert first == {"big.bst": 9_000_000, "chain1.bst": 2_000_000}
    assert "big.bsttook 18.0 s, replayed, not measured\u22129.0 s" in got["screen"]
    assert got["titles"] == ["Fixing it shortens the path by"], got["titles"]
    for uid, said in got["out"].items():
        figure = f"it saves up to {first[uid] / 1e6:.1f} s." if uid in first else "was not priced: bga whatif"
        assert all(figure in one and "saves nothing now" not in one for one in said), (uid, said)


_SENTENCES = r"""
const { elementStandsOut, savingSentence } = await import(`${process.env.BGA_REPO}/tests/viewer.mjs`);
const said = (diagnosis, held, built) => savingSentence({ headline: { diagnosis } }, "a.bst", (field) => held[field], built);
const row = (diagnosis, actions) => elementStandsOut({ headline: { diagnosis, top_actions: actions },
  critical_path_detail: [{ element_uid: "a.bst", duration_us: 9e6, realizable_saving_us: 5e6 }] }).get("a.bst") ?? null;
process.stdout.write(JSON.stringify([
  row("chain_bound", []),
  row("capacity_bound", []),
  row("capacity_bound", [{ element_uid: "a.bst", replayed_delta_us: 3e6 }]),
  said("chain_bound", { realizable_saving_us: 5e6 }),
  said("chain_bound", { observed_critical: false }),
  said("chain_bound", { observed_critical: true }),
  said("capacity_bound", { realizable_saving_us: 5e6 }),
  said("capacity_bound", { observed_critical: false }),
  said("capacity_bound", { replayed_delta_us: 3e6, realizable_saving_us: 5e6 }),
  said("capacity_bound", {}, false),
]));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_paths_saving_is_the_builds_only_where_the_path_sets_its_length():
    env = dict(os.environ, BGA_REPO=str(REPO), BGA_DOM_SHIM=str(REPO / "tests/dom_shim.mjs"))
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _SENTENCES], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr
    unpriced = "What a fix of it saves was not priced: bga whatif RUN --element a.bst replays one."
    assert json.loads(done.stdout) == [
        "Saves up to 5.0 s",
        None,
        "Saves up to 3.0 s",
        "Made faster, it saves up to 5.0 s.",
        "It is off the critical path, so making it faster saves nothing now.",
        None,
        unpriced,
        unpriced,
        "Made faster, it saves up to 3.0 s.",
        None,
    ]
