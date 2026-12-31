#pragma once

#include <memory>

#include <wayfire/object.hpp>
#include <wayfire/option-wrapper.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util/duration.hpp>

namespace wf
{
// on a window that keeps room around itself while tiled, games and listed apps get none
struct gapped_view_t : public wf::custom_data_t
{
    int px = 0;
};

// on core while window-gaps runs, the room a tile keeps before any exception
struct window_gaps_t : public wf::custom_data_t
{
    int px = 0;
};

// on a tile that keeps its place in the room when the room changes
struct placed_tile_t : public wf::custom_data_t
{
    // none on a zone, which the zone picker keeps in its room itself
    int slot = 0;
    // the screen's size when the window was last put there, its place is in those terms
    wf::dimensions_t screen;
    // the box it was given, without its gap and as on the desktop shown, and the room that box lies in
    // the window's own size will not do, a terminal takes whole letters only
    wf::geometry_t box;
    wf::geometry_t room;
};

// how a tile follows its room, as long and on the same curve as the dock slides
inline wf::option_sptr_t<wf::animation_description_t> room_motion()
{
    static const auto motion = std::make_shared<wf::config::option_t<wf::animation_description_t>>("room_motion",
        wf::option_type::from_string<wf::animation_description_t>("240ms cubic-bezier 0.37 0 0.63 1").value());
    return motion;
}

// emitted on core when windows gained, lost or changed their room
struct window_gaps_changed_signal
{};

inline int gap_of(wf::object_base_t& view)
{
    auto gapped = view.get_data<gapped_view_t>();
    return gapped ? gapped->px : 0;
}

inline int gap_of(wayfire_toplevel_view view)
{
    return gap_of(*view);
}
} // namespace wf
