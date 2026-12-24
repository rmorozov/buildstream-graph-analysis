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

## The inputs, to run it again

Every build is a dispatch of `real-project-capture.yml` with `capture_mode=cutoff-pair` and `fdsdk_ref=ab481abcbfee3141d87412943473fb912d668eb5`;
`target` is the file whose `ref:` moves and one NAME=REF per build, `cuts` the elements to build.

| Run | `target` | `cuts` |
|---|---|---|
| [meson](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51615330095) | `elements/components/_private/meson.bst`, refs below | A |
| [meson, file names](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51630552224) | the same, without `repeat` | `linux-pam-base`, `fribidi`, `iso-codes` |
| [expat](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51630545379) | `elements/components/expat.bst`, refs below | A |
| [cmake](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51630548996) | `elements/include/cmake-source.yml`, refs below | A |
| [cmake projects](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51647383132) | the same, without `repeat` | B |

The first run took the same refs from the workflow file at `527d8eba4`, before `target` carried them.

```text
meson  before, repeat=1.13.0-0-g1708723ba3cfac007e2bbd8220142225b6abea17  after=1.13.1-0-ge23266bd72b9b7e722ca0af59d6b6bd05e9177af
       minor=1.12.1-0-g70598bb7825f0f804fb31ec2795de5e79e7692a0
expat  before, repeat=R_2_10_0-0-ga70841d9ffa64ddde29ab824ed6305035ebe4c47  after=R_2_11_0-0-gbbdb35e85b68284cb20ad8876c56e9b80175babb
cmake  before, repeat=v4.4.5-0-gaa4fae824a02a175c4a11653d7a851a948f0c004  after=v4.5.2-0-g0bca5ed0ddac81c0201c8ff9979e495cf16c7ca0
```

A, 60 elements, and B, 30, each `components/NAME.bst`:

```text
A
_private/git-minimal jq libplist libpipeline libpsl bison python3-calver python3-vcs-versioning python3-pyroaring libimobiledevice-glue fribidi inih
iso-codes liblc3 lz4 open-isns orc pixman xorg-lib-pciaccess xorg-lib-xcvt libdisplay-info xorg-proto-xorgproto cpio libnl patch doxygen acpica-tools
dtc iproute2 _private/fwupd-efi linux-pam-base libksba python3-setuptools-scm python3-trove-classifiers python3-meson-python xorg-lib-xau
xorg-lib-xdmcp xorg-lib-xshmfence hyphen libdatrie libtasn1 xorg-lib-fontenc xorg-lib-ice libxml2 libdrm python3-pluggy python3-ujson libthai rsync
sudo xorg-lib-sm xorg-lib-xcb _private/libsmbios libxslt docbook-xml xcb-util-keysyms xcb-util-renderutil xcb-util-wm xcb-util man-pages

B
libnghttp3 c-ares capnproto cunit doctest extra-cmake-modules fmtlib gflags highway json-c lerc libcbor libebur128 libldac libogg libversion openjpeg
opus spirv-headers utf8cpp vulkan-headers libfyaml brotli pahole libmysofa spirv-tools taglib wildmidi gpgmepp ccache
```

The year is read on a freedesktop-sdk checkout at `f8cc386b45a0d7f6d5bfdcbe649c519ba347f03c`, with each run's directories unpacked from the `PAIR:` lines
of its job log. `components/` and `.bst` are cut from the list of moved elements:

```text
$ python3 docs/design/graph-narrowing/cutoff_share.py fdsdk 2025-12-24 \
    elements/components/_private/meson.bst meson/before/run meson/after/run \
    elements/components/_private/meson.bst meson/before/run meson/minor/run \
    elements/components/expat.bst expat/before/run expat/after/run \
    elements/include/cmake-source.yml cmake/before/run cmake/after/run \
    elements/include/cmake-source.yml cmake-projects/before/run cmake-projects/after/run
  18 tools: 12,159 of 456,799 builds (2.7%)
 440 what build-depends on one: 151,645 of 456,799 builds (33.2%)
re-keyed but not read, left out: 0 []
91 of 440 users seen, 63 held; moved: ['linux-pam-base', 'expat', 'libeconf', 'libnghttp3', 'libngtcp2', 'curl', 'spirv-headers', 'doctest', 'fmtlib',
    'utf8cpp', 'cunit', 'c-ares', 'capnproto', 'gflags', 'gpgmepp', 'highway', 'json-c', 'libcbor', 'libfyaml', 'libmysofa', 'libogg', 'libversion',
    'openjpeg', 'opus', 'spirv-tools', 'taglib', 'vulkan-headers', 'wildmidi']
  all users: {'meson': 137, 'pyproject': 109, 'cmake': 76, 'autotools': 55, 'stack': 21, 'manual': 20, 'make': 19, 'filter': 2, 'compose': 1}
  seen:      {'cmake': 35, 'autotools': 20, 'meson': 17, 'pyproject': 11, 'stack': 5, 'make': 2, 'manual': 1}
  held:      {'autotools': 20, 'meson': 16, 'pyproject': 11, 'cmake': 8, 'stack': 5, 'make': 2, 'manual': 1}
the seen that held, alone: 3.6% of 4.7%
a mover always moves:               27.3% (25.4% to 29.1%, 40 draws)
a mover moves for its own update:   31.7% (31.7% to 31.8%, 40 draws)
```

## Checks

- **The method, on a three-element toy project**: a stamp of the time read as moved in the repeat build, a copied version string in the update, a constant in neither.
- **The base**: every element below an update came from the project's cache (0 missing in all runs), so only the re-keyed ones were built.
- **CI**: one capture failed after its builds, on a section compressed with zstd that `pyelftools` cannot open. Sections are now compared as stored.
- **Review**: Codex asked for the inputs above, and found `cutoff_share.py` counting an output it could not read as one that moved. These runs had none; it
  is now left out and named. With one output marked unread, the old script drew 32.2% and 32.5% from the expat pair, the new one 33.2%.
- **Not measured**: updates of python3 and pkg-config, images, and the 349 tool users no pair reached. The targets were picked for being cheap, not at random.

## What stays

`real-project-capture.yml` keeps the dispatch-only mode `cutoff-pair`; the scheduled captures run as before.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | unknown | the cutoff reading | five pairs of builds compared; 27 to 32 of 33 points | 757k | 123 | 470.6 m | $11.25 |
