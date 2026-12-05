"""UX-1490: a session's merge call waits until `dev_codex_status.py` exits 0.

Seen: `gh api` with PUT on `pulls/<n>/merge`, or on `pulls/<n>/ccr/auto_merge`,
for this repository (named, or as gh's `{owner}/{repo}`), and `gh pr merge`
(UX-1498); one naming no PR number is refused. Every other command passes. Round PRs #352-#354 merged 8-43 s after ready, with no
Codex request ever posted.

Escape hatch: `BGA_CODEX_BLOCKED=<where the blocked review is recorded>`
in the command, or in the environment - a review that never started is
recorded as blocked and the PR proceeds (`codex-reviews.md`).
"""

import itertools
import json
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from no_bulk_add import SEPARATORS, tokens_of, without_heredocs

ESCAPE = "BGA_CODEX_BLOCKED"
REPO = "rmorozov/buildstream-graph-analysis"
UNRESOLVED = "?"
PULL_URL = re.compile(r"(?:https?://)?github\.com/([^/]+/[^/]+)/pull/(\d+)/?$")
#: `gh pr merge` flags that take a value; every other flag is a switch.
VALUED = {"-b", "--body", "-F", "--body-file", "-t", "--subject", "-A", "--author-email", "--match-head-commit"}
TARGET = re.compile(
    r"repos/(?:rmorozov/buildstream-graph-analysis|\{owner\}/\{repo\})/pulls/(\d+)/(?:merge|ccr/auto_merge)$"
)


def merge_targets(command):
    """Every PR a merge in `command` names, in order (UNRESOLVED for one naming none). The method is read
    anywhere in the endpoint's own command, never by distance from it."""
    command = without_heredocs(command).replace("\\\n", " ")  # a line continuation is one command
    words = tokens_of(command) or command.split()
    segment, targets = [], []
    for word in [*words, ";"]:
        if word not in SEPARATORS:
            segment.append(word)
            continue
        found = next((TARGET.search(w.lstrip("/")) for w in segment if TARGET.search(w.lstrip("/"))), None)
        if found and _is_put(segment):
            targets.append(int(found.group(1)))
        elif (pr := _pr_merge(segment)) is not None:
            targets.append(pr)
        elif inner := _inner_command(segment):
            targets.extend(merge_targets(inner))
        segment = []
    return targets


def _inner_command(words):
    """The string `sh -c`, `bash -c` or `eval` runs in command position, or None. Backticks are not read: a
    commit message quotes them."""
    at = _command_at(words)
    if at is None:
        return None
    name = words[at].rsplit("/", 1)[-1]
    if name == "eval":
        return " ".join(words[at + 1 :])
    if name not in ("sh", "bash", "dash", "zsh"):
        return None
    options = list(itertools.takewhile(lambda w: w.startswith("-"), words[at + 1 :]))
    if any(not o.startswith("--") and "c" in o[1:] for o in options):  # `-c`, `-lc`, `-ec`
        after = at + 1 + len(options)
        return words[after] if after < len(words) else None
    return None


#: Words that run the command after them, and their options that take a value.
WRAPPERS = {"command", "env", "exec", "nice", "nohup", "sudo", "time", "timeout", "xargs"}
WRAPPER_VALUED = {"-u", "-C", "-S", "-s", "-k", "-g", "-n", "-p", "-a", "-d", "-E", "-I", "-L", "-P"}


def _command_at(words):
    """The index of the word that runs, past assignments, wrappers, their options and `timeout`'s duration."""
    at, wrapped = 0, None
    while at < len(words):
        word = words[at]
        name = word.rsplit("/", 1)[-1]
        if re.match(r"\w+=", word) and not wrapped:
            at += 1
        elif wrapped and word.startswith("-"):
            at += 2 if word in WRAPPER_VALUED and not (wrapped == "sudo" and word == "-E") else 1
        elif wrapped == "timeout" and word[:1].isdigit():
            at, wrapped = at + 1, "done"
        elif wrapped == "env" and "=" in word:
            at += 1
        elif name in WRAPPERS:
            at, wrapped = at + 1, name
        else:
            return at
    return None


def _gh_at(words):
    """The index of `gh` in command position (`/usr/bin/gh` is gh), or None."""
    at = _command_at(words)
    return at if at is not None and words[at].rsplit("/", 1)[-1] == "gh" else None


def _gh_args(words):
    """`(repo, positional words, auto disabled)` of one gh call; `-R` is inherited, so it may sit anywhere."""
    repo, positional, disabled, rest = None, [], False, iter(words)
    for word in rest:
        if word in ("-R", "--repo"):
            repo = next(rest, "")
        elif word.startswith("--repo="):
            repo = word.split("=", 1)[1]
        elif word in VALUED:
            next(rest, None)
        elif word in ("--disable-auto", "--help", "-h"):  # cancels a merge, or only prints help
            disabled = True
        elif not word.startswith("-"):
            positional.append(word)
    return repo, positional, disabled


def _pr_merge(words):
    """The PR a `gh pr merge` in `words` names: a number, UNRESOLVED, or None for no merge of this repository."""
    at = _gh_at(words)
    if at is None:
        return None
    repo, positional, disabled = _gh_args(words[at + 1 :])
    if disabled or positional[:2] != ["pr", "merge"]:
        return None
    operand = positional[2] if len(positional) > 2 else ""
    url = PULL_URL.match(operand)
    if url:
        repo, operand = url.group(1), url.group(2)
    if repo and re.sub(r"^(?:https?://)?github\.com/", "", repo.lower()).strip("/") != REPO:  # [HOST/]OWNER/REPO
        return None
    operand = operand.lstrip("#")
    return int(operand) if operand.isdigit() else UNRESOLVED


def _is_put(words):
    for index, word in enumerate(words):
        if word.upper() in ("-XPUT", "--METHOD=PUT"):
            return True
        if word in ("-X", "--method") and index + 1 < len(words) and words[index + 1].upper() == "PUT":
            return True
    return False


def escaped(command):
    value = next((w.split("=", 1)[1] for w in command.split() if w.startswith(ESCAPE + "=")), None)
    return (value or os.environ.get(ESCAPE) or "").strip()


def run_status(number):
    tool = pathlib.Path(__file__).resolve().parents[2] / "tools" / "dev_codex_status.py"
    try:
        done = subprocess.run([sys.executable, str(tool), str(number)], capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        return 1, "dev_codex_status.py timed out"
    return done.returncode, done.stdout + done.stderr


MESSAGE = """Blocked: #{pr} has no finished Codex review of its code (UX-1490).

{report}
Ask with `python3 tools/dev_codex_status.py {pr} --ask` and merge once it exits 0.
If the review never started, record it as blocked in the round document and
put {escape}=<that document> in the merge command.
"""


UNNAMED = """Blocked: `gh pr merge` names no PR number, so its Codex review cannot be read (UX-1498).
Name the PR by number, as `gh pr merge <n>`.
"""


def decide(payload, status=run_status):
    command = (payload.get("tool_input") or {}).get("command") or ""
    targets = merge_targets(command)
    if not targets:
        return 0, ""
    reason = escaped(command)
    if reason:
        named = ", ".join(f"#{pr}" for pr in targets)
        return 0, f"CODEX GATE BYPASSED for {named}: {ESCAPE}={reason}\n"
    if UNRESOLVED in targets:
        return 2, UNNAMED
    for pr in dict.fromkeys(targets):  # every merge the command makes, each once
        code, report = status(pr)
        if code != 0:
            return 2, MESSAGE.format(pr=pr, report=report.rstrip(), escape=ESCAPE)
    return 0, ""


def main():
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return 0
    code, message = decide(payload)
    sys.stderr.write(message)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
