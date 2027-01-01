"""Where a name of the page is declared, for a test that reads the viewer's source (`UX-4650`)."""

import functools
import pathlib
import re

VIEWER = pathlib.Path(__file__).resolve().parents[1] / "bga" / "viewer"


@functools.cache
def _homes() -> dict:
    homes = {}
    for path in sorted(VIEWER.glob("*.js")):
        for name in re.findall(
            r"^(?:export )?(?:async )?(?:function\*?|const|let|class) (\w+)", path.read_text(encoding="utf-8"), re.M
        ):
            homes.setdefault(name, path)
    return homes


def home(name: str) -> pathlib.Path:
    """The one viewer module that declares `name`; a moved function moves with it."""
    return _homes()[name]


def source(*names: str) -> str:
    """The text of the modules that declare `names`, each once, in the order asked."""
    return "\n".join(path.read_text(encoding="utf-8") for path in dict.fromkeys(home(name) for name in names))
