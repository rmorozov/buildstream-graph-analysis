"""UX-2010: a CDP reply carrying `error` is a lost context in the settle loop and a named failure anywhere else."""

import json
import pathlib
import shutil
import subprocess

import pytest

WIRE = pathlib.Path(__file__).resolve().parents[1] / "cdp_wire.mjs"
LOST = {"message": "Cannot find context with specified id"}

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node drives cdp_wire.mjs")

DRIVE = """
import { settle, settleRead, wire } from %(wire)s;
// A fake target: each Runtime.evaluate gets the next scripted answer.
const answers = %(answers)s;
const ws = { send(text) {
  const { id } = JSON.parse(text);
  const answer = answers.shift();
  setTimeout(() => reply(answer.error ? { id, error: answer.error } : { id, result: { result: { value: answer.value } } }));
} };
const { send, reply } = wire(ws);
const params = { expression: "x", returnByValue: true };
try {
  const out = %(call)s;
  console.log(JSON.stringify({ out }));
} catch (error) {
  console.log(JSON.stringify({ error: error.message }));
}
"""


def _drive(answers, call):
    script = DRIVE % {"wire": json.dumps(WIRE.as_uri()), "answers": json.dumps(answers), "call": call}
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30, check=False
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.splitlines()[-1])


def test_the_settle_loop_reads_again_past_a_lost_context():
    page = {"booting": True, "done": True}
    got = _drive(
        [{"error": LOST}, {"value": page}],
        "await settle(() => settleRead(send, params, { booting: false, n: 0 }), 1, 100)",
    )
    assert got == {"out": page}


def test_another_call_fails_naming_the_cdp_error():
    got = _drive([{"error": LOST}], 'await send("Runtime.evaluate", params)')
    assert got == {"error": f"CDP Runtime.evaluate: {LOST['message']}"}


def test_a_settle_read_on_any_other_error_fails_naming_it():
    got = _drive([{"error": {"message": "Object reference chain is too long"}}], "await settleRead(send, params, null)")
    assert got == {"error": "CDP Runtime.evaluate: Object reference chain is too long"}
