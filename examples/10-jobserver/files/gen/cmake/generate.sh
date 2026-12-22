#!/bin/sh
# UX-848: same generation as ../autotools/generate.sh (see its header) -
# $1 must be a valid C identifier (e.g. `mod_c`, not `mod-c`) - emitting
# a CMakeLists.txt instead of a Makefile. This pair's `kind: cmake`
# elements build with cmake's own already-safe JOBS nocache declaration
# (cmake.yaml) rather than MAKEFLAGS.
set -eu

NAME="$1"
COUNT="${2:-64}"
LINES="${3:-1800}"
WORK="${4:-lines}"  # `cxx`: C++ at -O2, LINES unused (UX-2501)

if [ "$WORK" = cxx ]; then  # templates, containers and a regex at -O2: seconds of cc1plus a unit
  LANGS="C CXX"
  printf '%s' '#include <algorithm>
#include <map>
#include <regex>
#include <string>
#include <unordered_map>
#include <vector>
template <int N> struct Rec {
  std::string name; std::vector<int> v;
  bool operator<(const Rec &o) const { return name < o.name; }
};
template <int N> unsigned work(unsigned x) {
  std::map<std::string, std::vector<Rec<N>>> groups;
  std::unordered_map<std::string, Rec<N>> seen;
  static const std::regex re("([a-z]+)([0-9]+)");
  for (unsigned i = 0; i < x % 7 + N; ++i) {
    Rec<N> r{"k" + std::to_string(i * x), {int(i), N}};
    std::smatch s;
    if (std::regex_match(r.name, s, re)) groups[s[1]].push_back(r);
    seen.emplace(r.name, r);
  }
  for (auto &g : groups) { std::sort(g.second.begin(), g.second.end()); x += g.second.size(); }
  return x + seen.size();
}
' > body.h
else
  LANGS=C
  # The body is written once, 100 lines a write, and every unit includes it: one write a line was one round trip
  # through the sandbox's FUSE a line, 54 of a 70 s giant on a 5950X (UX-2501).
  {
    j=0 chunk=
    while [ "$j" -lt "$LINES" ]; do
      chunk="$chunk  x = x * 1664525u + 1013904223u + UNIT + ${j}u;
"
      j=$((j + 1))
      [ $((j % 100)) -ne 0 ] || { printf '%s' "$chunk"; chunk=; }
    done
    printf '%s' "$chunk"
  } > body.h
fi

i=0
while [ "$i" -lt "$COUNT" ]; do
  n=$(printf '%02d' "$i")
  if [ "$WORK" = cxx ]; then
    printf '#include "body.h"\nextern "C" unsigned int %s_probe_%s(unsigned int x) { return work<%s>(work<%s>(x)); }\n' \
      "$NAME" "$n" "$((2 * i + 1))" "$((2 * i + 2))" > "unit_${n}.cpp"
  else
    printf '#include "%s.h"\n#define UNIT %su\nunsigned int %s_probe_%s(unsigned int x) {\n#include "body.h"\n  return x;\n}\n' \
      "$NAME" "$i" "$NAME" "$n" > "unit_${n}.c"
  fi
  i=$((i + 1))
done

{
  printf '#ifndef %s_H\n#define %s_H\n' "$NAME" "$NAME"
  i=0
  while [ "$i" -lt "$COUNT" ]; do
    n=$(printf '%02d' "$i")
    printf 'unsigned int %s_probe_%s(unsigned int x);\n' "$NAME" "$n"
    i=$((i + 1))
  done
  printf '#endif\n'
} > "${NAME}.h"

{
  printf '#include <stdio.h>\n#include "%s.h"\n\n' "$NAME"
  printf 'int main(void) {\n  unsigned int acc = 0;\n'
  i=0
  while [ "$i" -lt "$COUNT" ]; do
    n=$(printf '%02d' "$i")
    printf '  acc += %s_probe_%s(acc + %su);\n' "$NAME" "$n" "$i"
    i=$((i + 1))
  done
  printf '  printf("%%u\\n", acc);\n  return 0;\n}\n'
} > main.c

{
  printf 'cmake_minimum_required(VERSION 3.10)\n'
  printf 'project(%s %s)\nset(CMAKE_CXX_FLAGS "-O2")\n' "$NAME" "$LANGS"
  printf 'file(GLOB SOURCES "*.c" "*.cpp")\n'
  printf 'add_executable(%s ${SOURCES})\n' "$NAME"
  printf 'install(TARGETS %s RUNTIME DESTINATION bin)\n' "$NAME"
} > CMakeLists.txt
