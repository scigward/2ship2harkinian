#pragma once

#include <atomic>
#include <string>
#include <vector>

#ifdef _WIN32
std::string Pick3dsRom();
std::string PickTextureFolder();

// Runs mm3d/tools/make_mod.py next to the game. Returns an empty text, or the reason why it stopped.
std::string RunConverter(const std::string& installPath, const std::vector<std::string>& args,
                         std::atomic<size_t>& done, std::atomic<size_t>& total);
#endif
