"""UX-1906: the model and effort an implementer track launches with, read from its task file's Decision.

    python3 tools/dev_track_model.py TASK.md ...

Prints `model effort  path  reason` per file. The design decides the quality
(UX-1040's paired reading: opus-low $7.79, sonnet $2.76, haiku $2.60, every arm held for one
shared Decision's defects), so the model follows how clear the design is:
no Decision -> the session's own; `Size:` of 20 lines or fewer -> haiku medium;
a Decision writing the hook, the spine, the token client or signal and
teardown code -> opus medium; any other Decision -> sonnet high. Never opus low.
"""

import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from tools.dev_breaker_due import decision, decision_files

#: Code where a stop at any instruction is the defect class: native code, signals, teardown.
CONCURRENT = (
    "tools/native_trace/hook.c",
    "tools/native_trace/spine.c",
    "tools/jobserver/client/token.c",
    "tools/jobserver/shutdown.py",
    "tools/jobserver/lifecycle.py",
    "tools/jobserver/bst_scheduler.py",
    "tools/jobserver/keeper.py",
)
HAIKU_LINES = 20


def choose(text):
    """`(model, effort, reason)` for one task file's text."""
    if not decision(text).strip():
        return "session", "-", "no Decision: the judgement is the session's own"
    size = re.search(r"^Size:\s*~?(\d+)", decision(text), re.M)
    if size and int(size.group(1)) <= HAIKU_LINES:
        return "haiku", "medium", f"Size: {size.group(1)} lines"
    hot = sorted(set(decision_files(text)) & set(CONCURRENT))
    if hot:
        return "opus", "medium", "writes " + ", ".join(hot)
    return "sonnet", "high", "a written Decision"


def main(argv=None):
    parser = argparse.ArgumentParser(description="The implementer model for each task file.")
    parser.add_argument("tasks", nargs="+")
    for path in parser.parse_args(argv).tasks:
        model, effort, reason = choose(pathlib.Path(path).read_text(encoding="utf-8"))
        print(f"{model} {effort}  {path}  {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
