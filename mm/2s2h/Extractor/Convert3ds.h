#pragma once

#include <atomic>
#include <string>
#include <vector>

std::string Pick3dsRom();
std::string PickTextureFolder();

// Returns an empty text, or the reason why it stopped
std::string RunConverter(const std::string& installPath, const std::string& dataPath, const std::vector<std::string>& args,
                         std::atomic<size_t>& done, std::atomic<size_t>& total);
