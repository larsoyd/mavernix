#pragma once

#include <gdk/gdk.h>

#include "smooth-label.h"

// most screens are red to blue, so one that cannot say is taken for that
static inline int label_subpixels(GdkSubpixelLayout layout)
{
    switch (layout)
    {
    case GDK_SUBPIXEL_LAYOUT_HORIZONTAL_BGR:
        return SMOOTH_LABEL_BGR;
    case GDK_SUBPIXEL_LAYOUT_NONE:
    case GDK_SUBPIXEL_LAYOUT_VERTICAL_RGB:
    case GDK_SUBPIXEL_LAYOUT_VERTICAL_BGR:
        return SMOOTH_LABEL_GREY;
    default:
        return SMOOTH_LABEL_RGB;
    }
}
