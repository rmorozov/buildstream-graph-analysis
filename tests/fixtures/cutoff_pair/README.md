# `cutoff_pair` - three real builds of one project, and their artifact refs

`UX-1807`, `UX-2590`. BuildStream 2.8.2, `examples/07-declared-vs-used-dependencies` with
`CPATH: /usr/include` on `user.bst` (`UX-2591`) and a `compose` (`bundle.bst`) over it, captured
with `bga snapshot -- bst build all.bst` on one cache:

```text
before    files/base/base.cpp as committed
comment   int /* same line */ base_value() { return 42; }
code      int base_value() { return 43; }
```

`<build>/` is the capture's `run/` (graph, run context, trace), host paths replaced and `cache_fingerprint` dropped (`UX-2592`). `cache/artifacts/refs`
is BuildStream's own refs directory, untouched: one `Artifact` proto per key, full strict and weak keys,
while `graph.json` carries the abbreviated 8 characters `%{key}` prints. No CAS objects are kept: the
digests are in the protos.

`base.bst` comes out byte-identical after the comment and different after the code edit; `user.bst`
compiles against its header only, so its own output never moves.
