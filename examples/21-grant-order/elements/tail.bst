# UX-2141: the critical path's last link - 8 units at 1800 lines that wait on giant.bst, so a delay to the giant is a
# delay to the build, and one to wide.bst (which tail does not wait on) is not.
kind: cmake
depends:
- filename: toolchain.bst
  type: build
- filename: giant.bst
  type: build
sources:
- kind: local
  path: files/gen/cmake
variables:
  generator: Unix Makefiles
config:
  configure-commands:
  - sh generate.sh tail 8 1800
  - |
    %{cmake}
