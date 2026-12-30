# Round 357 - the CPU of a threaded linker

Run on 2026-12-30 on `claude/project-thread-juyq33`, base main `fbc4fb65e` (0.11.0). One row, designed and attacked before it was built.

```text
closed        UX-4321 (Medium)
filed, open   UX-4400 (Medium)
unused        UX-4401 to UX-4419
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What is new

**A capture counts the CPU of `ld.lld`**, and of any program with threads whose main thread leaves by `_exit`. 12 short links lacked all of it and now lack 4% to 5%, about 3 ms a link ([`UX-4321`](../backlog/scenarios/UX-4321-a-threaded-linkers-cpu-is-in-no-figure.md)).

**No review fails for the update.** An element's CPU grows on the day the hook can see its linker. Beside builds of an older `bga` the gate reads every build as the older one would have, until those have left the window of 15.

## What was found

**The END of a process that leaves beside live threads is not its last word**: a thread's exec can outlive it. So the hook writes a reading, and the reader decides from what comes after it. `UX-1860` had refused such a line for that reason.

**The harder half was the gate.** The hook took one attack. The gate took five, for "this capture could not see it" and "there was none" were one null, and an older report leaves out some elements that a new one does not. Two answers to the first finding each opened another.

**`mold` is missed in full, and the element's missed CPU does not say so**, because it links in a forked child that nobody waits for (`UX-4400`).

## Checks

- **36 mutations red**; one was green until its cell was added.
- **Attacks**: the design 1 High, 4 Medium, 11 Low; the code no High and 5 Medium in five passes, each Medium fixed.
- **CI caught what neither they nor the push gate did**: a crash where a program leaves from a small signal stack. Its test was among the 151 files that the gate leaves to CI; all files that build the hook were then run by hand, 2,165 tests.
- **A verifier's reading**: the null above, five stale sentences and two gates that were red.
- Forced races of a thread's exit and exec against the leader's way out, 600 to 1,000 each: no exit status moves.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · scale · ours · START and reading held to the log's end, +1.1 KiB a leaver · `100,000 leavers, no pid reused`
- low · `bga/by_element.py` · ordering · wrong-figure · a linker that changes how it leaves beside older builds reads regressed · `4 of 1,051 random mixes`
- low · `tools/bst_native_build_tracer.py` · identity · wrong-figure · an old sandbox's element says 0 beside a new one's leaver · `one log of two versions of bga`
- low · `bga/by_element.py` · unrun-mode · wrong-figure · an element begun by its linker and mostly static is not judged beside older builds · `own 40 to 80 s, link 30 s, static 120 s`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4321 | one row closed, UX-4400 filed | 522k | 116 | 74 m | $9.23 |
| breaker | opus-5-6 | - | UX-4321 | the design: 1 High, 4 Medium, 11 Low, answered before the code | 156k | 32 | 8 m | $1.71 |
| breaker | opus-5-6 | - | UX-4321 | the code, five passes: 0 High, 5 Medium, all fixed | 589k | 49 | 52 m | $5.30 |
| verifier | sonnet-5-6 | high | UX-4321 | a gate that takes a null for an old hook, stale text, two red gates | 329k | 51 | 27 m | $1.55 |
