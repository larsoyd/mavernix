#include "client-fade.hpp"
#include "deco-subsurface.hpp"
#include "deco-theme.hpp"

#include <algorithm>
#include <cmath>
#include <cstdlib>

#include <wayfire/core.hpp>
#include <wayfire/output.hpp>
#include <wayfire/scene-operations.hpp>
#include <wayfire/scene-render.hpp>
#include <wayfire/unstable/wlr-surface-node.hpp>

extern "C"
{
#include <drm_fourcc.h>
#include <wlr/render/wlr_texture.h>
#include <wlr/types/wlr_compositor.h>
}

namespace wf
{
class client_fade_overlay_t : public wf::scene::node_t
{
  public:
    wf::auxilliary_buffer_t picture;
    // in the surface root's coordinates
    wf::geometry_t box;
    // rows are buffer pixels of the picture, held at full strength until the program redraws them
    struct band_t
    {
        int first_row;
        int rows;
        std::unique_ptr<wf::animation::simple_animation_t> fade;
    };

    std::vector<band_t> bands;
    float scale = 1.0;
    std::function<void()> after_render;

    client_fade_overlay_t() : node_t(false)
    {}

    // whole buffer pixels so the screen never stretches the band
    wf::geometry_t place_of(int first_row, int rows) const
    {
        return {box.x, box.y + first_row / scale, picture.get_size().width / scale, rows / scale};
    }

    wf::geometry_t get_bounding_box() override
    {
        int end = 0;
        for (auto& band : bands)
        {
            end = std::max(end, band.first_row + band.rows);
        }

        return place_of(0, end);
    }

    std::string stringify() const override
    {
        return "themed-decoration client fade";
    }

    void render(const wf::scene::render_instruction_t& data)
    {
        const double width = picture.get_size().width;
        for (auto& band : bands)
        {
            auto texture = wf::texture_t::from_aux(picture);
            texture->set_source_box(wlr_fbox{0, (double)band.first_row, width, (double)band.rows});
            data.pass->add_texture(texture, data.target, place_of(band.first_row, band.rows), data.damage,
                band.fade ? (double)*band.fade : 1.0);
        }

        if (after_render)
        {
            after_render();
        }
    }

    class instance_t : public wf::scene::render_instance_t
    {
        std::shared_ptr<client_fade_overlay_t> self;
        wf::scene::damage_callback push_damage;
        wf::signal::connection_t<wf::scene::node_damage_signal> on_damage =
            [=] (wf::scene::node_damage_signal *data) { push_damage(data->region); };

      public:
        instance_t(client_fade_overlay_t *self, wf::scene::damage_callback push_damage) :
            self(std::dynamic_pointer_cast<client_fade_overlay_t>(self->shared_from_this())),
            push_damage(push_damage)
        {
            self->connect(&on_damage);
        }

        void schedule_instructions(std::vector<wf::scene::render_instruction_t>& instructions,
            const wf::render_target_t& target, wf::regionf_t& damage) override
        {
            wf::regionf_t ours = damage & self->get_bounding_box();
            if (!ours.empty())
            {
                instructions.push_back({.instance = this, .target = target, .damage = std::move(ours)});
            }
        }

        void render(const wf::scene::render_instruction_t& data) override
        {
            self->render(data);
        }
    };

    void gen_render_instances(std::vector<wf::scene::render_instance_uptr>& instances,
        wf::scene::damage_callback push_damage, wf::output_t* = nullptr) override
    {
        instances.push_back(std::make_unique<instance_t>(this, push_damage));
    }
};
}

namespace
{
double settling(double progress)
{
    const double left = 1.0 - progress;
    return 1.0 - left * left * left;
}

void connect_surfaces(wf::scene::node_t *node, wf::signal::connection_t<wf::scene::node_damage_signal>& on_redraw)
{
    if (dynamic_cast<wf::scene::wlr_surface_node_t*>(node))
    {
        node->connect(&on_redraw);
    }

    for (auto& child : node->get_children())
    {
        connect_surfaces(child.get(), on_redraw);
    }
}

// the program's own pixels inside its window, in the surface root's coordinates
std::optional<wf::geometry_t> client_box(wayfire_toplevel_view view)
{
    auto root = view->get_surface_root_node();
    for (auto& child : root->get_children())
    {
        auto surface = dynamic_cast<wf::scene::wlr_surface_node_t*>(child.get());
        if (surface && (surface->get_surface() == view->get_wlr_surface()))
        {
            const wf::pointf_t origin = root->to_local(wf::origin(view->get_geometry()));
            const wf::geometry_t window{origin.x, origin.y, view->get_geometry().width,
                view->get_geometry().height};
            const wf::geometry_t inside = wf::geometry_intersection(surface->get_bounding_box(), window);
            if ((inside.width > 0) && (inside.height > 0))
            {
                return inside;
            }
        }
    }

    return {};
}

// grown to start on a screen pixel so the picture matches the screen at fractional scales
wf::geometry_t on_screen_pixels(wayfire_toplevel_view view, wf::geometry_t box, float scale)
{
    const wf::geometry_t window = view->get_geometry();
    const wf::pointf_t inside = view->get_surface_root_node()->to_local(wf::origin(window));
    const double x = (window.x + box.x - inside.x) * scale, y = (window.y + box.y - inside.y) * scale;
    const double left = (x - std::floor(x + 1e-6)) / scale, up = (y - std::floor(y + 1e-6)) / scale;
    return {box.x - left, box.y - up, box.width + left, box.height + up};
}

bool capture(wayfire_toplevel_view view, wf::auxilliary_buffer_t& into, wf::geometry_t box, float scale,
    const wf::scene::node_t *left_out)
{
    const wf::dimensions_t pixels{int(std::ceil(box.width * scale - 1e-6)),
        int(std::ceil(box.height * scale - 1e-6))};
    if (into.allocate(pixels, 1.0) == wf::buffer_reallocation_result_t::FAILED)
    {
        return false;
    }

    box.width  = pixels.width / scale;
    box.height = pixels.height / scale;

    std::vector<wf::scene::render_instance_uptr> instances;
    for (auto& child : view->get_surface_root_node()->get_children())
    {
        if ((child.get() != left_out) && child->is_enabled() && !wf::is_frame_node(child.get()))
        {
            child->gen_render_instances(instances, [] (auto) {}, view->get_output());
        }
    }

    wf::render_pass_params_t params;
    params.instances = &instances;
    params.target    = wf::render_target_t{into};
    params.target.geometry = box;
    params.target.scale    = scale;
    params.damage = wf::regionf_t{box};
    params.background_color = {0.0, 0.0, 0.0, 0.0};
    params.reference_output = view->get_output();
    params.flags = wf::RPASS_CLEAR_BACKGROUND;
    wf::render_pass_t::run(params);
    return true;
}

bool read_rows(wf::auxilliary_buffer_t& buffer, std::vector<uint8_t>& into)
{
    const wf::dimensions_t size = buffer.get_size();
    into.resize(size_t(size.width) * size.height * 4);
    wlr_texture_read_pixels_options options{
        .data   = into.data(),
        .format = DRM_FORMAT_ARGB8888,
        .stride = uint32_t(size.width * 4),
        .dst_x  = 0,
        .dst_y  = 0,
        .src_box = {},
    };
    return wlr_texture_read_pixels(buffer.get_texture(), &options);
}
}

std::pair<int, int> wf::client_fade_t::changed_band(const std::vector<uint8_t>& before,
    const std::vector<uint8_t>& after, int stride, int from, int end, int max_gap)
{
    auto changed = [&] (int row)
    {
        const size_t start = size_t(row) * stride;
        for (size_t i = start; i < start + stride; i++)
        {
            if (std::abs(int(before[i]) - int(after[i])) > 2)
            {
                return true;
            }
        }

        return false;
    };

    int first = -1, last = -1, unchanged = 0;
    for (int row = from; row < end; row++)
    {
        if (changed(row))
        {
            first = (first < 0) ? row : first;
            last  = row;
            unchanged = 0;
        } else if ((first >= 0) && (++unchanged > max_gap))
        {
            break;
        }
    }

    return (first < 0) ? std::pair{0, 0} : std::pair{first, last - first + 1};
}

wf::client_fade_t::client_fade_t(wayfire_toplevel_view view) : view(view)
{
    on_activated = [this] (auto) { focus_changed(); };
    on_geometry  = [this] (wf::view_geometry_changed_signal *ev)
    {
        if (overlay && (wf::dimensions(ev->old_geometry) != wf::dimensions(this->view->get_geometry())))
        {
            end("dropped:resize");
        }
    };
    on_redraw = [this] (auto) { after_redraw.run_once([this] () { client_drew(); }); };
    view->connect(&on_activated);
    view->connect(&on_geometry);
}

wf::client_fade_t::~client_fade_t()
{
    if (overlay)
    {
        wf::scene::remove_child(overlay);
    }
}

bool wf::client_fade_t::wanted() const
{
    static wf::option_wrapper_t<bool> fade_title_bars{"themed-decoration/fade_title_bars"};
    return fade_title_bars && view->is_mapped() && view->get_output() && view->get_wlr_surface() &&
           !view->toplevel()->current().fullscreen;
}

void wf::client_fade_t::focus_changed()
{
    if (!wanted())
    {
        if (overlay)
        {
            end("dropped:off");
        }

        return;
    }

    auto inside = client_box(view);
    if (!inside)
    {
        return;
    }

    const float scale = view->get_output()->handle->scale;
    wf::geometry_t box = *inside;
    box.height = std::min<double>(box.height, MOST_ROWS);
    box = on_screen_pixels(view, box, scale);
    wf::auxilliary_buffer_t picture;
    if (!capture(view, picture, box, scale, nullptr))
    {
        end("failed:buffer");
        return;
    }

    if (!overlay)
    {
        overlay = std::make_shared<client_fade_overlay_t>();
        wf::scene::add_front(view->get_surface_root_node(), overlay);
    }

    wf::scene::damage_node(overlay, overlay->get_bounding_box());
    overlay->picture = std::move(picture);
    overlay->box   = box;
    overlay->scale = scale;
    overlay->bands.clear();
    overlay->bands.push_back({0, overlay->picture.get_size().height, nullptr});
    overlay->after_render = nullptr;

    fade_length = wf::create_option<int>(wf::decor::decoration_theme_t{}.values().shadow_fade_ms);
    waiting = true;
    waiting_since = wf::get_current_time();
    redraws = 0;
    faded = false;
    on_redraw.disconnect();
    connect_surfaces(view->get_surface_root_node().get(), on_redraw);
    wait_ends.set_timeout(WAIT_MS, [this] ()
    {
        if (!faded)
        {
            end("unchanged");
            return;
        }

        stop_waiting();
        step();
    });
}

void wf::client_fade_t::client_drew()
{
    if (!waiting || !overlay)
    {
        return;
    }

    redraws++;
    wf::auxilliary_buffer_t now;
    std::vector<uint8_t> before, after;
    if (!capture(view, now, overlay->box, overlay->scale, overlay.get()) ||
        (now.get_size() != overlay->picture.get_size()) ||
        !read_rows(overlay->picture, before) || !read_rows(now, after))
    {
        end("failed:read");
        return;
    }

    // rows leave one by one, or an edge or a moving page redrawn first would use up the wait for the bar
    std::vector<client_fade_overlay_t::band_t> bands;
    bool any_held = false, any_changed = false;
    for (auto& band : overlay->bands)
    {
        if (band.fade)
        {
            bands.push_back(std::move(band));
            continue;
        }

        int from = band.first_row;
        const int end = band.first_row + band.rows;
        while (from < end)
        {
            const auto [first, rows] = changed_band(before, after, now.get_size().width * 4, from, end,
                int(std::round(8 * overlay->scale)));
            const int unchanged_until = rows ? first : end;
            if (unchanged_until > from)
            {
                bands.push_back({from, unchanged_until - from, nullptr});
                any_held = true;
            }

            if (rows == 0)
            {
                break;
            }

            LOGI("[decor-fade] view=", view->get_id(), " app_id=", view->get_app_id(), " path=client top=",
                std::lround(first / overlay->scale), " band=", std::lround(rows / overlay->scale), " wait_ms=",
                wf::get_current_time() - waiting_since, " redraws=", redraws, " result=faded");
            auto fade = std::make_unique<wf::animation::simple_animation_t>(fade_length, settling);
            fade->animate(1.0, 0.0);
            bands.push_back({first, rows, std::move(fade)});
            any_changed = true;
            from = first + rows;
        }
    }

    overlay->bands = std::move(bands);
    if (!any_changed)
    {
        return;
    }

    faded = true;
    overlay->after_render = [this] () { next_frame.run_once([this] () { step(); }); };
    if (!any_held)
    {
        stop_waiting();
    }

    step();
}

template<class Test>
void wf::client_fade_t::drop_bands(Test test)
{
    auto& bands = overlay->bands;
    bands.erase(std::remove_if(bands.begin(), bands.end(), test), bands.end());
}

void wf::client_fade_t::stop_waiting()
{
    waiting = false;
    on_redraw.disconnect();
    wait_ends.disconnect();
    after_redraw.disconnect();
    if (overlay)
    {
        wf::scene::damage_node(overlay, overlay->get_bounding_box());
        drop_bands([] (auto& band) { return !band.fade; });
    }
}

void wf::client_fade_t::step()
{
    if (!overlay)
    {
        return;
    }

    wf::scene::damage_node(overlay, overlay->get_bounding_box());
    drop_bands([] (auto& band) { return band.fade && !band.fade->running(); });
    if (overlay->bands.empty())
    {
        end("");
    } else if (std::none_of(overlay->bands.begin(), overlay->bands.end(), [] (auto& band) { return !!band.fade; }))
    {
        overlay->after_render = nullptr;
    }
}

void wf::client_fade_t::end(const char *result)
{
    if (waiting && *result)
    {
        LOGI("[decor-fade] view=", view->get_id(), " app_id=", view->get_app_id(), " path=client wait_ms=",
            wf::get_current_time() - waiting_since, " redraws=", redraws, " result=", result);
    }

    stop_waiting();
    next_frame.disconnect();
    if (overlay)
    {
        wf::scene::damage_node(overlay, overlay->get_bounding_box());
        wf::scene::remove_child(overlay);
        overlay.reset();
    }
}
