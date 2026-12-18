# The same pinned gcc/cmake/make sysroot as 05-17 (stage_cpp_toolchain.sh clones it here).
# recc.bst's closure shares its glibc/bash store paths, byte for byte.
kind: import
sources:
- kind: local
  path: files/toolchain
public:
  bst:
    overlap-whitelist:
    - /nix/**
