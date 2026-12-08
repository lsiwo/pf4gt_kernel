// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <iosfwd>
#include <string>
int reassist_generate(const std::string &model_path, const std::string &prompt,
                      std::ostream &output, std::ostream &diagnostics);
