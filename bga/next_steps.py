"""UX-2900: the `Next:` block the analysis commands end in, in the step shape `compute_next_steps` publishes.

A producer that cannot spell a command exactly returns no step.
"""

import shlex


def step(step_id: str, reason: str, argv: list, follows_from: str) -> dict:
    return {'id': step_id, 'reason': reason, 'argv': argv, 'follows_from': follows_from}


def render(steps: list) -> list[str]:
    """`Next:` then two lines a step; nothing at all for no steps."""
    if not steps:
        return []
    lines = ['Next:']
    for entry in steps:
        lines += [f"  {entry['reason']}", f"    {shlex.join(entry['argv'])}"]
    return lines


def appended(text: str, steps: list) -> str:
    """`text` with the `Next:` block last."""
    block = render(steps)
    return "\n".join([text, "", *block]) if block else text
