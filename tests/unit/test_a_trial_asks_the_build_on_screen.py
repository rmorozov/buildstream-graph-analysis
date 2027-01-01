"""`UX-4653`: with an earlier build on screen, a trial answers for that build, not for the one the server was started on (styleguide §4d).

`whatif.json` and `blast.json` read `run_root` whatever `?run=` said, and the page did not send it.
"""

import threading
import urllib.request

import pytest

from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.unit.test_the_page_moves_between_runs import _project
from tools import bga_view as view

EARLIER = "20260101T000000Z"
_PRESS = """(async () => {
  const asked = [], real = window.fetch;
  window.fetch = (url, ...rest) => { asked.push(String(url)); return real(url, ...rest); };
  const wait = async (find) => { for (let i = 0; i < 100 && !find(); i += 1) await new Promise((go) => setTimeout(go, 50)); return find(); };
  const form = await wait(() => document.querySelector('[data-role="blast-form"]'));
  form.querySelector("input").value = "app.bst";
  form.requestSubmit?.() ?? form.querySelector("button")?.click();
  await wait(() => asked.length);
  return asked;
})()"""

#: `UX-4664`: a recipe's trial goes the same way; the server's answer here is no `whatif`, so only the question is read.
_TRY = """(async () => {
  const asked = [], real = window.fetch;
  window.fetch = (url, ...rest) => { asked.push(String(url)); return real(url, ...rest); };
  const wait = async (find) => { for (let i = 0; i < 100 && !find(); i += 1) await new Promise((go) => setTimeout(go, 50)); return find(); };
  (await wait(() => document.querySelector('#recipe [aria-label^="Try without"]'))).click();
  await wait(() => asked.length);
  return asked;
})()"""


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    run = _project(tmp_path_factory.mktemp("trial"), 2)
    asked = []
    keep = view.whatif_answer, view.blast_answer
    view.whatif_answer = lambda root, *rest: asked.append(root) or {"root": root}
    view.blast_answer = lambda root, *rest: asked.append(root) or {"root": root}
    httpd, url = view.serve(str(run), port=0, documents=dict(view.payloads(str(run))))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield url.rstrip("/"), asked
    httpd.shutdown()
    view.whatif_answer, view.blast_answer = keep


@pytest.mark.parametrize("path", ["whatif.json?elements=app.bst", "blast.json?target=app.bst"])
def test_the_server_answers_for_the_run_that_was_named(served, path):
    url, asked = served
    for query, stamp in (("", "20260102"), (f"&run={EARLIER}", "20260101"), ("&run=nothing", "20260102")):
        urllib.request.urlopen(f"{url}/{path}{query}").read()
        assert f"/{stamp}T" in asked[-1], (query, asked[-1])


@pytest.mark.skipif(not find_chrome(), reason=NO_BROWSER)
def test_the_page_names_the_run_it_shows(served):
    url, _ = served
    with Browser(find_chrome()) as browser:
        asked = [one for one in browser.measure(f"{url}/?run={EARLIER}", _PRESS, 1440, 900) if "blast.json" in one]
        assert asked and all(f"&run={EARLIER}" in one for one in asked), asked
        asked = [one for one in browser.measure(f"{url}/", _PRESS, 1440, 900) if "blast.json" in one]
        assert asked and not any("run=" in one for one in asked), asked


@pytest.mark.skipif(not find_chrome(), reason=NO_BROWSER)
def test_a_recipes_trial_names_the_run_it_shows(served):
    url, _ = served
    with Browser(find_chrome()) as browser:
        for query, named in ((f"?run={EARLIER}", True), ("", False)):
            asked = [one for one in browser.measure(f"{url}/{query}#recipe-app-bst", _TRY) if "whatif.json" in one]
            assert asked and all((f"&run={EARLIER}" in one) == named for one in asked), asked
