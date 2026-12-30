# What a change rebuilds, said before the build

**The question.** You are about to update one element. How much of the build does that throw away?
A project is like a row of dominoes: `bga blast` says which ones fall before you push the first.
This page checks that answer on 73 real commits of freedesktop-sdk, against what BuildStream itself then did.

**The command**, given the file you changed and any earlier capture of the build:

```bash
bga blast elements/components/bash-completion.bst
```

**Predicted:** the elements `bga blast` names for the files of each commit, read from the graph in a second, with no build.

**Built:** the elements whose cache key BuildStream changed for that commit, by `bst show` before and after it. Of the 73 commits 71 built to the end, and each built exactly those elements.

**Result:** the two sets are the same in 69 of 73 commits, from 4 elements to 131. In the other four the answer differs, and [each has a known cause](#where-the-answer-differs).

## What it shows

The size of a change says nothing about what it costs. Each of these commits updates one library or tool to its next version:

| commit | the update | elements rebuilt, predicted and built | the build took |
|---|---|---|---|
| `fdsdk@3b2f93cc` | `bubblewrap` | 7 | 2.4 min |
| `fdsdk@951300aa` | `libunwind` | 24 | 11 min |
| `fdsdk@869e74a4` | `ed`, a line editor | 45 | 34 min |
| `fdsdk@eb6082c6` | `python3-markdown` | 76 | 41 min |
| `fdsdk@cd57013b` | `bash-completion` | 130 | 98 min |

A line editor and the completion rules of a shell cost more than the libraries, and the graph says why.
`ed` is a build tool of `bc`, a calculator; `bc` is a build tool of `brotli`, a compression library; and much of the desktop is built on `brotli`.
Two short edges carry a line editor's update into 45 elements. An edge like that is worth a second look: does `brotli` need a calculator for what it ships, or only for its tests?
[`guides/graph-owner.md`](../guides/graph-owner.md) shows how to go from the number to the edge to cut.

The times are of one build each on GitHub's free runners, 4 builders, and the machines differ. They give the scale and are no comparison.

## Where the answer differs

`bga blast` knows which file you touched, not what you wrote in it. So it answers for a change that moves the element's own key, and three commits did not:

| commit | the edit | predicted | BuildStream | why |
|---|---|---|---|---|
| `fdsdk@a56f991a` | only the runtime dependencies of `cracklib` | 66 | 58 | what an element needs at run time is not in its own key. Only the elements that are built with `cracklib` beside them rebuild |
| `fdsdk@efeb09ef` | another download address for `freetype`, the same version | 41 | 39 | the address is not in the key, the version is |
| `fdsdk@ebf39077` | `project.conf` and three files it includes | not judged | 4 | such a change can reach every element, and `bga blast` says so and names no set |
| `fdsdk@aa15c039` | `rtkit` gets `xxd` from `tinyxxd`, no longer from `vim` | 10 | 11 | the build here undid this commit, so `vim` came into the graph with it. A graph from before a change does not hold what the change brings in |

It named too many in two, and missed an element only where the change itself added one.

## How to repeat it

The commits, the graph and BuildStream's own lists are in [`tests/fixtures/blast_on_real_reviews.json`](../../tests/fixtures/blast_on_real_reviews.json), and a test holds `bga` to them.
[`blast_by_commit.py`](../audits/data/round-358/blast_by_commit.py) asks `bga blast` again for each file of each commit, and needs the captures of the builds, which are too large for the repository:

```text
$ blast_by_commit.py FDSDK BUNDLES
[... elided: a line for each of the four commits above ...]
73 reviews, exact in 69; re-keyed 4 to 131
```

## What this does not show

- **One project**, freedesktop-sdk, and two targets of it. A project behind junctions was not read.
- **Which elements, not how long.** `bga blast` also gives the build work of those elements. Work is a sum over the elements, not the time on the clock.
- **69 of the 73 commits were undone rather than applied**, since the project held them already. That moves the same keys, apart from the last row above.
