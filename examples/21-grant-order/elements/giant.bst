# UX-2141: 11's own giant (256 generated C units, `giant_lines` each), ready from the start and the head of the
# critical path (tail.bst waits on it). Joins the jobserver: its make runs at bst's default max-jobs.
kind: cmake
depends:
- filename: toolchain.bst
  type: build
sources:
- kind: local
  path: files/gen/cmake
variables:
  generator: Unix Makefiles
config:
  configure-commands:
  - sh generate.sh giant 256 %{giant_lines}
  - |
    %{cmake}
