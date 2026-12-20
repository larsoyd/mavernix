#pragma once

#include <algorithm>

namespace themed
{
struct pixel_box_t
{
    int x = 0, y = 0, width = 0, height = 0;
};

inline bool operator ==(const pixel_box_t& a, const pixel_box_t& b)
{
    return (a.x == b.x) && (a.y == b.y) && (a.width == b.width) && (a.height == b.height);
}

// what a neighbour leaves of a bar, since each is snapped to whole screen pixels on its own
inline pixel_box_t uncovered(pixel_box_t bar, const pixel_box_t& neighbour)
{
    const int left = std::max(bar.x, neighbour.x), top = std::max(bar.y, neighbour.y);
    const int right  = std::min(bar.x + bar.width, neighbour.x + neighbour.width);
    const int bottom = std::min(bar.y + bar.height, neighbour.y + neighbour.height);
    if ((right <= left) || (bottom <= top))
    {
        return bar;
    }

    if ((left == bar.x) && (right == bar.x + bar.width))
    {
        bar.height -= bottom - top;
        bar.y += (top == bar.y) ? bottom - top : 0;
    } else if ((top == bar.y) && (bottom == bar.y + bar.height))
    {
        bar.width -= right - left;
        bar.x += (left == bar.x) ? right - left : 0;
    }

    return bar;
}
}
