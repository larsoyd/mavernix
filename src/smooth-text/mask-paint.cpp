#include "mask-paint.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>

namespace themed
{
namespace
{
// the gradient lies over the glyphs' boxes, made in 8 bit steps as a bitmap pattern would be
smooth_label_color_t row_color(const smooth_label_look_t& look, const glyph_mask_t& mask, int y)
{
    const double span = mask.bounds_bottom - mask.bounds_top;
    const double t    = (span > 0) ? std::clamp((y + 0.5 - mask.bounds_top) / span, 0.0, 1.0) : 0.0;
    auto step = [t] (double a, double b) { return std::round((a + (b - a) * t) * 255) / 255; };
    const smooth_label_color_t& a = look.top;
    const smooth_label_color_t& b = look.bottom;
    return {step(a.red, b.red), step(a.green, b.green), step(a.blue, b.blue), step(a.alpha, b.alpha)};
}

// mixes in gamma 2 under the letters' coverage, then by the colour's own alpha in a straight line
void blend(unsigned char *pixel, bool opaque, const glyph_mask_t& mask, int mx, int my,
    const smooth_label_color_t& color)
{
    const double coverage_red = mask.at(mx, my, 0), coverage_green = mask.at(mx, my, 1),
        coverage_blue = mask.at(mx, my, 2);
    if ((coverage_red == 0) && (coverage_green == 0) && (coverage_blue == 0))
    {
        return;
    }

    uint32_t& value = *reinterpret_cast<uint32_t*>(pixel);
    const double alpha = opaque ? 1.0 : (value >> 24) / 255.0;
    const double source[3] = {color.red, color.green, color.blue};
    const double coverage[3] = {coverage_red, coverage_green, coverage_blue};
    const int shifts[3] = {16, 8, 0};
    const double reach = color.alpha * (coverage_red + coverage_green + coverage_blue) / 3;
    const double alpha_out = alpha + (1 - alpha) * reach;
    uint32_t out = uint32_t(std::lround(alpha_out * 255)) << 24;
    for (int channel = 0; channel < 3; channel++)
    {
        const double d = (alpha > 0) ? ((value >> shifts[channel]) & 255) / 255.0 / alpha : 0.0;
        const double w = coverage[channel], s = source[channel];
        const double mixed = d + (std::sqrt(w * s * s + (1 - w) * d * d) - d) * color.alpha;
        out |= uint32_t(std::lround(std::clamp(mixed * alpha_out, 0.0, 1.0) * 255)) << shifts[channel];
    }
    value = out;
}
} // anonymous namespace

bool paint_mask(cairo_surface_t *target, const glyph_mask_t& mask, int left, int top,
    const cairo_rectangle_int_t& clip, const smooth_label_look_t& look)
{
    // anything but an image has no format
    const cairo_format_t format = cairo_image_surface_get_format(target);
    if ((format != CAIRO_FORMAT_ARGB32) && (format != CAIRO_FORMAT_RGB24))
    {
        return false;
    }

    cairo_surface_flush(target);
    unsigned char *data = cairo_image_surface_get_data(target);
    const int stride    = cairo_image_surface_get_stride(target);
    const int x0 = std::max({clip.x, 0, left});
    const int x1 = std::min({clip.x + clip.width, cairo_image_surface_get_width(target), left + mask.width});
    const int y0 = std::max(clip.y, 0);
    const int y1 = std::min(clip.y + clip.height, cairo_image_surface_get_height(target));
    if ((x0 >= x1) || (y0 >= y1))
    {
        return true;
    }
    auto each_pixel = [&] (int drop, auto&& paint)
    {
        for (int y = std::max(y0, top + drop); y < std::min(y1, top + drop + mask.height); y++)
        {
            for (int x = x0; x < x1; x++)
            {
                paint(data + y * stride + x * 4, x - left, y - top - drop);
            }
        }
    };

    const bool opaque = format == CAIRO_FORMAT_RGB24;
    if (look.shadow.alpha > 0)
    {
        each_pixel(look.drop, [&] (unsigned char *pixel, int x, int y)
        {
            blend(pixel, opaque, mask, x, y, look.shadow);
        });
    }

    each_pixel(0, [&] (unsigned char *pixel, int x, int y)
    {
        blend(pixel, opaque, mask, x, y, row_color(look, mask, y));
    });
    cairo_surface_mark_dirty_rectangle(target, x0, y0, x1 - x0, y1 - y0);
    return true;
}
}
