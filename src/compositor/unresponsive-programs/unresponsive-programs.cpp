// tells which programs have stopped answering, so that the dock can say so and offer to end them
// a window is asked when a key or button goes to it, or when the dock wants to know

#include <algorithm>
#include <map>
#include <vector>

#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/plugins/ipc/ipc-helpers.hpp>
#include <wayfire/plugins/ipc/ipc-method-repository.hpp>
#include <wayfire/seat.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/toplevel-view.hpp>
#include <wayfire/util.hpp>
#include <wayfire/util/log.hpp>

extern "C" {
#include <wlr/types/wlr_xdg_shell.h>
}

#include "answers.hpp"

namespace unresponsive_programs
{
const std::string WATCH_METHOD = "unresponsive-programs/watch";
const std::string ASK_METHOD = "unresponsive-programs/ask";
const std::string EVENT = "unresponsive-program";
constexpr int LOOK_MS = 500;

wlr_xdg_surface* wayland_window(wayfire_view view)
{
    wlr_surface* surface = view->get_wlr_surface();
    return surface ? wlr_xdg_surface_try_from_wlr_surface(surface) : nullptr;
}

// whether the window still owes an answer
bool question_open(wayfire_view view)
{
    if (wlr_xdg_surface* window = wayland_window(view))
    {
        return window->client->ping_serial != 0;
    }
#if WF_HAS_XWAYLAND
    wlr_surface* surface = view->get_wlr_surface();
    wlr_xwayland_surface* window = surface ? wlr_xwayland_surface_try_from_wlr_surface(surface) : nullptr;
    return window && window->pinging;
#else
    return false;
#endif
}

class plugin_t : public wf::plugin_interface_t
{
    struct window_t
    {
        wayfire_view view;
        std::string app_id;
        answers_t answers;
        bool expired = false;
    };

    wf::shared_data::ref_ptr_t<wf::ipc::method_repository_t> repo;
    std::vector<wf::ipc::client_interface_t*> watchers;
    std::map<uint32_t, window_t> windows;
    wf::wl_timer<true> looks;

    static wf::json_t message(uint32_t id, const std::string& app_id, bool hangs)
    {
        wf::json_t event;
        event["event"] = EVENT;
        event["id"] = id;
        event["app-id"] = app_id;
        event["hangs"] = hangs;
        return event;
    }

    void tell_all(uint32_t id, const std::string& app_id, bool hangs)
    {
        LOGI("[unresponsive] app_id=", app_id, " view=", id, " hangs=", hangs);
        for (auto client : watchers)
        {
            client->send_json(message(id, app_id, hangs));
        }
    }

    static void put_question(window_t& window)
    {
        if (window.answers.ask())
        {
            window.expired = false;
            window.view->ping();
        }
    }

    void ask(wayfire_view view)
    {
        if (!view || !view->is_mapped() || !wf::toplevel_cast(view))
        {
            return;
        }
        const auto [found, is_new] = windows.try_emplace(view->get_id(),
            window_t{view, view->get_app_id(), answers_t(wayland_window(view) != nullptr)});
        if (is_new)
        {
            view->connect(&on_expired);
        }
        put_question(found->second);
        if (!looks.is_connected())
        {
            looks.set_timeout(LOOK_MS, [this] { return look(); });
        }
    }

    bool look()
    {
        bool all_idle = true;
        for (auto& [id, window] : windows)
        {
            const auto news = window.answers.look(question_open(window.view), window.expired);
            if (news != answers_t::news_t::none)
            {
                tell_all(id, window.app_id, window.answers.hangs());
            }
            if (window.answers.due())
            {
                put_question(window);
            }
            all_idle = all_idle && window.answers.idle();
        }
        return !all_idle;
    }

    wf::signal::connection_t<wf::view_ping_timeout_signal> on_expired = [=](wf::view_ping_timeout_signal* signal) {
        const auto found = windows.find(signal->view->get_id());
        if (found != windows.end())
        {
            found->second.expired = true;
        }
    };

    wf::signal::connection_t<wf::view_unmapped_signal> on_unmapped = [=](wf::view_unmapped_signal* signal) {
        const auto found = signal->view ? windows.find(signal->view->get_id()) : windows.end();
        if (found == windows.end())
        {
            return;
        }
        if (found->second.answers.hangs())
        {
            tell_all(found->first, found->second.app_id, false);
        }
        signal->view->disconnect(&on_expired);
        windows.erase(found);
    };

    wf::signal::connection_t<wf::input_event_signal<wlr_keyboard_key_event>> on_key =
        [=](wf::input_event_signal<wlr_keyboard_key_event>*) { ask(wf::get_core().seat->get_active_view()); };

    wf::signal::connection_t<wf::input_event_signal<wlr_pointer_button_event>> on_button =
        [=](wf::input_event_signal<wlr_pointer_button_event>*) { ask(wf::get_core().get_cursor_focus_view()); };

    wf::ipc::method_callback_full on_watch = [=](const wf::json_t&, wf::ipc::client_interface_t* client) {
        if (std::find(watchers.begin(), watchers.end(), client) == watchers.end())
        {
            watchers.push_back(client);
            for (const auto& [id, window] : windows)
            {
                if (window.answers.hangs())
                {
                    client->send_json(message(id, window.app_id, true));
                }
            }
        }
        return wf::ipc::json_ok();
    };

    wf::ipc::method_callback on_ask = [=](const wf::json_t& data) {
        if (!data.has_member("app_ids") || !data["app_ids"].is_array())
        {
            return wf::ipc::json_error("app_ids must be a list");
        }
        std::vector<std::string> app_ids;
        for (size_t index = 0; index < data["app_ids"].size(); ++index)
        {
            if (!data["app_ids"][index].is_string())
            {
                return wf::ipc::json_error("an app id must be text");
            }
            app_ids.push_back(data["app_ids"][index].as_string());
        }
        for (auto& view : wf::get_core().get_all_views())
        {
            if (std::find(app_ids.begin(), app_ids.end(), view->get_app_id()) != app_ids.end())
            {
                ask(view);
            }
        }
        return wf::ipc::json_ok();
    };

    wf::signal::connection_t<wf::ipc::client_disconnected_signal> on_client_disconnected =
        [=](wf::ipc::client_disconnected_signal* event) {
        watchers.erase(std::remove(watchers.begin(), watchers.end(), event->client), watchers.end());
    };

  public:
    void init() override
    {
        repo->register_method(WATCH_METHOD, on_watch);
        repo->register_method(ASK_METHOD, on_ask);
        repo->connect(&on_client_disconnected);
        wf::get_core().connect(&on_unmapped);
        wf::get_core().connect(&on_key);
        wf::get_core().connect(&on_button);
    }

    void fini() override
    {
        repo->unregister_method(WATCH_METHOD);
        repo->unregister_method(ASK_METHOD);
    }
};
} // namespace unresponsive_programs

DECLARE_WAYFIRE_PLUGIN(unresponsive_programs::plugin_t);
