#include "smooth-label.h"

#include <cmath>
#include <utility>

#include "mask-paint.hpp"

namespace
{
// pixels kept around the line for the filter's reach and the widened stems
constexpr int MARGIN = 3;
// letters sit this far right of a pen on a whole pixel
constexpr double PEN_SHIFT = 0.125;
constexpr cairo_rectangle_int_t EVERYWHERE = {-(1 << 28), -(1 << 28), 1 << 29, 1 << 29};

// no letter asks for more than its face, its spacing and a line under it
bool plain(PangoLayoutLine *line)
{
    for (GSList *item = line->runs; item; item = item->next)
    {
        auto run = static_cast<PangoGlyphItem*>(item->data);
        for (GSList *entry = run->item->analysis.extra_attrs; entry; entry = entry->next)
        {
            auto attribute = static_cast<PangoAttribute*>(entry->data);
            switch (attribute->klass->type)
            {
              case PANGO_ATTR_UNDERLINE:
              {
                const int kind = reinterpret_cast<PangoAttrInt*>(attribute)->value;
                if ((kind != PANGO_UNDERLINE_NONE) && (kind != PANGO_UNDERLINE_SINGLE) && (kind != PANGO_UNDERLINE_LOW))
                {
                    return false;
                }
                break;
              }

              case PANGO_ATTR_LETTER_SPACING:
              case PANGO_ATTR_FONT_FEATURES:
              case PANGO_ATTR_ALLOW_BREAKS:
              case PANGO_ATTR_INSERT_HYPHENS:
              case PANGO_ATTR_SHOW:
                break;

              default:
                return false;
            }
        }
    }
    return true;
}
}

struct smooth_label_line
{
    themed::glyph_mask_t mask;
    int baseline;
};

smooth_label_line_t *smooth_label_line_new(PangoLayout *layout, double scale, int subpixels, int grown)
{
    PangoLayoutLine *line = pango_layout_get_line_readonly(layout, 0);
    if ((pango_layout_get_line_count(layout) != 1) || !plain(line))
    {
        return nullptr;
    }

    PangoRectangle logical;
    pango_layout_line_get_extents(line, nullptr, &logical);
    const double pixel = scale / PANGO_SCALE;
    const int baseline = MARGIN + int(std::ceil(PANGO_ASCENT(logical) * pixel));
    const int width    = int(std::ceil(logical.width * pixel)) + 2 * MARGIN;
    const int height   = baseline + int(std::ceil(PANGO_DESCENT(logical) * pixel)) + MARGIN;
    const themed::mask_kind_t kind = (subpixels == SMOOTH_LABEL_RGB) ? themed::mask_kind_t::RGB :
        (subpixels == SMOOTH_LABEL_BGR) ? themed::mask_kind_t::BGR : themed::mask_kind_t::GREY;
    themed::glyph_mask_t mask = themed::rasterize_line(layout, scale, MARGIN + PEN_SHIFT, baseline, width, height,
        kind, grown);
    if (mask.missing_outline)
    {
        return nullptr;
    }
    return new smooth_label_line{std::move(mask), baseline};
}

int smooth_label_line_paint(const smooth_label_line_t *line, cairo_surface_t *target, int x, int baseline,
    const cairo_rectangle_int_t *clip, const smooth_label_look_t *look)
{
    return themed::paint_mask(target, line->mask, x - MARGIN, baseline - line->baseline, clip ? *clip : EVERYWHERE,
        *look);
}

void smooth_label_line_free(smooth_label_line_t *line)
{
    delete line;
}
