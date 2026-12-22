# UX-2503: 32 C++ units (`UX-2501`'s `cxx`), an eighth of uneven-256.bst: the first to leave.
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
  - sh generate.sh uneven_32 32 0 cxx
  - |
    %{cmake}
