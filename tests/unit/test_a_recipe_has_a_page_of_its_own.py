"""`UX-4665`: a built element has a page of its own inside the report, where a trial is asked of bga and shown as bga answered.

Its lists and bars are the shapes every part is drawn in (styleguide §3v). The build is `UX-1357`'s toy run with its programs read (`test_a_trial_is_bgas_own_answer`).
"""

import copy
import pathlib
import threading

import pytest

from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.unit.test_a_trial_is_bgas_own_answer import write_programs
from tests.unit.test_an_edge_what_if_prunes_the_closure_it_alone_pulled import _write_run
from tools import bga_view as view

pytestmark = pytest.mark.skipif(not find_chrome(), reason=NO_BROWSER)

#: The limits of the target page (`split.md`): height at 1,440 px, words, controls, nodes.
LIMITS = {"tall": 2500, "words": 1500, "controls": 150, "nodes": 1500}

_WAIT = """const wait = async (find) => { for (let i = 0; i < 200 && !find(); i += 1) await new Promise((go) => setTimeout(go, 25)); return find(); };
  const booted = () => wait(() => document.documentElement.dataset.bgaBooted);
  const page = () => document.getElementById("recipe"), named = () => page().querySelector("h2")?.textContent;
  const said = () => page().querySelector('[data-role="trial-answer"]');
  const answered = () => wait(() => !["none", "asking"].includes(said().dataset.source));"""

_SIZE = f"""(async () => {{ {_WAIT} await booted();
  const all = page().querySelectorAll("*"), seen = [...all].filter((one) => one.checkVisibility());
  return {{ name: named(), report: document.getElementById("report").checkVisibility(), tall: document.documentElement.scrollHeight, words: page().innerText.split(/\\s+/).length,
    controls: seen.filter((one) => one.matches("a, button, input, select, summary")).length, nodes: all.length,
    wide: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    astray: seen.filter((one) => one.matches(".map-dot, .track > span") && (one.getBoundingClientRect().left < -1 || one.getBoundingClientRect().right > innerWidth + 1)).length,
    unnamed: seen.filter((one) => one.matches("input, select") && !(one.id && one.name)).length, head: page().querySelector(".diagnosis").textContent,
    sliders: page().querySelectorAll('input[type="range"]').length, crosses: page().querySelectorAll('[aria-label^="Try without"]').length,
    command: page().querySelector(".next-command")?.textContent ?? null, map: page().querySelector(".recipe-map").getAttribute("aria-label"),
    dots: page().querySelectorAll(".map-dot").length }}; }})()"""

_SLIDE = f"""(async () => {{ {_WAIT} await booted();
  const asked = [], real = window.fetch;
  window.fetch = (url, ...rest) => {{ asked.push(String(url)); return real(url, ...rest); }};
  const slider = page().querySelector('[data-kind="lto"] input');
  for (const at of ["80", "40", "10"]) {{ slider.value = at; slider.dispatchEvent(new Event("input", {{ bubbles: true }})); }}
  const dragged = asked.length, left = slider.getAttribute("aria-valuetext");
  slider.dispatchEvent(new Event("change", {{ bubbles: true }}));
  await answered();
  const read = () => [...page().querySelectorAll(".trial-length")].map((one) => one.textContent);
  const out = {{ dragged, left, asked: [...asked], said: said().textContent, lengths: read(), convention: page().querySelector(".recipe-trial").textContent }};
  [...page().querySelectorAll("button")].find((one) => one.textContent === "Start again").click();
  out.again = {{ asked: asked.length, source: said().dataset.source, lengths: read(), slider: slider.value }};
  return out; }})()"""

_WALK = f"""(async () => {{ {_WAIT} await booted();
  const open = document.querySelector('#report a[aria-label="Open its page: h1.bst"]');
  open.click();
  await wait(() => page() && !page().hidden && named() === "h1.bst" && page().querySelector(".recipe-map"));
  const out = {{ opened: location.hash.split("~")[0], title: document.title, focus: document.activeElement.textContent, top: scrollY }};
  const dot = page().querySelector('.map-dot[data-uid="app.bst"]').getBoundingClientRect();
  page().querySelector(".recipe-map").dispatchEvent(new MouseEvent("click", {{ bubbles: true, clientX: dot.x + 9, clientY: dot.y + 3 }}));
  await wait(() => named() === "app.bst" && page().querySelector(".recipe-map"));
  out.pressed = named();
  const list = page().querySelector('[data-fold="recipe-list"]');
  list.open = true;
  await wait(() => list.querySelector("li a"));
  out.listed = list.querySelectorAll("li a").length;
  const box = page().querySelector('input[type="search"]');
  box.value = "H2"; box.dispatchEvent(new Event("input"));
  out.offered = [...page().querySelectorAll("datalist option")].map((one) => one.value);
  box.dispatchEvent(new KeyboardEvent("keydown", {{ key: "Enter" }}));
  await wait(() => named() === "h2.bst" && page().querySelector(".recipe-map"));
  out.chosen = named();
  for (let i = 0; i < 3; i += 1) {{ history.back(); await new Promise((go) => setTimeout(go, 250)); }}
  out.back = {{ report: document.getElementById("report").checkVisibility(), recipe: page().checkVisibility(), title: document.title, card: open.checkVisibility() }};
  return out; }})()"""

_GONE = f"""(async () => {{ {_WAIT} await booted();
  const out = {{ said: page().textContent, report: document.getElementById("report").checkVisibility() }};
  page().querySelector("a").click();
  await wait(() => document.getElementById("report").checkVisibility());
  out.after = [document.getElementById("report").checkVisibility(), page().checkVisibility(), location.hash];
  return out; }})()"""


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    run = _write_run(tmp_path_factory.mktemp("recipe"))
    write_programs(run)
    return run


@pytest.fixture(scope="module")
def served(build):
    httpd, url = view.serve(str(build), port=0, documents=dict(view.payloads(str(build))))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield url.rstrip("/")
    httpd.shutdown()


@pytest.fixture(scope="module")
def saved(build, tmp_path_factory):
    path = tmp_path_factory.mktemp("saved") / "report.html"
    view.export(str(build), str(path))
    return pathlib.Path(path).as_uri()


@pytest.mark.parametrize("width", [1440, 390])
def test_the_page_stands_in_the_reports_place_and_inside_its_limits(served, width):
    with Browser(find_chrome()) as browser:
        state = browser.measure(f"{served}/#recipe-h1-bst", _SIZE, width, 900)
    assert state["name"] == "h1.bst" and not state["report"]
    over = {
        name: state[name] for name, most in LIMITS.items() if state[name] > most and (name != "tall" or width == 1440)
    }
    assert not over and state["wide"] <= 0 and state["astray"] == 0 and state["unnamed"] == 0, state
    assert state["head"].startswith("Most of its CPU went to link-time optimization: 75%, against ")
    assert (state["sliders"], state["dots"]) == (2, 4) and state["map"].endswith("up to 40.0 s, and up to 75%")


def test_a_saved_page_has_it_with_the_command_and_no_trial(saved):
    with Browser(find_chrome()) as browser:
        state = browser.measure(f"{saved}#recipe-app-bst", _SIZE)
    assert state["name"] == "app.bst" and (state["sliders"], state["crosses"]) == (0, 0)
    assert state["command"] == "bga whatif RUN --element app.bst --left compile=0"


def test_a_trial_is_asked_on_release_and_shown_as_it_was_answered(served, monkeypatch):
    """The answer is one no page could work out from what it holds, so a slider scaled here would not show it."""
    real = view.whatif_answer

    def doctored(*asked):
        answer = copy.deepcopy(real(*asked))
        answer["left"]["projected"].update(
            baseline_makespan_us=50_000_000, makespan_after_us=17_000_000, saving_us=33_000_000
        )
        answer["left"]["projected"]["elements"][0]["after_us"] = 7_700_000
        return answer | {"convention": "as this server says"}

    monkeypatch.setattr(view, "whatif_answer", doctored)
    with Browser(find_chrome()) as browser:
        state = browser.measure(f"{served}/#recipe-h1-bst", _SLIDE)
    assert state["dragged"] == 0 and state["left"] == "10% left"
    assert state["asked"] == ["whatif.json?elements=h1.bst&left=lto%3D0.1"]
    assert state["lengths"] == ["10.0 s \u2192 7.7 s", "50.0 s \u2192 17.0 s"]
    assert state["said"].startswith("It saves 33.0 s of the build.") and "as this server says" in state["convention"]
    assert state["again"] == {"asked": 1, "source": "none", "lengths": ["10.0 s", "41.0 s"], "slider": "100"}


def test_every_way_in_and_the_way_back(served):
    with Browser(find_chrome()) as browser:
        state = browser.measure(f"{served}/#element-h1-bst", _WALK)
    assert (state["opened"], state["focus"], state["top"]) == ("#recipe-h1-bst", "h1.bst", 0)
    assert state["title"].startswith("h1.bst ")
    assert (state["pressed"], state["listed"], state["offered"], state["chosen"]) == (
        "app.bst",
        8,
        ["h2.bst"],
        "h2.bst",
    )
    assert state["back"]["report"] and state["back"]["card"] and not state["back"]["recipe"]
    assert not state["back"]["title"].startswith("h1.bst")


def test_one_that_was_not_built_says_so_and_leads_back(tmp_path):
    from tests.unit.test_the_page_moves_between_runs import _project

    run = _project(tmp_path, 1)
    documents = dict(view.payloads(str(run)))
    httpd, url = view.serve(str(run), port=0, documents=documents)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    built = view.later_payloads(str(run))["recipes.json"](None)["recipes"]
    uid = next(one for one in documents["report.json"]["elements"]["blast_radius"] if one not in built)
    try:
        with Browser(find_chrome()) as browser:
            state = browser.measure(f"{url.rstrip('/')}/#recipe-{uid.replace('.', '-').replace('/', '-')}", _GONE)
    finally:
        httpd.shutdown()
    assert "It was not built in this run" in state["said"] and not state["report"]
    assert state["after"][:2] == [True, False] and state["after"][2].startswith("#element-")
