"""`UX-1592`: `stage_applets.sh` and `examples/README.md` name the external commands the wrappers run, and no other."""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
WRAPPERS = REPO / "tools" / "jobserver" / "client" / "wrappers"
EXAMPLES = REPO / "examples"
STAGE = EXAMPLES / "18-jobserver-leak" / "stage_applets.sh"
RUNTIMES = EXAMPLES / "stage_runtimes.sh"

#: The utilities a sandbox lacks unless staged; a wrapper's other words are builtins, its functions or tools.
UTILITIES = frozenset(
    [
        "awk",
        "basename",
        "cat",
        "cp",
        "cut",
        "date",
        "dd",
        "dirname",
        "env",
        "expr",
        "find",
        "grep",
        "head",
        "id",
        "ls",
        "mkdir",
        "mktemp",
        "mv",
        "nproc",
        "od",
        "readlink",
        "realpath",
        "rm",
        "sed",
        "seq",
        "sleep",
        "sort",
        "stat",
        "tail",
        "tee",
        "timeout",
        "touch",
        "tr",
        "true",
        "uniq",
        "wc",
        "xargs",
        "yes",
        "stdbuf",
        "setsid",
        "nohup",
        "nice",
        "printenv",
        "install",
        "whoami",
        "which",
        "base64",
        "cksum",
        "sha256sum",
        "ps",
        "pgrep",
        "flock",
        "df",
        "du",
        "ln",
        "chmod",
        "getconf",
        "hostname",
        "uname",
    ]
)
#: A word in command position: line start, after `;`, `&`, `|`, `(`, `$(`, `!` or a keyword, past assignments.
COMMAND = re.compile(
    r"(?:^|[;&|(!]|\$\(|\b(?:then|do|else|elif|if|while|until)\b)\s*(?:\w+=(?:\"[^\"]*\"|'[^']*'|[^\s$(\"']*)\s+)*([a-z][\w.+-]*)"
)


def _commands_run():
    found = set()
    for path in sorted(p for p in WRAPPERS.rglob("*") if p.is_file()):
        for line in path.read_text().splitlines():
            if line.lstrip().startswith("#"):
                continue
            found |= {m.group(1) for m in COMMAND.finditer(line.split(" #")[0])}
    return found & UTILITIES


def _list(path, pattern):
    match = re.search(pattern, path.read_text())
    assert match, f"{path.name}: no list matches {pattern}"
    return set(match.group(1).split())


def test_the_script_stages_what_the_wrappers_run_beyond_the_shell():
    shell = _list(RUNTIMES, r"for applet in ([\w ]+); do")
    staged = _list(STAGE, r"for tool in ([\w ]+); do")
    want = _commands_run() - shell
    assert "readlink" in want, "the scan read no command from the wrappers"
    assert staged == want, (
        f"staged {sorted(staged)}, the wrappers run {sorted(want)} beyond the shell's {sorted(shell)}"
    )


def test_the_readme_paragraph_names_the_same_commands():
    staged = _list(STAGE, r"for tool in ([\w ]+); do")
    text = (EXAMPLES / "README.md").read_text()
    section = text[text.index("## 18-jobserver-leak") :]
    section = " ".join(section[: section.index("\n## ")].split())
    named = {name for name in re.findall(r"`([\w.-]+)`", section) if name in UTILITIES}
    assert named == staged, (
        f"examples/README.md's 18 paragraph names {sorted(named)}, the script stages {sorted(staged)}"
    )


def test_the_readme_states_no_project_count_or_the_true_one():
    projects = len([p for p in EXAMPLES.iterdir() if p.is_dir() and re.match(r"\d+-", p.name)])
    names = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen"
    names += " seventeen eighteen nineteen twenty twenty-one twenty-two twenty-three twenty-four twenty-five"
    words = {word: number for number, word in enumerate(names.split(), 1)}
    head = " ".join((EXAMPLES / "README.md").read_text().split("\n\n")[1].split())
    counts = re.findall(r"\b([\w-]+) (?:real )?(?:BuildStream )?(?:example )?projects\b", head, re.I)
    stated = [int(c) if c.isdigit() else words.get(c.lower()) for c in counts if c.isdigit() or c.lower() in words]
    assert all(n == projects for n in stated), f"examples/README.md opens with {stated} projects, `ls` reads {projects}"
