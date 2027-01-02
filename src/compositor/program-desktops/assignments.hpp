#pragma once

#include <map>
#include <string>
#include <vector>

// which desktop each program's windows open on, and where its next ones are
namespace program_desktops
{
// desktops count from 1 in the settings
const int EVERY_DESKTOP = 0;
using assignments_t = std::map<std::string, int>;

// "APP_ID=all APP_ID=2", the ids percent encoded, what cannot be read is left out
assignments_t read_assignments(const std::string& text);

// the nearest desktop after the current one that holds a window, round the end, -1 for none
int next_desktop(const std::vector<int>& windows, int current);
} // namespace program_desktops
