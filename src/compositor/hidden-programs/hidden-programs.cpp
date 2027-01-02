// hides a program as a Mac does: its windows go at once and come back together
// to everyone else a hidden window is a minimized one, which the watchers can tell apart

#include <algorithm>
#include <map>
#include <variant>
#include <vector>

#include <wayfire/core.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/plugins/animate/animate.hpp>
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/plugins/common/util.hpp>
#include <wayfire/plugins/ipc/ipc-helpers.hpp>
#include <wayfire/plugins/ipc/ipc-method-repository.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>
#include <wayfire/util/log.hpp>
#include <wayfire/view-helpers.hpp>
#include <wayfire/window-manager.hpp>

namespace hidden_programs
{
const std::string HIDE_METHOD = "hidden-programs/hide";
const std::string SHOW_METHOD = "hidden-programs/show";
const std::string WATCH_METHOD = "hidden-programs/watch";
const std::string UNWATCH_METHOD = "hidden-programs/unwatch";
const std::string EVENT = "hidden-programs";

struct program_t
{
    std::string name;
    std::vector<std::string> app_ids;
};

// the programs asked for, or why the request is refused
std::variant<std::vector<program_t>, std::string> read_programs(const wf::json_t& data)
{
    if (!data.has_member("programs") || !data["programs"].is_array())
    {
        return std::string("programs must be a list");
    }

    std::vector<program_t> programs;
    for (size_t index = 0; index < data["programs"].size(); ++index)
    {
        const wf::json_t asked = data["programs"][index];
        if (!asked.is_object() || !asked.has_member("program") || !asked["program"].is_string() ||
            !asked.has_member("app_ids") || !asked["app_ids"].is_array())
        {
            return std::string("each program needs a program and a list of app_ids");
        }

        program_t program{asked["program"].as_string(), {}};
        for (size_t at = 0; at < asked["app_ids"].size(); ++at)
        {
            if (!asked["app_ids"][at].is_string())
            {
                return std::string("an app id must be text");
            }
            program.app_ids.push_back(asked["app_ids"][at].as_string());
        }
        programs.push_back(program);
    }
    return programs;
}

// on each window that was hidden with its program
struct hidden_t : public wf::custom_data_t
{
    std::string program;
    wf::signal::connection_t<wf::view_minimized_signal> on_minimized;
};

class plugin_t : public wf::plugin_interface_t
{
    wf::shared_data::ref_ptr_t<wf::ipc::method_repository_t> methods;
    wf::shared_data::ref_ptr_t<wf::animate::animate_effects_registry_t> effects;
    std::vector<wf::ipc::client_interface_t*> watchers;
    wf::wl_idle_call returning;
    // programs of which one window came back, whose others follow
    std::vector<std::string> returned;

    static std::vector<wayfire_toplevel_view> windows_of(const std::string& program)
    {
        std::vector<wayfire_toplevel_view> windows;
        for (auto& view : wf::get_core().get_all_views())
        {
            auto window = wf::toplevel_cast(view);
            if (window && window->has_data<hidden_t>() && window->get_data<hidden_t>()->program == program)
            {
                windows.push_back(window);
            }
        }
        return windows;
    }

    static void describe(wf::json_t& answer)
    {
        std::map<std::string, wf::json_t> programs;
        for (auto& view : wf::get_core().get_all_views())
        {
            if (!view->has_data<hidden_t>() || !view->is_mapped())
            {
                continue;
            }
            wf::json_t window;
            window["id"] = int(view->get_id());
            window["app_id"] = view->get_app_id();
            window["title"] = view->get_title();
            auto [at, is_new] = programs.try_emplace(view->get_data<hidden_t>()->program, wf::json_t::array());
            at->second.append(window);
        }

        answer["programs"] = wf::json_t::array();
        for (auto& [name, windows] : programs)
        {
            wf::json_t program;
            program["program"] = name;
            program["windows"] = windows;
            answer["programs"].append(program);
        }
    }

    void tell()
    {
        wf::json_t event;
        event["event"] = EVENT;
        describe(event);
        for (auto client : watchers)
        {
            client->send_json(event);
        }
    }

    bool hide(wayfire_toplevel_view window, const std::string& program)
    {
        if (!window->is_mapped() || window->parent || window->minimized)
        {
            return false;
        }
        auto mark = std::make_unique<hidden_t>();
        mark->program = program;
        mark->on_minimized = [this, window] (wf::view_minimized_signal*) { came_back(window); };
        window->set_minimized(true);
        window->connect(&mark->on_minimized);
        window->store_data(std::move(mark));
        return true;
    }

    void show(wayfire_toplevel_view window)
    {
        window->erase_data<hidden_t>();
        window->set_minimized(false);
    }

    // something else restored a hidden window, such as its own program
    void came_back(wayfire_toplevel_view window)
    {
        returned.push_back(window->get_data<hidden_t>()->program);
        for (const auto& [name, effect] : effects->effects)
        {
            window->erase_data("animation-hook-" + name + "-minimize");
        }
        returning.run_once([this] { bring_the_rest(); });
    }

    void bring_the_rest()
    {
        for (const std::string& program : std::exchange(returned, {}))
        {
            for (auto& window : windows_of(program))
            {
                show(window);
            }
        }
        tell();
    }

    wf::signal::connection_t<wf::view_mapped_signal> on_mapped = [this] (wf::view_mapped_signal *event)
    {
        // a window opened by a hidden program brings it back
        for (auto& view : wf::get_core().get_all_views())
        {
            if (view->has_data<hidden_t>() && view->get_app_id() == event->view->get_app_id())
            {
                returned.push_back(view->get_data<hidden_t>()->program);
                returning.run_once([this] { bring_the_rest(); });
                return;
            }
        }
    };

    wf::signal::connection_t<wf::view_unmapped_signal> on_unmapped = [this] (wf::view_unmapped_signal *event)
    {
        if (event->view->has_data<hidden_t>())
        {
            event->view->erase_data<hidden_t>();
            tell();
        }
    };

    wf::ipc::method_callback on_hide = [this] (const wf::json_t& data)
    {
        auto programs = read_programs(data);
        if (auto *why = std::get_if<std::string>(&programs))
        {
            return wf::ipc::json_error("refused: " + *why);
        }

        int count = 0;
        for (const program_t& program : std::get<0>(programs))
        {
            for (auto& view : wf::get_core().get_all_views())
            {
                auto window = wf::toplevel_cast(view);
                const auto& ids = program.app_ids;
                if (window && std::find(ids.begin(), ids.end(), window->get_app_id()) != ids.end())
                {
                    count += hide(window, program.name);
                }
            }
        }
        if (count > 0)
        {
            tell();
        }
        wf::json_t answer = wf::ipc::json_ok();
        answer["windows"] = count;
        return answer;
    };

    wf::ipc::method_callback on_show = [this] (const wf::json_t& data)
    {
        if (!data.has_member("program") || !data["program"].is_string())
        {
            return wf::ipc::json_error("refused: program must be text");
        }

        const auto windows = windows_of(data["program"].as_string());
        const auto last_used = std::max_element(windows.begin(), windows.end(), [] (const auto& one, const auto& other)
        {
            return wf::get_focus_timestamp(one) < wf::get_focus_timestamp(other);
        });
        for (auto& window : windows)
        {
            show(window);
        }
        if (!windows.empty())
        {
            wf::get_core().default_wm->focus_raise_view(*last_used, true);
            tell();
        }
        wf::json_t answer = wf::ipc::json_ok();
        answer["windows"] = int(windows.size());
        return answer;
    };

    void forget(wf::ipc::client_interface_t *client)
    {
        watchers.erase(std::remove(watchers.begin(), watchers.end(), client), watchers.end());
    }

    // answers with what is hidden, then sends it on every change until unwatch
    wf::ipc::method_callback_full on_watch = [this] (const wf::json_t&, wf::ipc::client_interface_t *client)
    {
        forget(client);
        watchers.push_back(client);
        wf::json_t answer = wf::ipc::json_ok();
        describe(answer);
        return answer;
    };

    wf::ipc::method_callback_full on_unwatch = [this] (const wf::json_t&, wf::ipc::client_interface_t *client)
    {
        forget(client);
        return wf::ipc::json_ok();
    };

    wf::signal::connection_t<wf::ipc::client_disconnected_signal> on_client_disconnected =
        [this] (wf::ipc::client_disconnected_signal *event) { forget(event->client); };

  public:
    void init() override
    {
        methods->register_method(HIDE_METHOD, on_hide);
        methods->register_method(SHOW_METHOD, on_show);
        methods->register_method(WATCH_METHOD, on_watch);
        methods->register_method(UNWATCH_METHOD, on_unwatch);
        methods->connect(&on_client_disconnected);
        wf::get_core().connect(&on_mapped);
        wf::get_core().connect(&on_unmapped);
    }

    // without the plugin nobody could tell them from minimized ones, so they come back
    void fini() override
    {
        returning.disconnect();
        for (auto& view : wf::get_core().get_all_views())
        {
            if (view->has_data<hidden_t>())
            {
                show(wf::toplevel_cast(view));
            }
        }
        methods->unregister_method(UNWATCH_METHOD);
        methods->unregister_method(WATCH_METHOD);
        methods->unregister_method(SHOW_METHOD);
        methods->unregister_method(HIDE_METHOD);
        watchers.clear();
    }
};
} // namespace hidden_programs

DECLARE_WAYFIRE_PLUGIN(hidden_programs::plugin_t);
