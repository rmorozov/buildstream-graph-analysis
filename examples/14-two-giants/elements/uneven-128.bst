# UX-2503: 128 C++ units (`UX-2501`'s `cxx`), half of uneven-256.bst.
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
  - sh generate.sh uneven_128 128 0 cxx
  - |
    %{cmake}
