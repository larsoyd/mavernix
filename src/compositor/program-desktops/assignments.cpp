#include "assignments.hpp"

#include <charconv>
#include <optional>
#include <sstream>

namespace program_desktops
{
static std::optional<std::string> decoded(const std::string& text)
{
    std::string result;
    for (size_t at = 0; at < text.size(); ++at)
    {
        if (text[at] != '%')
        {
            result += text[at];
            continue;
        }
        unsigned value = 0;
        const char *first = text.data() + at + 1;
        if (at + 2 >= text.size() || std::from_chars(first, first + 2, value, 16).ptr != first + 2)
        {
            return {};
        }
        result += char(value);
        at += 2;
    }
    return result;
}

assignments_t read_assignments(const std::string& text)
{
    assignments_t read;
    std::istringstream words(text);
    std::string word;
    while (words >> word)
    {
        const size_t sign = word.find('=');
        const auto id = decoded(word.substr(0, sign));
        if (sign == std::string::npos || !id || id->empty())
        {
            continue;
        }
        const std::string place = word.substr(sign + 1);
        int number = EVERY_DESKTOP;
        const auto [end, problem] = std::from_chars(place.data(), place.data() + place.size(), number);
        if (place == "all" || (problem == std::errc() && end == place.data() + place.size() && number > 0))
        {
            read[*id] = number;
        }
    }
    return read;
}

int next_desktop(const std::vector<int>& windows, int current)
{
    int nearest = -1;
    for (const int desktop : windows)
    {
        // those to the left count after all those to the right
        const auto after = [current] (int place) { return std::pair(place < current, place); };
        if (desktop != current && (nearest < 0 || after(desktop) < after(nearest)))
        {
            nearest = desktop;
        }
    }
    return nearest;
}
} // namespace program_desktops
