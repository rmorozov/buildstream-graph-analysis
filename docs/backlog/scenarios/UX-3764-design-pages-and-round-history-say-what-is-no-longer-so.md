# UX-3764: design pages and round history say what is no longer so

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** a session that reads a design page before it changes code | **Topic:** docs | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `records` · ours

**Guard:** none — open, no guard named yet

## Motivation

Fifteen rows each found one sentence of a design page, or one id in the round history, that the code or the closed rows contradict. No guide is among them. They have two causes: a page restates a rule that lives in code, and nothing reads the `closed` line of a round document against the closed rows.

The lines that wait with it: `dev_lows.py --group records ours`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-1594`](UX-1594-the-jobserver-area-chapter-says-the-tracer-is-its-only-caller-and-lists-the-package-before-its-split.md) `tools-native_trace.md` and `architecture.md` say the tracer is the jobserver package's only caller and list the pool alone, and `UX-1519` put the client and the shim's policy in it. *Still so by the text or the code: doc sentence not restated after a later code change.*
- [`UX-1724`](UX-1724-the-protocol-ledger-table-names-the-broker-as-the-only-writer-of-closed-and-sandbox-exit-as-its-only-cause.md) `jobserver-protocol.md`'s `closed` row names the `Broker` as its writer and `sandbox_exit` as its only cause, and `UX-1657` writes `dead_holder` from the controller's audit too; its `release` row names the wrapper client alone. *Still so by the text or the code: doc sentence not restated after a later code change.*
- [`UX-1725`](UX-1725-the-protocol-says-an-unclaimed-drain-expires-after-one-decisions-read-and-ux-1656-stops-it-after-a-start-over.md) `jobserver-protocol.md`'s `claimed` row says unclaimed tokens become a gone holder's `leaked` after one more decisions read with none live, and `UX-1656` expires nothing once the decisions file started over. *Still so by the text or the code: doc sentence not restated after a later code change.*
- [`UX-1727`](UX-1727-the-protocol-says-the-brokers-final-row-reads-the-vault-equal-to-the-pool-and-ux-1586-adds-outstanding-past-the-pool.md) `jobserver-protocol.md` says the broker's `final` row reads `vault == pool` with nothing lent, owed or minted, and `UX-1586` adds that `vault + outstanding` past the pool is never balanced. *Still so by the text or the code: doc sentence not restated after a later code change.*
- [`UX-1756`](UX-1756-the-round-197-history-row-omits-ux-1747-and-three-closes-have-no-round-document.md) `directions-history.md`'s round-197 row closes two rows where `round-197.md` closes three, and `UX-1667`, `UX-1689`, `UX-1746` are in no round document. *Seen again: no guard reads round closed lines against closed rows.*
- [`UX-1791`](UX-1791-round-203-counts-seven-ledger-rows-and-four-breaker-passes-where-the-ledger-has-nine-and-six.md) `round-203.md` counts seven ledger rows and four breaker passes, and the ledger and its own tables hold nine and six. *Seen again: round document's ledger counts typed by hand.*
- [`UX-1793`](UX-1793-capture-workflow-says-capture-context-names-the-rederive-command-and-only-a-run-over-40-mb-writes-it.md) `capture-workflow.md` says `capture-context.txt` names the re-derive command, and only a run whose raw trace exceeds 40 MB writes it. *Still so by the text or the code: capture-workflow states a conditional output as unconditional.*
- [`UX-1794`](UX-1794-capture-workflow-pastes-a-rebuild-set-of-25-that-predates-the-cache-key-closure.md) `capture-workflow.md` pastes a rebuild set of 25 elements, nine levels and six kinds, drawn before `UX-1688`'s cache-key closure, with no date. *The same fault as UX-1901.*
- [`UX-1901`](UX-1901-the-capture-workflow-pastes-a-25-element-rebuild-set-measured-under-the-build-edge-rule.md) `capture-workflow.md` and the capture workflow's header paste a 25-element rebuild set counted with `wc -l`, measured under the build-edge rule `UX-1688` replaced. *Still so by the text or the code: pasted fdsdk rebuild-set figure predates UX-1688 closure.*
- [`UX-1902`](UX-1902-ux-1863-is-closed-in-round-204s-prose-only-and-ux-1885-is-in-no-round-document.md) `UX-1863` is closed in `round-204.md`'s prose and not its `closed` line or the history row, and `UX-1885`, closed by the steward on #395, is in no round document. *Seen again: no guard reads round closed lines against closed rows.*
- [`UX-1903`](UX-1903-the-protocol-names-two-exits-for-unclaimed-tokens-and-ux-1663-adds-a-third-the-drains-read-back.md) `jobserver-protocol.md`'s `claimed` row gives unclaimed tokens two ends (a claim, an expiry), and `UX-1663` adds a third: a later drain that reads them back within the proxy's room books them as `drain_back`. *Still so by the text or the code: doc sentence not restated after a later code change.*
- [`UX-1939`](UX-1939-the-decompose-skill-and-the-fixing-guide-still-send-a-track-to-opus-over-150-lines-and-ux-1906-replaced-that.md) `decompose` §5 and `fixing-guide.md:32` still launch an implementer on `opus` at 150 lines of code, the rule `UX-1906` replaced. *Still so by the text or the code: model rule restated by hand in skill and guide.*
- [`UX-1941`](UX-1941-ux-1662-is-closed-in-no-round-document-and-round-207s-history-row-says-round-209-where-the-rule-says-208.md) `UX-1662` is closed in no round document, and round 207's history row says the priced ledger starts at round 209 where the rule and its guard say 208. *Seen again: no guard reads round closed lines against closed rows.*
- [`UX-2288`](UX-2288-the-architecture-document-names-none-of-the-patched-pool-the-keeper-or-the-scenario-lab.md) the architecture document names none of the patched pool, the keeper or the scenario lab. *Filed after 2026-12-13, not run again.*
- [`UX-2656`](UX-2656-no-design-page-names-the-captures-signal-owner.md) no design page names the capture's one signal owner, its stdio sink or its process tree. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `docs/design/`, `docs/audits/`, `.claude/skills/decompose/SKILL.md`, `docs/contributing/fixing-guide.md`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

One pass over the design pages named below: a sentence that restates code links to it instead. One guard reads each round's `closed` line against the closed rows; the ids it finds missing are written once.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each joined row's own grep passes; the guard reds when an id is taken out of a round's `closed` line.
