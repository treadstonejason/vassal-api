#!/bin/bash
# build.sh name ... : src/name.cpp -> name; name.dll / name.so: a library
#   bash build.sh web : the game page's engine (web.cpp compiled to WebAssembly) -> ../web/engine.js
#   bash build.sh lib (WIN=1 for Windows) : the same engine as a library for the VASSAL sidecar -> ../python/general/
#   WIN=1 bash build.sh match tune check : Windows programs (name.exe), from Linux with MinGW-w64
#   (g++-mingw-w64-x86-64-posix) or on Windows with MSYS2's g++; they run on every PC since about 2015.
# CPU=x86-64-v3 for a Linux file that runs on every PC since about 2015 (default: this machine's).
cd "$(dirname "$0")/src"
F="-std=c++20 -O2 -fno-math-errno -fno-trapping-math -ffp-contract=off -Wall -Wextra"
if [ "$1" = "web" ]; then                # the game page's engine: ../web/engine.js (needs emscripten's emcc)
  emcc -std=c++20 -O2 -fexceptions -ffp-contract=off web.cpp -o ../../web/engine.js -s SINGLE_FILE=1 -s MODULARIZE=1 \
    -s EXPORT_NAME=RedsEngine -s ALLOW_MEMORY_GROWTH=1 -s ENVIRONMENT=worker,node -s "EXPORTED_FUNCTIONS=['_reds_step','_reds_data','_reds_set_judge','_malloc','_free']" \
    -s "EXPORTED_RUNTIME_METHODS=['cwrap','HEAPF32']" -s TOTAL_STACK=8388608 2>&1 | grep -E "error|warning" | head -30
  exit
fi
if [ "$1" = "lib" ]; then                # the engine library the VASSAL sidecar uses: ../python/general/reds_general.so,
  F2="-std=c++20 -O2 -fno-math-errno -fno-trapping-math -ffp-contract=off -Wall -Wextra"   # and with WIN=1 the Windows .dll
  if [ -n "$WIN" ]; then
    $(command -v x86_64-w64-mingw32-g++-posix || command -v g++) $F2 -march=x86-64-v2 -DREDS_LIBRARY -static -shared web.cpp -o ../../python/general/reds_general.dll 2>&1 | grep -E "error|warning" | head -30
  else
    g++ $F2 -march=x86-64-v2 -DREDS_LIBRARY -fPIC -shared web.cpp -o ../../python/general/reds_general.so 2>&1 | grep -E "error|warning" | head -30
  fi
  exit
fi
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
