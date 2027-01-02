// gives animate the effects genie, scale and suck, its minimize_animation option picks one

#include <wayfire/core.hpp>
#include <wayfire/output.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/plugins/animate/animate.hpp>
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/seat.hpp>
#include <wayfire/toplevel-view.hpp>

#include "warp-transformer.hpp"

namespace themed_minimize
{
const std::string TRANSFORMER_NAME = "themed-minimize-warp";
const int SLOW_MOTION_MS = 5000;

/** One run of an effect on one window, in the form the animate plugin wants. */
class warp_animation_t : public wf::animate::animation_base_t
{
  public:
    explicit warp_animation_t(effect_t effect) : effect(effect)
    {}

    void init(wayfire_view view, wf::animation_description_t duration,
        wf::animate::animation_type type) override
    {
        this->view = view;
        remove_warp();

        // The dock sets the icon's place through foreign-toplevel's
        // "set rectangle"; Wayfire keeps it as the minimize hint.
        wf::geometry_t icon{0, 0, 0, 0};
        if (auto toplevel = wf::toplevel_cast(view))
        {
            icon = on_own_screen(view, wf::from_integer_box(toplevel->get_minimize_hint()));
        }

        auto warp = std::make_shared<warp_transformer_t>(view, effect, duration, icon, dock_side());
        view->get_transformed_node()->add_transformer(warp, wf::TRANSFORMER_HIGHLEVEL + 1,
            TRANSFORMER_NAME);
        warp->start(type & WF_ANIMATE_HIDING_ANIMATION);
    }

    bool step() override
    {
        auto warp = current_warp();
        if (warp)
        {
            warp->damage_carrier();
        }
        return warp && warp->is_running();
    }

    void reverse() override
    {
        if (auto warp = current_warp())
        {
            warp->reverse();
        }
    }

    ~warp_animation_t() override
    {
        remove_warp();
    }

  private:
    // a dock surface taller than wide stands on the left or right of its screen
    static warp::toward_t dock_side()
    {
        for (auto other : wf::get_core().get_all_views())
        {
            if (other->get_app_id() == "mavernix-dock" && other->is_mapped() && other->get_output())
            {
                const wf::geometry_t box = other->get_bounding_box();
                const wf::geometry_t screen = other->get_output()->get_relative_geometry();
                if (box.height <= box.width)
                {
                    return warp::toward_t::below;
                }
                return box.x + box.width / 2 < screen.width / 2 ? warp::toward_t::left : warp::toward_t::right;
            }
        }
        return warp::toward_t::below;
    }

    // stock Wayfire keeps a hint from another screen relative to it, a patched one to the window's
    static wf::geometry_t on_own_screen(wayfire_view view, wf::geometry_t icon)
    {
        wf::output_t *own = view->get_output();
        for (auto dock : wf::get_core().get_all_views())
        {
            wf::output_t *there = dock->get_output();
            if (dock->get_app_id() != "mavernix-dock" || !dock->is_mapped() || !there || !own || there == own)
            {
                continue;
            }
            const wf::pointf_t middle{icon.x + icon.width / 2, icon.y + icon.height / 2};
            const wf::geometry_t bar = dock->get_bounding_box() + wf::origin(there->get_layout_geometry());
            if (icon.width > 0 && !(bar & (middle + wf::origin(own->get_layout_geometry()))))
            {
                return icon + wf::origin(there->get_layout_geometry()) + -wf::origin(own->get_layout_geometry());
            }
        }
        return icon;
    }

    std::shared_ptr<warp_transformer_t> current_warp()
    {
        if (!view)
        {
            return nullptr;
        }
        return view->get_transformed_node()->get_transformer<warp_transformer_t>(TRANSFORMER_NAME);
    }

    void remove_warp()
    {
        if (view)
        {
            view->get_transformed_node()->rem_transformer(TRANSFORMER_NAME);
        }
    }

    effect_t effect;
    wayfire_view view;
};

class plugin_t : public wf::plugin_interface_t
{
    wf::option_wrapper_t<wf::animation_description_t> genie_duration{"themed-minimize/genie_duration"};
    wf::option_wrapper_t<wf::animation_description_t> scale_duration{"themed-minimize/scale_duration"};
    wf::option_wrapper_t<wf::animation_description_t> suck_duration{"themed-minimize/suck_duration"};
    wf::option_wrapper_t<bool> slow_with_shift{"themed-minimize/slow_with_shift"};

    // asked for as an effect starts
    wf::animation_description_t paced(wf::animation_description_t duration)
    {
        const bool shift = wf::get_core().seat->get_keyboard_modifiers() & WLR_MODIFIER_SHIFT;
        if (slow_with_shift && shift)
        {
            duration.length_ms = SLOW_MOTION_MS;
        }
        return duration;
    }

    wf::shared_data::ref_ptr_t<wf::animate::animate_effects_registry_t> effects;

  public:
    void init() override
    {
        effects->register_effect("genie", wf::animate::effect_description_t{
            .generator = [] { return std::make_unique<warp_animation_t>(effect_t::GENIE); },
            .default_duration = [=] { return paced(genie_duration); },
        });
        effects->register_effect("scale", wf::animate::effect_description_t{
            .generator = [] { return std::make_unique<warp_animation_t>(effect_t::SCALE); },
            .default_duration = [=] { return paced(scale_duration); },
        });
        effects->register_effect("suck", wf::animate::effect_description_t{
            .generator = [] { return std::make_unique<warp_animation_t>(effect_t::SUCK); },
            .default_duration = [=] { return paced(suck_duration); },
        });
    }

    void fini() override
    {
        effects->unregister_effect("suck");
        effects->unregister_effect("genie");
        effects->unregister_effect("scale");
    }
};
}

DECLARE_WAYFIRE_PLUGIN(themed_minimize::plugin_t);
