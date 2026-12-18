// dlltest.exe <dll> <judge.bin> <request.txt>: loads the Reds general as the AI program does on
// Windows, gives it the judge, answers one request and prints the answer.
#include <windows.h>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <sstream>
#include <vector>
typedef const char* (*step_t)(const char*);
typedef int (*judge_t)(const float*, int);
int main(int argc, char** argv) {
    if (argc < 4) { std::puts("usage: dlltest <dll> <judge> <request>"); return 2; }
    HMODULE h = LoadLibraryA(argv[1]);
    if (!h) { std::printf("LoadLibrary failed: %lu\n", GetLastError()); return 1; }
    auto step = (step_t)GetProcAddress(h, "reds_step");
    auto setj = (judge_t)GetProcAddress(h, "reds_set_judge");
    auto data = (const char* (*)())GetProcAddress(h, "reds_data");
    if (!step || !setj || !data) { std::puts("missing export"); return 1; }
    std::ifstream jf(argv[2], std::ios::binary);
    std::vector<char> raw((std::istreambuf_iterator<char>(jf)), std::istreambuf_iterator<char>());
    int ok = setj(reinterpret_cast<const float*>(raw.data()), int(raw.size() / 4));
    std::fprintf(stderr, "judge loaded: %d, data %zu bytes\n", ok, std::strlen(data()));
    std::ifstream rf(argv[3]);
    std::stringstream ss; ss << rf.rdbuf();
    const char* out = step(ss.str().c_str());
    std::fwrite(out, 1, std::strlen(out), stdout);
    return 0;
}
