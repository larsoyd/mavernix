// the shapes a window takes into its icon: rows from its top down for genie and scale, a mesh for suck

#pragma once

#include <vector>

namespace warp
{
/** Logical pixels, y downwards. */
struct box_t
{
    double x, y, width, height;
};

/** One horizontal cut through the warped window. */
struct row_t
{
    double y;
    double left_x;
    double right_x;
    // Which part of the picture it shows: 0 top edge, 1 bottom edge.
    double picture_height;
};

/** Slow, fast, slow; 0..1 in and out. */
double ease(double share);

/**
 * The genie shape at `progress` (0: the window as it is, 1: inside the icon)
 * for an icon below the window. An empty list means nothing is visible.
 */
std::vector<row_t> genie_rows(const box_t& window, const box_t& icon, double progress,
    double row_step);

/** The scale shape at `progress`: two rows, top and bottom. */
std::vector<row_t> scale_rows(const box_t& window, const box_t& icon, double progress);

// where the dock's icon lies from the window, below it or beside a side dock
enum class toward_t
{
    below,
    left,
    right,
};

// rows, or upright cuts whose y is their x, left and right their top and bottom
// and picture height their share from the picture's left edge
struct shape_t
{
    std::vector<row_t> rows;
    bool columns = false;
};

// the genie towards a dock on the window's toward side
shape_t genie_shape(const box_t& window, const box_t& icon, double progress, double row_step, toward_t toward);

// the scale shape, the same towards any side
shape_t scale_shape(const box_t& window, const box_t& icon, double progress);

// a point of the window, and which part of the picture it holds, 0 to 1 from its left and top
struct mesh_point_t
{
    double x, y;
    double picture_x, picture_y;
};

// points in rows from the top, each as many as there are columns
struct mesh_t
{
    int columns = 0;
    int rows = 0;
    std::vector<mesh_point_t> points;
};

// every point flies straight to its place in the icon, all at one speed, so the near side is in first
mesh_t suck_mesh(const box_t& window, const box_t& icon, double progress);
}
