#!/bin/bash
# build.sh name ... : src/name.cpp -> name; name.dll / name.so: a library
#   WIN=1 bash build.sh match tune check : Windows programs (name.exe), from Linux with MinGW-w64
#   (g++-mingw-w64-x86-64-posix) or on Windows with MSYS2's g++; they run on every PC since about 2015.
# CPU=x86-64-v3 for a Linux file that runs on every PC since about 2015 (default: this machine's).
cd "$(dirname "$0")/src"
F="-std=c++20 -O2 -fno-math-errno -fno-trapping-math -ffp-contract=off -Wall -Wextra"
if [ -n "$WIN" ]; then
  CXX=$(command -v x86_64-w64-mingw32-g++-posix || command -v g++)
  F="$F -march=${CPU:-x86-64-v3} -static"
  for x in "$@"; do
    case $x in *.dll) $CXX $F -shared ${x%.dll}.cpp -o ../$x;; *) $CXX $F ${x%.exe}.cpp -o ../${x%.exe}.exe;; esac 2>&1 | grep -E "error|warning|undefined" | head -30
  done
  exit
fi
F="$F -march=${CPU:-native}"
for x in "$@"; do
  case $x in
    *.so) g++ $F -fPIC -shared ${x%.so}.cpp -o ../$x;;
    *)    g++ $F $x.cpp -o ../$x;;
  esac 2>&1 | grep -E "error|warning|undefined" | head -30
done
