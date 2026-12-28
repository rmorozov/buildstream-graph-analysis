# Reuse what identical commands built

BuildStream rebuilds an element when anything below it got a new key, even where the files below came out the same. `bga reuse` looks one level
lower. Before a sandbox command runs, it asks whether the same command has run on the same files before, and hands over that output if so. It is
a parcel opened instead of judged by its postmark.

It changes your build, so it is off unless you call it, and no other command needs it. `bga cutoff` says what it would save, from two captures
and without using it. How it was chosen: [Early cutoff](../design/early-cutoff.md).

## Use it

```bash
bga reuse --store -- bst build app.bst      # reuse, and keep what runs for later builds
bga reuse -- bst build app.bst              # reuse only
```

Everything after `--` runs as you wrote it, a script or `bga snapshot -- bst build app.bst` included. The exit code is the build's. At the end
it says how many of the commands were answered from the cache and how many ran. Each command's own line is in its
element's build log: `bga-reuse: answered 1be2abd5d815 in 0.01s`.

| Option | What it does |
|---|---|
| `--store` | also stores the output of each command that ran and succeeded. Without it nothing is stored; a result that a server answered is still kept in this machine's cache, as BuildStream does |
| `--rerun ELEMENT` | runs this element's commands whatever is stored; `all` for every element. With `--store` the new output replaces the old, or the build says that it could not |
| `--epoch NAME` | a separate set of stored outputs. A new name starts empty, for every machine that uses it |
| `--wait SECONDS` | the longest one question to the cache may take before the command simply runs (10). Fetching an output that was found may take up to 5 minutes |

## What is never reused

- a command that failed, or an output that is no longer whole;
- `bst shell`, and any command with network, a directory of the host, or the cache's own socket (an element that uses recc);
- a build under `bga capture` or `bga snapshot` and a plain one do not reuse each other's outputs, since the capture adds to the sandbox; nor do two captures that trace in another way;
- anything under `bga capture --jobserver` or `--wrapper-dir`: these put programs of the host into the sandbox, so nothing is looked up or stored;
- the output of a build with another umask, or with another `buildbox-run` (a machine with another BuildStream version may have one);
- a build with another `--max-jobs`, where the command names the number (`MAKEFLAGS: -j8`): agents that share outputs need the same one;
- `bst` with `execution-service` configured: BuildStream asks its own action cache there, and this has no part in it.

An element whose output differs each time (a date in a file) makes what uses it run again. That is slower and never wrong.

## Before you use it

- **A reproducibility check must not use it.** A deleted artifact would come back from the cache and not from a build. Run it without `bga reuse`, or with
  `--rerun all`.
- **Its times are a lookup's.** A reused element takes what BuildStream needs to stage it (about 3 s on freedesktop-sdk), whatever it costs to build. A capture names such elements, and
  [`bga compare`](cli.md#elements-one-build-reused) sets them aside; anything else that times builds sees a faster one.
- **A regression gate sees less.** The more a review build reuses, the less its time says about the change. The gate fails only where the build is longer
  in spite of what was reused, and says what slowdown it cannot rule out. A new element that was reused counts as a lookup (`UX-3622`). Keep some builds without `bga reuse` where the build time itself is judged.
- **A bad output stays until you replace it.** Deleting the artifact or changing a key no longer does. Use `--rerun ELEMENT --store`; if other machines
  may have taken the bad one, change `--epoch` for all. A machine that may only read the shared server replaces its own copy, not the server's.
- **It knows what BuildStream tells the runner.** A `buildbox-run` or `bwrap` of your own that adds a folder of the host is not seen to change when that
  folder does, and a command can read the machine's CPU count and limits. BuildStream's cache keys leave out the same things.

## Several machines

On one machine the outputs are in BuildStream's own cache and there is nothing to configure. To share them, run the servers of
[A recc cache, on one machine or shared](shared-recc-cache.md) and configure `storage-service` and `action-cache-service` as it says.

- **Who writes.** An entry says "this command gave this output" and carries no signature, so whoever writes can give everybody a wrong output. Let
  main-branch builds write, with `--store` and the server's password; review builds run `bga reuse` without `--store` and have no password. The server
  must enforce this, not the option.
- **A server that fails.** After a lookup that fails, the build asks nothing for a minute and runs its commands. A server that dies while a command
  runs still fails that build, as it does in BuildStream without `bga reuse`. An agent's own server in front of the shared one, as the page
  above sets up, avoids that.
