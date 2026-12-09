#include "deco-button.hpp"
#include "deco-theme.hpp"
#include <wayfire/opengl.hpp>
#include <wayfire/plugins/common/cairo-util.hpp>

namespace wf
{
namespace decor
{
button_t::button_t(const decoration_theme_t& t, std::function<void()> damage) :
    theme(t), damage_callback(damage)
{}

void button_t::set_button_type(button_type_t type)
{
    this->type = type;
    // Forget what was drawn, so that the next render draws the new button.
    for (auto& picture : pictures)
    {
        picture.drawn_scale = 0.0;
    }

    add_idle_damage();
}

button_type_t button_t::get_button_type() const
{
    return this->type;
}

void button_t::set_hover(bool is_hovered)
{
    this->is_hovered = is_hovered && enabled;
    add_idle_damage();
}

void button_t::set_pressed(bool is_pressed)
{
    this->is_pressed = is_pressed && enabled;
    add_idle_damage();
}

void button_t::set_window_active(bool is_active)
{
    if (this->is_window_active != is_active)
    {
        this->is_window_active = is_active;
        add_idle_damage();
    }
}

void button_t::set_enabled(bool is_enabled)
{
    if (this->enabled != is_enabled)
    {
        this->enabled = is_enabled;
        this->is_hovered = this->is_hovered && is_enabled;
        this->is_pressed = this->is_pressed && is_enabled;
        add_idle_damage();
    }
}

bool button_t::is_enabled() const
{
    return this->enabled;
}

themed::button_state_t button_t::state_with_window(bool window_active) const
{
    // A disabled button in a background window looks like the others there.
    if (!enabled)
    {
        return window_active ? themed::button_state_t::DISABLED : themed::button_state_t::INACTIVE;
    }

    // Pressing and hovering win over "window inactive": a button in a
    // background window still responds when the pointer is on it.
    if (is_pressed)
    {
        return themed::button_state_t::PRESSED;
    }

    if (is_hovered)
    {
        return themed::button_state_t::HOVER;
    }

    return window_active ?
           themed::button_state_t::NORMAL : themed::button_state_t::INACTIVE;
}

void button_t::render(const scene::render_instruction_t& data, wf::geometry_t geometry, double active_share)
{
    // Drawn at render time, because only now is the output's scale known.
    const double scale = data.target.scale;
    const auto when_inactive = state_with_window(false);
    const auto when_active   = state_with_window(true);
    // hover and press look the same either way, so they never fade
    if ((when_inactive == when_active) || (active_share >= 1.0) || (active_share <= 0.0))
    {
        const bool active = (when_inactive == when_active) ? is_window_active : (active_share >= 1.0);
        const auto state  = active ? when_active : when_inactive;
        data.pass->add_texture(picture_for(state, active, scale).texture.get_texture(), data.target,
            geometry, data.damage);
        return;
    }

    data.pass->add_texture(picture_for(when_inactive, false, scale).texture.get_texture(), data.target,
        geometry, data.damage);
    data.pass->add_texture(picture_for(when_active, true, scale).texture.get_texture(), data.target,
        geometry, data.damage, active_share);
}

button_t::picture_t& button_t::picture_for(themed::button_state_t state, bool window_active, double scale)
{
    picture_t& picture = pictures[window_active];
    if ((picture.drawn_scale == scale) && (picture.drawn_state == state))
    {
        return picture;
    }

    auto surface = theme.render_button(type, state, scale);
    picture.texture = owned_texture_t{surface};
    cairo_surface_destroy(surface);
    picture.drawn_state = state;
    picture.drawn_scale = scale;
    return picture;
}

void button_t::add_idle_damage()
{
    this->idle_damage.run_once([=] ()
    {
        this->damage_callback();
    });
}

button_t::~button_t()
{}
} // namespace decor
}
