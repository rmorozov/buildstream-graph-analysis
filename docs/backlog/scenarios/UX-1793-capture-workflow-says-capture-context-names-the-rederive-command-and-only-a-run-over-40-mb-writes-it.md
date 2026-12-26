# UX-1793: `capture-workflow.md` says `capture-context.txt` names the re-derive command, and only a run whose raw trace exceeds 40 MB writes it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203's review pass, 2026-12-05 | **Serves:** a reader re-deriving a published capture's report after a tracer change | **Topic:** docs | **Area:** unassigned | **Shape:** bounded | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

`docs/design/capture-workflow.md:351` (added by `UX-1681`): "`capture report` on the two ... re-derives the report's
trace-side keys after a tracer change without a re-capture; `capture-context.txt` names the command."

```text
$ grep -n "trace_bytes.*-gt\|raw_log:\|report native-trace.log\|--cpu-samples element" .github/workflows/real-project-capture.yml | cut -c1-130
684:            if [ "$trace_bytes" -gt 40000000 ]; then
706:                echo "python3 -m tools.bst_native_build_tracer report native-trace.log --json" \
708:                     "--cpu-samples element-cpu-samples.jsonl > $rederived"
710:              tail -n 2 capture/native-trace.log.omitted | sed '1s/^/raw_log: /' >> capture/capture-context.txt
$ grep -c "raw_log" docs/design/capture-workflow.md
0
```

Line 710 sits inside the `-gt 40000000` branch: a capture whose trace stayed under 40 MB has no `.omitted` note and no
command in `capture-context.txt` (its tarball still drops `element-cpu-samples.jsonl`, `:715`). The table row at `:338`
lists `capture-context.txt` as "commit hashes, `bst` version, core count, memory, disk" and the conditional-rows paragraph
(`:340-345`) does not name the `raw_log:` lines.

## Decomposition

surfaces: `docs/design/capture-workflow.md:338`, `:340-351`
guards: none
gap: the sentence is true for one of the two branches the paragraph above it already tells apart
track: bounded

## Required Fix

`docs/design/capture-workflow.md` line 351 says the command is in `capture-context.txt` (`raw_log:` lines) and in `native-trace.log.omitted` when the trace
passed 40 MB, and is the one `UX-1681`'s `report` line gives otherwise; the row at `:338` names the two lines.

## Out of Scope

Writing the command for a run under 40 MB; the workflow itself.

## Acceptance Test

`grep -n "raw_log" docs/design/capture-workflow.md` names the lines, and the sentence at `:351` says "over 40 MB".

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands-read): grep of the document and the workflow.

```text
capture-workflow.md:351  re-capture (`UX-1681`); `capture-context.txt` names the command.   (raw_log: 0 hits)
real-project-capture.yml:764  if [ "$trace_bytes" -gt 40000000 ]; then
real-project-capture.yml:790  ... sed '1s/^/raw_log: /' >> capture/capture-context.txt
```
