# `dtlto_link` — a real hooked capture of one DTLTO link, committed

Three Plane 2 trace logs of the 12-module ThinLTO fixture of `tests/dtlto_arms.py` (100 functions a
module, `-O2 -ffreestanding -flto=thin`), linked `-shared` under GNU make 4.4.1 `-j4`, captured
2026-12-05 by [`capture.py`](capture.py) in the cloud container (4 vCPU) with this tree's hook
preloaded and pinned lld and clang 22.1.8 (`UX-1658`):

| file | the link | what it holds |
|---|---|---|
| `dtlto.trace` | the `ld.lld` wrapper, `BST_TRACE_JOBSERVER_LTO=dtlto` | wrapper, lld, 12 backends under a static `bga-token dtlto` that writes no record; 13 `src=reap` ENDs |
| `pin.trace` | the `ld.lld` wrapper, the default pin | lld closed only by `bga-token run`'s reap END |
| `direct.trace` | `ld.lld --thinlto-distributor=bga-token`, no wrapper | lld with no reaper: it `_exit`s, so it stays open |

Only `START`/`END` lines are kept (opened paths dropped); the work directory reads `/build`, the
helper `/usr/libexec/bga/bga-token` and the wrappers `/usr/libexec/bga/wrappers`. Nothing else
was edited. `tests/unit/test_a_real_dtlto_capture_credits_its_backends_to_the_link.py` reads them.
