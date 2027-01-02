#include "warp-geometry.hpp"

#include <algorithm>
#include <cmath>

namespace warp
{
namespace
{
double clamp_share(double value)
{
    return std::clamp(value, 0.0, 1.0);
}

double mix(double from, double to, double share)
{
    return from + (to - from) * share;
}

/**
 * How long a movement over `distance` pixels takes, in relative units; the
 * whole effect is later fitted into the theme's duration.
 */
double movement_length(double distance)
{
    const double units_per_step = 50.0;
    return units_per_step * std::trunc(std::log(1.0 + 0.5 * std::abs(distance)));
}
}

double ease(double share)
{
    return 0.5 - 0.5 * std::cos(M_PI * clamp_share(share));
}

std::vector<row_t> genie_rows(const box_t& window, const box_t& icon, double progress,
    double row_step)
{
    // Two overlapping movements: a funnel from the window's top down to the
    // icon deepens, and the window slides down through it. The slide is
    // delayed so the window's lower edge reaches the icon just as the funnel
    // is at full depth.
    const double travel = icon.y - window.y;
    const double left_shift  = icon.x - window.x;
    const double right_shift = (icon.x + icon.width) - (window.x + window.width);
    if (travel <= 0)
    {
        // The funnel only works for an icon below the window.
        return scale_rows(window, icon, progress);
    }

    // A window that reaches below the icon's top is first lifted clear of it.
    const double overlap = std::min(0.0, icon.y - (window.y + window.height));

    const double funnel_length = movement_length(
        std::max(std::abs(2.0 * overlap), (std::abs(left_shift) + std::abs(right_shift)) / 8.0));
    const double slide_length = movement_length(travel);

    // When the window's lower edge reaches the icon: the inverse of ease().
    const double gap_share = clamp_share(std::abs(travel - window.height) / travel);
    const double arrival = slide_length * std::acos(1.0 - 2.0 * gap_share) / M_PI;

    const double funnel_time = std::max(funnel_length, arrival);
    const double slide_delay = std::max(0.0, funnel_length - arrival);
    const double total_time  = slide_length + slide_delay;
    const double now = clamp_share(progress) * total_time;

    const double funnel_depth = (funnel_time > 0) ? ease(now / funnel_time) : 1.0;
    const double slid = (slide_length > 0) ? ease((now - slide_delay) / slide_length) : 1.0;

    // No shift at the funnel's top, the full shift at the icon, eased between.
    const double funnel_top = window.y + overlap * funnel_depth;
    const double funnel_height = std::trunc(travel + 0.5);
    auto shift_at = [&] (double y, double full_shift)
    {
        return full_shift * funnel_depth * ease((y - funnel_top) / funnel_height);
    };

    // Whatever would reach below the icon is cut off.
    const double picture_top = window.y + overlap * funnel_depth + travel * slid;
    const double visible_bottom = std::min(picture_top + window.height, icon.y + icon.height);

    std::vector<row_t> rows;
    if (picture_top >= visible_bottom)
    {
        return rows;
    }

    auto add_row = [&] (double y)
    {
        rows.push_back({
            y,
            window.x + shift_at(y, left_shift),
            window.x + window.width + shift_at(y, right_shift),
            (y - picture_top) / window.height,
        });
    };

    for (double y = picture_top; y < visible_bottom; y += row_step)
    {
        add_row(y);
    }
    add_row(visible_bottom);
    return rows;
}

namespace
{
// on its side, a funnel to the right runs down, one to the left runs down mirrored
box_t turned(const box_t& box, toward_t toward)
{
    const double along = toward == toward_t::left ? -(box.x + box.width) : box.x;
    return {box.y, along, box.height, box.width};
}
} // namespace

shape_t genie_shape(const box_t& window, const box_t& icon, double progress, double row_step, toward_t toward)
{
    if (toward == toward_t::below)
    {
        return {genie_rows(window, icon, progress, row_step), false};
    }
    std::vector<row_t> cuts = genie_rows(turned(window, toward), turned(icon, toward), progress, row_step);
    // turned, a row's y is the cut's x and its left and right are the cut's top and bottom
    if (toward == toward_t::left)
    {
        for (row_t& cut : cuts)
        {
            cut.y = -cut.y;
            cut.picture_height = 1.0 - cut.picture_height;
        }
    }
    return {cuts, true};
}

shape_t scale_shape(const box_t& window, const box_t& icon, double progress)
{
    return {scale_rows(window, icon, progress), false};
}

mesh_t suck_mesh(const box_t& window, const box_t& icon, double progress)
{
    const double cell = 70.0;
    const int most_cells = 19;
    const int across = std::clamp(int(window.width / cell), 1, most_cells);
    const int down = std::clamp(int(window.height / cell), 1, most_cells);

    const auto place_in = [](const box_t& box, double share_x, double share_y) {
        return mesh_point_t{box.x + share_x * box.width, box.y + share_y * box.height, share_x, share_y};
    };
    const auto way = [&](double share_x, double share_y) {
        const mesh_point_t from = place_in(window, share_x, share_y);
        const mesh_point_t to = place_in(icon, share_x, share_y);
        return std::hypot(to.x - from.x, to.y - from.y);
    };
    // the farthest point is one of the corners
    const double flown = ease(progress) * std::max({way(0, 0), way(1, 0), way(0, 1), way(1, 1)});

    mesh_t mesh{across + 1, down + 1, {}};
    mesh.points.reserve(size_t(mesh.columns * mesh.rows));
    for (int row = 0; row < mesh.rows; row++)
    {
        for (int column = 0; column < mesh.columns; column++)
        {
            mesh_point_t point = place_in(window, double(column) / across, double(row) / down);
            const mesh_point_t home = place_in(icon, point.picture_x, point.picture_y);
            const double length = way(point.picture_x, point.picture_y);
            const double share = length > 0 ? std::min(1.0, flown / length) : 1.0;
            point.x = mix(point.x, home.x, share);
            point.y = mix(point.y, home.y, share);
            mesh.points.push_back(point);
        }
    }
    return mesh;
}

std::vector<row_t> scale_rows(const box_t& window, const box_t& icon, double progress)
{
    const double moved = ease(progress);
    const double top    = mix(window.y, icon.y, moved);
    const double bottom = mix(window.y + window.height, icon.y + icon.height, moved);
    const double left   = mix(window.x, icon.x, moved);
    const double right  = mix(window.x + window.width, icon.x + icon.width, moved);

    return {
        {top, left, right, 0.0},
        {bottom, left, right, 1.0},
    };
}
}
