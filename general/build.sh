#!/bin/bash
# build.sh name ... : name.cpp -> name.exe; name.dll: name.cpp -> name.dll; name.so (Linux): name.cpp -> name.so
cd "$(dirname "$0")/src"
F="-std=c++20 -O3 -march=${CPU:-native} -fno-math-errno -fno-trapping-math -static -Wall -Wextra"
for x in "$@"; do
  case $x in *.dll) g++ $F -shared ${x%.dll}.cpp -o ../$x;; *.so) g++ ${F/-static/} -fPIC -shared ${x%.so}.cpp -o ../$x;; *) g++ $F $x.cpp -o ../$x.exe;; esac 2>&1 | grep -E "error|warning|undefined" | head -20
done
