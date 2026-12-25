"""UX-3410: a command the page or the terminal shows reads back through a shell as the argv it stands for."""

import json
import os
import pathlib
import random
import shlex
import shutil
import subprocess

import pytest

from bga import cli, findings, plane2
from bga.shown import command_line
from tests import pages
from tools import bga_view

REPO = pathlib.Path(__file__).resolve().parents[2]
MACRO = REPO / "tests/fixtures/macro_micro/run"
ODD = "my $HOME run's"
node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")

_PROBE = r"""
const shim = await import(process.env.BGA_DOM_SHIM);
globalThis._makeNode = shim.makeNode;
shim.installDocument();
const v = await import(process.env.BGA_VIEWER);
const { readFileSync } = await import("node:fs");
const { argvs, uid, chain, run } = JSON.parse(readFileSync(0, "utf8"));
const button = (text) => { let copied; const kids = v.commandLine(text, { copy: (said) => { copied = said; },
  make: (tag, attrs) => ({ tag, attrs, addEventListener(_on, click) { this.click = click; } }),
  deps: { setTimeout() {} } }); kids[1].click(); return [kids[0].textContent, copied]; };
const text = (n) => [n.textContent ?? "", ...[...(n.childNodes ?? n.children ?? [])].map(text)].join("\n");
const step = { id: "s", reason: "r", argv: ["bga", "blast", uid, run], follows_from: "x" };
const payload = { next_steps: [step], elements: {}, critical_path_detail: chain.map((element_uid) => ({ element_uid })) };
const inspected = (doc) => text(v.renderInvestigation(doc, uid));
const edge = v.renderEdgeWhatIf(payload, null, { run });
const all = (n) => [n, ...[...(n.childNodes ?? n.children ?? [])].flatMap(all)];
all(edge).find((n) => n.tagName?.toLowerCase() === "button").click();
console.log(JSON.stringify({ copied: argvs.map(button), whatif: v.whatIfCommand(run, [uid, "plain.bst"]),
  blast: text(v.renderBlastOffline(payload, null, v.el)), published: inspected(payload),
  typed: inspected({ ...payload, next_steps: [] }), edge: text(edge) }));
"""


def _page(argvs, uid=f"{ODD}.bst", chain=("a b.bst", "$c.bst"), run=f"/tmp/{ODD}/run"):
    done = subprocess.run(
        [node, "--input-type=module", "-e", _PROBE],
        input=json.dumps({"argvs": argvs, "uid": uid, "chain": chain, "run": run}),
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=120,
        env={
            **os.environ,
            "BGA_DOM_SHIM": (REPO / "tests/dom_shim.mjs").as_uri(),
            "BGA_VIEWER": (REPO / "tests/viewer.mjs").as_uri(),
        },
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _argvs():
    """Seeded words over what a shell reads specially, and one argv of each shape the row names."""
    rng = random.Random(3410)
    alphabet = "ab.:/@%+=,-_ '\"$`\\*~#&;|<>(){}[]!?\n\té"
    words = ["".join(rng.choice(alphabet) for _ in range(rng.randint(0, 6))) for _ in range(300)]
    return [
        ["bga", "analyze", "/tmp/my runs/run"],
        ["bga", ODD],
        ["bga", "blast", "core.bst", "@20260101T000000Z"],
        words,
    ]


@needs_node
def test_the_copied_text_is_the_argv_and_the_terminals_spelling():
    argvs = _argvs()
    for argv, (shown, copied) in zip(argvs, _page(argvs)["copied"]):
        assert shown == copied == command_line(argv)
        assert shlex.split(copied) == argv


@needs_node
def test_every_command_the_page_composes_reads_back():
    uid, run = f"{ODD}.bst", f"/tmp/{ODD}/run"
    said = _page([])
    assert shlex.split(said["whatif"]) == ["bga", "whatif", run, "--element", uid, "--element", "plain.bst"]
    assert command_line(["bga", "blast", uid, run]) in said["blast"]
    assert command_line(["bga", "blast", uid, run]) in said["published"]
    assert command_line(["bga", "blast", uid]) in said["typed"]
    assert command_line(["bga", "whatif", run, "--drop-edge", "a b.bst", "$c.bst"]) in said["edge"]


def test_a_plain_argv_and_the_target_to_fill_in_stay_bare():
    argv = ["bga", "snapshot", "--fresh-cache", "--", "bst", "build", "<target>"]
    assert command_line(argv) == " ".join(argv)


def _report(tmp_path, capsys):
    run = pages.snapshot_copy(MACRO, tmp_path / ODD)
    assert cli.main(["analyze", str(run), "-f", "json"]) == 0
    return str(run), json.loads(capsys.readouterr().out)


def test_a_findings_command_names_a_run_with_a_space(tmp_path, capsys):
    run, report = _report(tmp_path, capsys)
    commands = [f["step"]["command"] for f in report["findings"] if f["step"].get("command")]
    assert commands and all(shlex.split(command)[-1] == run for command in commands), commands
    copied = [line for f in report["findings"] for line in f["copy_text"].split("\n") if line.strip() in commands]
    assert copied


def test_a_page_read_elsewhere_still_renames_the_run(tmp_path, capsys):
    run, report = _report(tmp_path, capsys)
    report["plane2_absence"] = plane2.not_attached(run, f"{pathlib.Path(run).parent}/native-report.json")
    here = bga_view.named_here(report, run, elsewhere=True)
    commands = [f["step"]["command"] for f in here["findings"] if f["step"].get("command")]
    assert commands and all(shlex.split(command)[-1] == "RUN" for command in commands), commands
    assert not [f for f in here["findings"] if run in f["copy_text"] or command_line([run]) in f["copy_text"]]
    assert "`bga correlate RUN RUN/../native-report.json`" in here["plane2_absence"], here["plane2_absence"]
    served = bga_view.named_here(report, run)["plane2_absence"]
    assert shlex.split(served.split("`")[1])[2:] == [run, f"{pathlib.Path(run).parent}/native-report.json"]


@pytest.mark.parametrize("folder", ["o'brien", 'say"so', "back\\slash", "my runs"])
def test_an_older_stored_analysis_does_not_keep_its_authors_path(folder):
    """What a bga before UX-3410 stored joins its words on spaces."""
    run = f"/home/{folder}/run"
    report = {
        "run_instance": {"run_dir": run},
        "findings": [{"step": {"command": f"bga blast a.bst {run}"}, "copy_text": f"slow\n  Next: bga sweep {run}"}],
        "plane2_absence": plane2.NATIVE_REPORT_NOT_ATTACHED.format(
            report=f"/home/{folder}/r.json", command=f"bga correlate {run} /home/{folder}/r.json"
        ),
    }
    here = bga_view.named_here(report, "/x/run", elsewhere=True)
    assert here["findings"][0]["step"]["command"] == "bga blast a.bst RUN"
    assert here["findings"][0]["copy_text"] == "slow\n  Next: bga sweep RUN"
    assert here["plane2_absence"] == plane2.not_attached("RUN", "RUN/../r.json")


def test_whatif_with_no_question_offers_commands_that_run(tmp_path, capsys):
    run, _report_ = _report(tmp_path, capsys)
    cli.main(["whatif", run])
    out = capsys.readouterr()
    offered = [line.split(": ", 1)[1] for line in (out.out + out.err).splitlines() if ": bga whatif " in line]
    assert offered and all(shlex.split(command)[2] == run for command in offered), out


def test_the_helper_is_the_findings_own():
    assert findings._step("t", ["bga", "analyze", "/tmp/my runs/run"])["command"] == "bga analyze '/tmp/my runs/run'"
