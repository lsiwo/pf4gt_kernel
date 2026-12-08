// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <iosfwd>
#include <functional>
#include <cstdint>
#include <string>
int reassist_generate(const std::string &model_path, const std::string &prompt,
                      std::ostream &output, std::ostream &diagnostics,
                      int threads=2, int max_tokens=32,
                      const std::function<bool()> &cancelled={},
                      const std::function<void(int64_t)> &decode_duration={});
