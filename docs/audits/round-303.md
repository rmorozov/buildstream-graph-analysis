# Round 303 - how much of the early cutoff ceiling is real

Run on 2026-12-24 on `claude/project-thread-yj4q7e`, base main `c46febe79`. Ruslan picked this lane, a reading and no product code, from the backlog overview.

```text
closed        none; the reading is in docs/design/graph-narrowing.md, "How much of the ceiling is real"
filed, open   none; UX-3510..UX-3519 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was read

Round 301 left a ceiling: stopping rebuilds at the elements that use the build tools spares at most 33.6% of a year's rebuilds on freedesktop-sdk, if every
output comes back identical. Here five pairs of builds compared the outputs, around updates of meson, expat and cmake.

```text
identical outputs    meson 60 of 63    expat 67 of 69    cmake 69 of 72    cmake, 30 projects built with it 33 of 61
nothing changed      63 of 63          69 of 69          72 of 72
of the year          33.2% at most on this day's graph; 27.3% if an element that moved once always moves, 31.7% if only for the same file
```

The main leak is one line: cmake writes its own minor version into the files a project exports, and 27 projects moved by nothing else.

## Checks

- **The method, on a three-element toy project**: a stamp of the time read as moved in the repeat build, a copied version string in the update, a constant in neither.
- **The base**: every element below an update came from the project's cache (0 missing in all runs), so only the re-keyed ones were built.
- **CI**: one capture failed after its builds, on a section compressed with zstd that `pyelftools` cannot open. Sections are now compared as stored.
- **Not measured**: updates of python3 and pkg-config, images, and the 349 tool users no pair reached. The targets were picked for being cheap, not at random.

## What stays

`real-project-capture.yml` keeps the dispatch-only mode `cutoff-pair`; the scheduled captures run as before.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | unknown | the cutoff reading | five pairs of builds compared; 27 to 32 of 33 points | 757k | 123 | 470.6 m | $11.25 |
