# UX-2141: the wide sibling, off the critical path (nothing waits on it but all.bst): 128 units of `giant_lines`
# each, half the giant's work, ready beside it and a token client of its own (no `notparallel`).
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
  - sh generate.sh wide 128 %{giant_lines}
  - |
    %{cmake}
