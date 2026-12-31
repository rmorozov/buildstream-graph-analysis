"""`UX-4651`, `UX-4654`: a saved report opens its JSON however it is packed, and a command the browser will not copy is shown to copy by hand (styleguide §4c)."""

import json
import shutil

import pytest

import tools.bga_view as view
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

pytestmark = pytest.mark.skipif(not find_chrome(), reason=NO_BROWSER)

_READ = """(async () => {
  const wait = (ms) => new Promise((go) => setTimeout(go, ms)), out = { packed: Boolean(document.getElementById("bga-report-gz")) };
  let blob = null;
  URL.createObjectURL = (one) => { blob = one; return "#"; };
  HTMLAnchorElement.prototype.click = () => {};
  document.querySelector('[data-role="see-json"]').click();
  out.schema = JSON.parse(await blob?.text() ?? "{}").schema;
  document.querySelector("#chapter-elements button.chapter-open")?.click();
  for (let i = 0; i < 100 && !document.querySelector("#elements tbody tr a"); i += 1) await wait(50);
  document.querySelector("#elements tbody tr a").dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
  for (let i = 0; i < 100 && !document.querySelector(".copy-text[data-copy]"); i += 1) await wait(50);
  const button = document.querySelector(".copy-text[data-copy]"), say = (writer) => Object.defineProperty(navigator, "clipboard", { value: writer, configurable: true });
  out.copies = button.dataset.copy;
  const press = async (writer) => { say(writer); getSelection().removeAllRanges(); button.click(); await wait(100);
    return [button.textContent, String(getSelection()).trim(), document.querySelectorAll(".copy-by-hand").length]; };
  out.wrote = await press({ writeText: async () => {} });
  out.none = await press(undefined);
  out.refused = await press({ writeText: () => Promise.reject(new Error("no")) });
  return out;
})()"""


@pytest.mark.parametrize("least", [0, 1 << 30], ids=["packed", "plain"])
def test_a_saved_report_hands_over_what_it_holds(tmp_path, monkeypatch, least):
    monkeypatch.setattr(view, "DATA_COMPACT_MIN_B", least)
    shutil.copytree(pages.REPO / "tests/fixtures/macro_micro", tmp_path / "at")
    view.export(str(tmp_path / "at/run"), str(tmp_path / "page.html"))
    with Browser(find_chrome()) as page:
        got = page.measure((tmp_path / "page.html").as_uri(), _READ, width=1440, height=900)
    assert got["packed"] == (least == 0) and got["schema"] == "analyze/v7", json.dumps(got)
    assert got["wrote"] == ["Copied", "", 0]
    assert got["none"] == got["refused"] == ["Copy the text", got["copies"], 1]
