# Agent instructions

Two readers: an agent **using** `bga` on a BuildStream project, and one **changing** this repository.

## Using bga

`bga --help` lists every command by what it needs, and `bga COMMAND --help` opens with it.
Paste this into the `AGENTS.md` or `CLAUDE.md` of a project you build with BuildStream:

```markdown
## Build performance: bga

- Start with `bga doctor .`: it says what can be answered here, and needs no build.
- Read a capture you have before you build: `bga analyze @last --format json-brief` holds the headline,
  the findings, the floors and the next steps. `bga analyze @last` is the same as text.
- Before you edit an element, `bga blast ELEMENT` says what the edit rebuilds and `bga whatif --element ELEMENT`
  what making it faster could save.
- `bga snapshot -- bst build TARGET` runs that build and captures it. Ask before a long one.
- For a verdict on a change, capture the build before and after it with `bga snapshot --fresh-cache -- bst build TARGET`,
  then `bga compare @prev @last`; do not compare totals yourself. It refuses a full build beside a rebuild, and says so.
- `bga --help` lists the questions it answers, each with its commands: across builds too, such as the wait in the queue,
  the worst build time and what a fix is worth in core-hours.
- An answer may end in `Next:` (`next_steps` in JSON): commands spelled in full, each with the measurement that chose it.
- A command that cannot answer says why; with `--format json` that is a `refusal/v1` document on stdout.
```

Guides: [the commands](docs/guides/cli.md), [a real project from capture to proof](docs/guides/real-project.md),
[the JSON contracts](docs/guides/json-contracts.md).

## Changing bga

Read [CLAUDE.md](CLAUDE.md) for the project map and commands, then
[the rules card](docs/contributing/rules.md). These rules apply to all
coding agents; provider-specific model names in CLAUDE.md apply only
when that provider is available. Report unavailable capabilities.

## Review guidelines

Read [REVIEW.md](REVIEW.md) before reviewing a change. Follow its four
passes and finding threshold. For its Security pass, also read the
[threat model](docs/design/threat-model.md). Read the task and affected
contract or guide sections; use code and guards to verify their claims.

Prioritise wrong results, unsafe recommendations, data exposure and
material time or memory regressions. Distinguish measured results from
fixed-duration replay projections; preserve unknowns and refusals.
Trace changed values through JSON, CLI and viewer consumers. A passing
internal assertion does not prove that rendered advice is consistent.

## Before handing off a PR

Follow [the external review procedure](docs/contributing/codex-reviews.md):
a round PR is reviewed once when marked ready, and again only when code moves
after the reviewed sha; no separate security review is requested. Answer each
finding in its task file.
A review-only task reports findings without modifying the author's code.
Do not recursively request reviews when acting as the reviewer.

Existing push checks, CI and human approval remain required.
