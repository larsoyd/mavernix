#pragma once

#include <cairo.h>
#include <pango/pango.h>

#ifdef __cplusplus
extern "C" {
#endif

// the order of a screen's subpixels from left to right, grey when they are not side by side
enum
{
    SMOOTH_LABEL_RGB,
    SMOOTH_LABEL_BGR,
    SMOOTH_LABEL_GREY,
};

typedef struct
{
    double red, green, blue, alpha;
} smooth_label_color_t;

// letters run from top to bottom, over a copy in shadow that lies drop rows lower
typedef struct
{
    smooth_label_color_t top, bottom, shadow;
    int drop;
} smooth_label_look_t;

typedef struct smooth_label_line smooth_label_line_t;

// the line of a one line layout as os x 10.9 draws labels, stems widened when grown,
// NULL for several lines, a glyph without an outline or letters with a look of their own
smooth_label_line_t *smooth_label_line_new(PangoLayout *layout, double device_scale, int subpixels, int grown);

// mixes the line into target, pen at x and baseline on a row in device pixels, inside clip if given,
// 0 with nothing drawn when the target's pixels cannot be read
int smooth_label_line_paint(const smooth_label_line_t *line, cairo_surface_t *target, int x, int baseline,
    const cairo_rectangle_int_t *clip, const smooth_label_look_t *look);

void smooth_label_line_free(smooth_label_line_t *line);

#ifdef __cplusplus
}
#endif
