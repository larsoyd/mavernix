#pragma once

#include <cstdint>

namespace themed
{
// flush tiles drop corner rounding unless the user asked to keep it
inline bool square_tiled_corners(uint32_t tiled_edges, int gap_px, bool round_tiled)
{
    return !round_tiled && (tiled_edges != 0) && (gap_px <= 0);
}
}
