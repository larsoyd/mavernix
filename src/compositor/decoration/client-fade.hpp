#pragma once

#include <memory>
#include <vector>

#include <wayfire/object.hpp>
#include <wayfire/render.hpp>
#include <wayfire/scene-render.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>
#include <wayfire/util/duration.hpp>

namespace wf
{
class client_fade_overlay_t;

// on a focus change the old top of the window fades out over the rows its program redraws
class client_fade_t : public wf::custom_data_t
{
  public:
    explicit client_fade_t(wayfire_toplevel_view view);
    ~client_fade_t();

    // logical pixels
    static constexpr int MOST_ROWS = 200;
    static constexpr int WAIT_MS = 150;

    // first changed row and band height, changes less than max_gap rows apart join one band
    static std::pair<int, int> changed_band(const std::vector<uint8_t>& before,
        const std::vector<uint8_t>& after, int stride, int from, int end, int max_gap);

  private:
    wayfire_toplevel_view view;
    std::shared_ptr<client_fade_overlay_t> overlay;
    // made anew per focus change so a theme change counts
    std::shared_ptr<wf::config::option_t<int>> fade_length;
    // on every surface of the window, a program may draw in a subsurface and leave the main one alone
    wf::signal::connection_t<wf::scene::node_damage_signal> on_redraw;
    wf::wl_timer<false> wait_ends;
    wf::wl_idle_call after_redraw;
    wf::wl_idle_call next_frame;
    int64_t waiting_since = 0;
    int redraws = 0;
    bool waiting = false;
    bool faded = false;

    wf::signal::connection_t<wf::view_activated_state_signal> on_activated;
    // a new size or place inside the window would no longer match the picture
    wf::signal::connection_t<wf::view_geometry_changed_signal> on_geometry;

    void focus_changed();
    void client_drew();
    void stop_waiting();
    template<class Test>
    void drop_bands(Test test);
    void step();
    void end(const char *result);
    bool wanted() const;
};
}
