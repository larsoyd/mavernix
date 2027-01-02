// The plugin "held-modifiers": tells the shell which modifier keys are held
// down right now, for the program switcher, which closes when its modifier
// is let go. The shell cannot tell by itself: it only hears keys while one
// of its windows has the keyboard, and a modifier let go meanwhile still
// counts as held there, even after the keyboard comes back.
//
// IPC: held-modifiers/get answers {"super", "alt", "ctrl", "shift"}, each
// true or false, for the keyboard last typed on.

#include <algorithm>
#include <vector>

#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/plugins/ipc/ipc-helpers.hpp>
#include <wayfire/plugins/ipc/ipc-method-repository.hpp>
#include <wayfire/seat.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/util.hpp>

namespace held_modifiers
{
const std::string GET_METHOD = "held-modifiers/get";
const std::string WATCH_METHOD = "held-modifiers/watch";
const std::string UNWATCH_METHOD = "held-modifiers/unwatch";
const std::string EVENT = "held-modifiers";
const uint32_t TOLD = WLR_MODIFIER_LOGO | WLR_MODIFIER_ALT | WLR_MODIFIER_CTRL | WLR_MODIFIER_SHIFT;

class plugin_t : public wf::plugin_interface_t
{
    wf::shared_data::ref_ptr_t<wf::ipc::method_repository_t> repo;
    std::vector<wf::ipc::client_interface_t*> watchers;
    uint32_t last_told = 0;

    static uint32_t held_now() { return wf::get_core().seat->get_keyboard_modifiers() & TOLD; }

    static void describe(wf::json_t& answer, uint32_t held)
    {
        answer["super"] = (held & WLR_MODIFIER_LOGO) != 0;
        answer["alt"] = (held & WLR_MODIFIER_ALT) != 0;
        answer["ctrl"] = (held & WLR_MODIFIER_CTRL) != 0;
        answer["shift"] = (held & WLR_MODIFIER_SHIFT) != 0;
    }

    wf::ipc::method_callback on_get = [](const wf::json_t&) {
        wf::json_t answer = wf::ipc::json_ok();
        describe(answer, held_now());
        return answer;
    };

    void forget(wf::ipc::client_interface_t *client)
    {
        watchers.erase(std::remove(watchers.begin(), watchers.end(), client), watchers.end());
    }

    // answers as get does, then sends every change until unwatch
    wf::ipc::method_callback_full on_watch = [=](const wf::json_t&, wf::ipc::client_interface_t *client) {
        forget(client);
        watchers.push_back(client);
        last_told = held_now();
        wf::json_t answer = wf::ipc::json_ok();
        describe(answer, last_told);
        return answer;
    };

    wf::ipc::method_callback_full on_unwatch = [=](const wf::json_t&, wf::ipc::client_interface_t *client) {
        forget(client);
        return wf::ipc::json_ok();
    };

    wf::signal::connection_t<wf::ipc::client_disconnected_signal> on_client_disconnected =
        [=](wf::ipc::client_disconnected_signal *event) { forget(event->client); };

    // the seat counts a modifier only once every signal of its key has been sent
    wf::wl_idle_call key_counted;
    wf::signal::connection_t<wf::input_event_signal<wlr_keyboard_key_event>> on_key =
        [=](wf::input_event_signal<wlr_keyboard_key_event>*) {
        if (!watchers.empty())
        {
            key_counted.run_once([=]() { tell_change(); });
        }
    };

    void tell_change()
    {
        const uint32_t held = held_now();
        if (held == last_told)
        {
            return;
        }
        last_told = held;
        wf::json_t event;
        event["event"] = EVENT;
        describe(event, held);
        for (auto client : watchers)
        {
            client->send_json(event);
        }
    }

  public:
    void init() override
    {
        repo->register_method(GET_METHOD, on_get);
        repo->register_method(WATCH_METHOD, on_watch);
        repo->register_method(UNWATCH_METHOD, on_unwatch);
        repo->connect(&on_client_disconnected);
        wf::get_core().connect(&on_key);
    }

    void fini() override
    {
        on_key.disconnect();
        key_counted.disconnect();
        on_client_disconnected.disconnect();
        repo->unregister_method(UNWATCH_METHOD);
        repo->unregister_method(WATCH_METHOD);
        repo->unregister_method(GET_METHOD);
        watchers.clear();
    }
};
} // namespace held_modifiers

DECLARE_WAYFIRE_PLUGIN(held_modifiers::plugin_t);
