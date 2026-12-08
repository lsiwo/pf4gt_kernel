// SPDX-License-Identifier: Apache-2.0
#include "inference.h"
#include <iostream>
#include <string>
int main(int argc, char **argv) {
    if (argc != 2) {
        std::cerr << "ReAssist: usage: reassist /absolute/local/model.gguf; prompt via stdin\n";
        return 2;
    }
    std::string prompt;
    for (char c; std::cin.get(c) && c != '\n';) {
        if (c == '\0' || prompt.size() >= 4096) return 2;
        prompt.push_back(c);
    }
    return reassist_generate(argv[1],prompt,std::cout,std::cerr);
}
