"""`UX-1660`: every function in `hook.c` that writes the open window is an occasion the native-trace chapter names."""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
HOOK = REPO / "tools" / "native_trace" / "hook.c"
CHAPTER = REPO / "docs" / "design" / "areas" / "tools-native_trace.md"

#: The function a write sits in, and the words the chapter's sentence must carry for it.
OCCASIONS = {
    "record_path": "when the window fills",
    "count": "after the leaving write",
    "leave_window": "before an exec or an `_exit`",
    "install_window": "a fork child's first open",
}
#: The callers of `leave_window`, each an occasion the chapter names.
LEAVERS = {
    "bst_trace_end": "at exit",
    "write_opens_before_exec": "before an exec",
    "_exit": "`_exit`",
    "daemon": "`daemon`",
}
#: Functions that only forward a write: the window's own flush, the owner's writer and the writer under both.
FORWARDERS = {"flush_open_window", "write_open_record", "write_window", "write_lines", "write_alone"}
#: A function's first line: at column 0, a type before the name, and no `;` closing it as a declaration.
DEFINITION = re.compile(r"^(?:__attribute__\(\(\w+\)\)\s+)?(?:static\s+)?[a-z_][\w\s*]*?\b(\w+)\s*\([^;]*$")


def _callers(source, callee):
    """The enclosing function of each call to `callee`, read from the definition line above it."""
    current = None
    callers = []
    for line in source.splitlines():
        match = DEFINITION.match(line)
        if match:
            current = match.group(1)
        elif line.startswith(" ") and re.search(rf"\b{callee}\([^()]*\);", line):  # a call, not a declaration
            assert current, f"a call to {callee} outside any function: {line.strip()}"
            callers.append(current)
    return callers


def _sentence():
    lines = [line for line in CHAPTER.read_text().splitlines() if line.startswith("4. **Opened file paths**")]
    assert len(lines) == 1, "the chapter's opened-paths item is not one line"
    return lines[0]


def test_every_write_site_is_an_occasion_the_chapter_names():
    source = HOOK.read_text()
    sites = {name for callee in FORWARDERS for name in _callers(source, callee)} - FORWARDERS
    assert sites, "no write site read from hook.c"
    unknown = sites - OCCASIONS.keys()
    assert not unknown, f"hook.c writes the open window from {sorted(unknown)}, which the chapter names no occasion for"
    sentence = _sentence()
    missing = [OCCASIONS[name] for name in sorted(sites) if OCCASIONS[name] not in sentence]
    assert not missing, f"the chapter's sentence does not say {missing}"
    assert "once at exit" not in sentence
    leavers = set(_callers(source, "leave_window"))
    assert leavers == LEAVERS.keys(), leavers
    missing = [phrase for phrase in LEAVERS.values() if phrase not in sentence]
    assert not missing, f"the chapter's sentence does not say {missing}"


def test_every_wrapped_exec_is_named():
    wrapped = _callers(HOOK.read_text(), "write_opens_before_exec")
    assert len(wrapped) >= 6, wrapped
    sentence = _sentence()
    missing = [name for name in wrapped if f"`{name}`" not in sentence]
    assert not missing, f"the chapter's sentence does not name the wrapped {missing}"


def test_an_exec_and_a_full_window_empty_it():
    """Before an exec and on a full window the write goes through `flush_open_window`, which empties the window."""
    source = HOOK.read_text()
    assert {"record_path", "leave_window"} <= set(_callers(source, "flush_open_window"))
    assert "leave_window" not in _callers(source, "write_open_record")
    assert {"write_opens_before_exec", "_exit"} <= set(_callers(source, "leave_window"))
    assert "empty the window" in _sentence()
