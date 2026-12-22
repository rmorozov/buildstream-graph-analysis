# UX-2503: 64 C++ units (`UX-2501`'s `cxx`), a quarter of uneven-256.bst.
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
  - sh generate.sh uneven_64 64 0 cxx
  - |
    %{cmake}
