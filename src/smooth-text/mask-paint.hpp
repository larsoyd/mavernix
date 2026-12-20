#pragma once

#include <cairo.h>

#include "glyph-raster.hpp"
#include "smooth-label.h"

namespace themed
{
// mixes mask into target with its first pixel at left and top, inside clip,
// false with nothing drawn when the target's pixels cannot be read
bool paint_mask(cairo_surface_t *target, const glyph_mask_t& mask, int left, int top,
    const cairo_rectangle_int_t& clip, const smooth_label_look_t& look);
}
