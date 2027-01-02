// keeps programs on the desktops the user gave them, and brings them forward there

#include <algorithm>
#include <utility>
#include <vector>

#include <wayfire/core.hpp>
#include <wayfire/output.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/plugins/common/util.hpp>
#include <wayfire/plugins/ipc/ipc-helpers.hpp>
#include <wayfire/plugins/ipc/ipc-method-repository.hpp>
#include <wayfire/seat.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>
#include <wayfire/window-manager.hpp>
#include <wayfire/workspace-set.hpp>

#include "assignments.hpp"

namespace program_desktops
{
const std::string BRING_METHOD = "program-desktops/bring";

class plugin_t : public wf::plugin_interface_t
{
    wf::shared_data::ref_ptr_t<wf::ipc::method_repository_t> methods;
    wf::option_wrapper_t<std::string> assigned{"program-desktops/assigned"};
    assignments_t assignments;

    static void put(wayfire_toplevel_view window, int desktop)
    {
        // a dialog has no set of its own and goes with its window
        auto set = window->get_wset();
        // on a desktop that was removed since, windows stay where they open
        if (!set || desktop > set->get_workspace_grid_size().width)
        {
            return;
        }
        // the move does nothing to one that is on all desktops already
        window->set_sticky(false);
        const bool every = desktop == EVERY_DESKTOP;
        for (auto& each : window->enumerate_views())
        {
            set->move_to_workspace(each, every ? set->get_current_workspace() : wf::point_t{desktop - 1, 0});
        }
        window->set_sticky(every);
    }

    wf::wl_idle_call once_focused;

    wf::signal::connection_t<wf::view_mapped_signal> on_mapped = [this] (wf::view_mapped_signal *event)
    {
        auto window = wf::toplevel_cast(event->view);
        const auto found = assignments.find(event->view->get_app_id());
        if (!window || found == assignments.end())
        {
            return;
        }
        put(window, found->second);
        // a new window gets the keyboard after this, but its desktop is not brought forward for it
        once_focused.run_once([]
        {
            auto front = wf::get_core().seat->get_active_view();
            if (front && front->get_output())
            {
                front->get_output()->ensure_visible(front);
            }
        });
    };

    void follow_settings()
    {
        const assignments_t before = std::exchange(assignments, read_assignments(assigned));
        for (auto& view : wf::get_core().get_all_views())
        {
            auto window = wf::toplevel_cast(view);
            if (!window || !window->is_mapped())
            {
                continue;
            }
            const auto was = before.find(window->get_app_id());
            const auto now = assignments.find(window->get_app_id());
            if (now != assignments.end() && (was == before.end() || was->second != now->second))
            {
                put(window, now->second);
            }
            else if (now == assignments.end() && was != before.end() && was->second == EVERY_DESKTOP)
            {
                window->set_sticky(false);
            }
        }
    }

    // its window used last on this desktop, or on the next one that has any
    wf::ipc::method_callback on_bring = [] (const wf::json_t& data)
    {
        if (!data.has_member("app_ids") || !data["app_ids"].is_array())
        {
            return wf::ipc::json_error("refused: app_ids must be a list");
        }
        if (!data.has_member("next") || !data["next"].is_bool())
        {
            return wf::ipc::json_error("refused: next must be true or false");
        }
        std::vector<std::string> ids;
        for (size_t at = 0; at < data["app_ids"].size(); ++at)
        {
            if (!data["app_ids"][at].is_string())
            {
                return wf::ipc::json_error("refused: an app id must be text");
            }
            ids.push_back(data["app_ids"][at].as_string());
        }

        auto set = wf::get_core().seat->get_active_output()->wset();
        const int current = set->get_current_workspace().x;
        std::vector<wayfire_toplevel_view> windows;
        std::vector<int> desktops;
        for (auto& window : set->get_views(wf::WSET_MAPPED_ONLY | wf::WSET_EXCLUDE_MINIMIZED))
        {
            if (std::find(ids.begin(), ids.end(), window->get_app_id()) != ids.end())
            {
                windows.push_back(window);
                desktops.push_back(set->get_view_main_workspace(window).x);
            }
        }

        const bool stays = !data["next"].as_bool() && std::find(desktops.begin(), desktops.end(), current) != desktops.end();
        const int wanted = stays ? current : next_desktop(desktops, current);
        wayfire_toplevel_view front = nullptr;
        for (size_t at = 0; at < windows.size(); ++at)
        {
            if (desktops[at] == wanted && (!front || wf::get_focus_timestamp(front) < wf::get_focus_timestamp(windows[at])))
            {
                front = windows[at];
            }
        }
        if (front)
        {
            wf::get_core().default_wm->focus_raise_view(front, true);
        }
        wf::json_t answer = wf::ipc::json_ok();
        answer["brought"] = front != nullptr;
        return answer;
    };

  public:
    void init() override
    {
        assignments = read_assignments(assigned);
        assigned.set_callback([this] { follow_settings(); });
        methods->register_method(BRING_METHOD, on_bring);
        wf::get_core().connect(&on_mapped);
    }

    void fini() override
    {
        methods->unregister_method(BRING_METHOD);
    }
};
} // namespace program_desktops

DECLARE_WAYFIRE_PLUGIN(program_desktops::plugin_t);
