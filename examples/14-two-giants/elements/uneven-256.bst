# UX-2503: 256 C++ units (`UX-2501`'s `cxx`), the last one left: it runs alone once the others end.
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
  - sh generate.sh uneven_256 256 0 cxx
  - |
    %{cmake}
