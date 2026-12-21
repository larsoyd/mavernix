#ifndef DECO_SUBSURFACE_HPP
#define DECO_SUBSURFACE_HPP

#include "wayfire/object.hpp"
#include "wayfire/toplevel.hpp"
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>

#include "corner-clip.hpp"

class simple_decoration_node_t;
namespace wf
{
/**
 * A decorator object attached as custom data to a toplevel object.
 */
class simple_decorator_t : public wf::custom_data_t
{
    wayfire_toplevel_view view;
    // For the destructor: a transaction can keep the toplevel (and this)
    // alive after the window is gone, leaving `view` dangling.
    std::weak_ptr<wf::toplevel_view_interface_t> view_while_alive;
    std::shared_ptr<simple_decoration_node_t> deco;
    // Not used for a fullscreen window, or when it cannot draw.
    std::shared_ptr<corner_clip_transformer_t> corner_clip;
    bool round_tiled = false;
    void update_corner_clip();

    wf::signal::connection_t<wf::view_activated_state_signal> on_view_activated;
    wf::signal::connection_t<wf::view_geometry_changed_signal> on_view_geometry_changed;
    wf::signal::connection_t<wf::view_fullscreen_signal> on_view_fullscreen;
    wf::signal::connection_t<wf::view_tiled_signal> on_view_tiled;

  public:
    /** @param tool_bar_joined  The window matches the plugin's joined_views. */
    simple_decorator_t(wayfire_toplevel_view view, bool tool_bar_joined, bool round_tiled);
    ~simple_decorator_t();
    wf::decoration_margins_t get_margins(const wf::toplevel_state_t& state);
    // only the title bar's picture changes, its size stays
    void set_tool_bar_joined(bool joined);
    void set_round_tiled(bool round);
    void update_frame();
};

// the theme's shadow, rim and round corners for a window that draws its own frame while it floats
class frameless_decorator_t : public wf::custom_data_t
{
    wayfire_toplevel_view view;
    std::weak_ptr<wf::toplevel_view_interface_t> view_while_alive;
    std::shared_ptr<simple_decoration_node_t> deco;
    std::shared_ptr<corner_clip_transformer_t> clip;
    bool allowed = false;
    bool shown   = false;
    void show();
    void hide();

    wf::signal::connection_t<wf::view_activated_state_signal> on_view_activated;
    wf::signal::connection_t<wf::view_geometry_changed_signal> on_view_geometry_changed;
    wf::signal::connection_t<wf::view_fullscreen_signal> on_view_fullscreen;
    wf::signal::connection_t<wf::view_tiled_signal> on_view_tiled;

  public:
    frameless_decorator_t(wayfire_toplevel_view view);
    ~frameless_decorator_t();
    void set_allowed(bool allowed);
    void update();
};

// whether node is a frame, shadow or rim this plugin drew around a window
bool is_frame_node(const wf::scene::node_t *node);
}

#endif /* end of include guard: DECO_SUBSURFACE_HPP */
