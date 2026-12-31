"""UX-4602: `layout_under_load.py [REV]`: ms saved, by REV's layout probe (origin/main) and by this tree's, idle and with 17 ms
added to the first 25 timed reflows, on the page as shipped and on one without `content-visibility`."""

import ast
import pathlib
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[4]))
from tests import pages
from tests.browser import Browser, find_chrome

TEST = "tests/unit/test_the_browser_is_the_library.py"
LOAD = """(() => { const now = performance.now.bind(performance); let n = 0;
  performance.now = () => { n++; if (n % 2 === 0 && n <= 50) { const end = now() + 17; while (now() < end); } return now(); };
})();"""


def probe(source):
    """The script the layout test hands to the page."""
    name = "test_the_layout_cost_stops_tracking_the_document"
    test = next(n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef) and n.name == name)
    look = next(n.value for n in test.body if isinstance(n, ast.Assign) and n.targets[0].id == "look")
    return eval(compile(ast.Expression(look), TEST, "eval"), {"pages": pages})


def main():
    rev = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
    before = subprocess.run(["git", "show", f"{rev}:{TEST}"], capture_output=True, text=True, check=True).stdout
    probes = {rev: probe(before), "this tree": probe((pages.REPO / TEST).read_text())}
    with tempfile.TemporaryDirectory() as held, Browser(find_chrome()) as browser:
        shipped = pages.export_uri(pages.FIXTURES["macro_micro"], pathlib.Path(held))
        bare = pathlib.Path(held) / "bare.html"
        text = pathlib.Path(shipped.removeprefix("file://")).read_text()
        bare.write_text(re.sub(r"content-visibility:\s*auto", "content-visibility: visible", text))
        for page, uri in (("shipped", shipped), ("removed", bare.as_uri())):
            for name, look in probes.items():
                for load in ("idle", "load"):
                    look_now = look.replace("(() => {", "(() => {" + (LOAD if load == "load" else ""), 1)
                    seen = browser.measure(uri, look_now, 1440, 900)
                    print(f"{page} {load} {name}: {seen['off']:.1f} - {seen['on']:.1f} = {seen['off'] - seen['on']:.1f}")


if __name__ == "__main__":
    main()
