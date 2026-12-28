"""UX-2925, UX-2927: a table is not held to a sentence's width, and an anchor clears the header whatever its height."""

import json

import pytest

from bga import schemas
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
pytestmark = [pytest.mark.skipif(chrome is None, reason=NO_BROWSER), pytest.mark.medium]

#: Styleguide §3i.
HEADER_BUDGET_PX = 72

_HEADER = """
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const header = document.querySelector("body > header");
  const read = async () => {
    window.scrollTo(0, 1500);
    location.hash = "";
    await wait(100);
    const link = document.querySelector('#decision li a[href^="#"]');
    link.click();
    await wait(1200);
    const at = decodeURIComponent(link.getAttribute("href").slice(1));
    const title = document.getElementById(at).querySelector("h2, h3, h4");
    return { header: Math.round(header.getBoundingClientRect().height),
             bottom: header.getBoundingClientRect().bottom, title: title.getBoundingClientRect().top,
             text: header.innerText };
  };
  const reader = header.querySelector("select");
  const out = { anyone: await read() };
  reader.value = [...reader.options].map((o) => o.value).filter(Boolean).pop();
  reader.dispatchEvent(new Event("change"));
  await wait(200);
  out.picked = await read();
  out.question = reader.title;
  return out;
})()
"""

_GROWN = """
(async () => {
  const header = document.querySelector("body > header");
  header.append(Object.assign(header.firstElementChild.cloneNode(false), { id: "", style: "display: block; flex: 0 0 100%; height: 60px" }));
  await new Promise((done) => setTimeout(done, 300));
  return [header.getBoundingClientRect().height, parseFloat(getComputedStyle(document.body).getPropertyValue("--head"))];
})()
"""

_TABLE = """
(async () => {
  document.getElementById(__SECTION__).querySelector("table").scrollIntoView();
  location.hash = __SECTION__;
  await new Promise((done) => setTimeout(done, 800));
  const table = [...document.querySelectorAll(`#${__SECTION__} dd table`)]
    .find((t) => [...t.querySelectorAll(":scope > thead th")].some((h) => h.textContent.trim() === __HEAD__));
  const box = table.closest(".map-table") ?? table.parentElement;
  const head = [...table.querySelectorAll(":scope > thead th")].find((h) => h.textContent.trim() === __HEAD__);
  const dd = table.closest("dd").getBoundingClientRect();
  const section = document.getElementById(__SECTION__).getBoundingClientRect();
  return { head: head.getBoundingClientRect().right, box: box.getBoundingClientRect().right,
           spare: section.right - dd.right, width: head.getBoundingClientRect().width };
})()
"""


@pytest.fixture(scope="module")
def browser():
    with Browser(chrome) as opened:
        yield opened


@pytest.fixture(scope="module")
def dated(tmp_path_factory):
    """`macro_micro`: it records a start and serves more than one reader."""
    return pages.export_uri(pages.FIXTURES["macro_micro"], tmp_path_factory.mktemp("layout"))


def test_the_phone_header_keeps_its_budget_and_a_link_lands_clear_of_it(browser, dated):
    out = browser.measure(dated, _HEADER, width=390, height=844, coarse=True)
    for state in ("anyone", "picked"):
        assert "UTC" in out[state]["text"], (state, out)
        assert out[state]["header"] <= HEADER_BUDGET_PX, (state, out)
        assert out[state]["title"] >= out[state]["bottom"], (state, out)
    assert out["question"].endswith("?"), out


@pytest.mark.parametrize("width", [390, 1440])
def test_the_offset_is_the_headers_own_height(browser, dated, width):
    height, offset = browser.measure(dated, _GROWN, width=width)
    assert height > 90 and 0 <= offset - height < 1, (height, offset)


@pytest.mark.parametrize(("section", "head"), [("resource_blast", "Blast count"), ("bottleneck", "Members")])
def test_the_answers_column_is_inside_its_box(browser, tmp_path, section, head):
    page = pages.shared_resource_uri(tmp_path)
    script = _TABLE.replace("__SECTION__", json.dumps(section)).replace("__HEAD__", json.dumps(head))
    out = browser.measure(page, script)
    assert out["head"] <= out["box"] + 1, out
    assert out["spare"] < 40, f"the table's cell leaves {out['spare']:.0f}px of its section free: {out}"
    assert out["width"] > 60, out


def test_the_answers_column_comes_before_the_ones_that_explain_it():
    rows = schemas.schema(schemas.ANALYZE)["properties"]["resource_blast"]["properties"]["rows"]
    keys = [c if isinstance(c, str) else c["key"] for c in rows["bga:columns"]]
    assert keys[:3] == ["identity", "blast_count", "measured_us"], keys


def test_a_name_in_a_nested_table_breaks_between_words(browser, dated):
    wrap = """(() => { const t = document.querySelector(".pairs dd table");
      return t && getComputedStyle(t).overflowWrap; })()"""
    assert browser.measure(dated, wrap) == "break-word"
