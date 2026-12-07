# UX-1970: recc's pinned closure at its /nix/store paths and /usr/bin/recc,
# staged by stage_cpp_toolchain.sh (tools/nix_buildbox.py's RECC_PINS).
# It shares glibc/bash store paths with toolchain.bst, byte for byte.
kind: import
sources:
- kind: local
  path: files/recc
public:
  bst:
    overlap-whitelist:
    - /nix/**
