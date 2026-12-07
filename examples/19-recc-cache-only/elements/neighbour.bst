# UX-1970: giant.bst's generator without recc or the socket, ready at the
# same time, so recc's work shares the cores with a build that never uses it.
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
  - sh generate.sh neighbour 256 %{giant_lines}
  - |
    %{cmake}
