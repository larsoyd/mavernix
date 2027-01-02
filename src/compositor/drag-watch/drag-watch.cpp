// tells the shell what a drag carries while it is still held

#include <algorithm>
#include <fcntl.h>
#include <linux/input-event-codes.h>
#include <optional>
#include <string>
#include <unistd.h>
#include <vector>

#include <wayfire/core.hpp>
#include <wayfire/nonstd/wlroots-full.hpp>
#include <wayfire/plugin.hpp>
#include <wayfire/plugins/common/shared-core-data.hpp>
#include <wayfire/plugins/ipc/ipc-helpers.hpp>
#include <wayfire/plugins/ipc/ipc-method-repository.hpp>
#include <wayfire/signal-definitions.hpp>
#include <wayfire/util.hpp>

namespace drag_watch
{
const std::string WATCH_METHOD = "drag-watch/watch";
const std::string READ_METHOD = "drag-watch/read";
const std::string EVENT = "drag-watch";
// a client whose socket cannot hold an event is cut off, and that holds about 200 kB
const size_t MOST_BYTES = 1 << 16;

class plugin_t : public wf::plugin_interface_t
{
    wf::shared_data::ref_ptr_t<wf::ipc::method_repository_t> repo;
    std::vector<wf::ipc::client_interface_t*> watchers;
    wf::wl_listener_wrapper on_start, on_destroy;

    // the one read under way, which ends with the drag at the latest
    int pipe_end = -1;
    wl_event_source *readable = nullptr;
    std::string kind, text;

    static wlr_drag *held_drag()
    {
        return wf::get_core().get_current_seat()->drag;
    }

    void tell(const std::string& state, const std::string& read_kind = "", const std::string& read_text = "")
    {
        wf::json_t event;
        event["event"] = EVENT;
        event["state"] = state;
        if (!read_kind.empty())
        {
            event["kind"] = read_kind;
            event["text"] = read_text;
        }
        for (auto client : watchers)
        {
            client->send_json(event);
        }
    }

    void stop_reading()
    {
        if (readable)
        {
            wl_event_source_remove(readable);
            readable = nullptr;
        }
        if (pipe_end >= 0)
        {
            close(pipe_end);
            pipe_end = -1;
        }
    }

    void finish_reading(bool whole)
    {
        stop_reading();
        tell("read", kind, whole ? text : "");
    }

    static int handle_readable(int fd, uint32_t, void *data)
    {
        auto self = static_cast<plugin_t*>(data);
        char buffer[4096];
        const ssize_t got = read(fd, buffer, sizeof(buffer));
        if (got > 0)
        {
            self->text.append(buffer, got);
            if (self->text.size() > MOST_BYTES)
            {
                self->finish_reading(false);
            }
        }
        else if (got == 0)
        {
            self->finish_reading(true);
        }
        else if (errno != EAGAIN && errno != EINTR)
        {
            self->finish_reading(false);
        }
        return 0;
    }

    static std::optional<std::string> first_offered(wlr_data_source *source, const wf::json_t& wanted)
    {
        for (size_t index = 0; index < wanted.size(); ++index)
        {
            if (!wanted[index].is_string())
            {
                continue;
            }
            const std::string name = wanted[index].as_string();
            auto offered = static_cast<char**>(source->mime_types.data);
            const size_t count = source->mime_types.size / sizeof(char*);
            if (std::any_of(offered, offered + count, [&name](const char *one) { return name == one; }))
            {
                return name;
            }
        }
        return {};
    }

    wf::ipc::method_callback on_read = [=](const wf::json_t& data) {
        if (!data.has_member("kinds") || !data["kinds"].is_array())
        {
            return wf::ipc::json_error("kinds must be a list of names");
        }
        wlr_drag *drag = held_drag();
        if (!drag || !drag->source)
        {
            return wf::ipc::json_error("nothing is being dragged");
        }
        const auto offered = first_offered(drag->source, data["kinds"]);
        if (!offered)
        {
            return wf::ipc::json_error("the drag offers none of these");
        }
        int ends[2];
        if (pipe2(ends, O_CLOEXEC) != 0)
        {
            return wf::ipc::json_error("no pipe");
        }
        stop_reading();
        fcntl(ends[0], F_SETFL, O_NONBLOCK);
        pipe_end = ends[0];
        kind = *offered;
        text.clear();
        readable = wl_event_loop_add_fd(wf::get_core().ev_loop, pipe_end, WL_EVENT_READABLE, handle_readable, this);
        // the source takes over the writing end
        wlr_data_source_send(drag->source, kind.c_str(), ends[1]);
        return wf::ipc::json_ok();
    };

    wf::ipc::method_callback_full on_watch = [=](const wf::json_t&, wf::ipc::client_interface_t *client) {
        if (std::find(watchers.begin(), watchers.end(), client) == watchers.end())
        {
            watchers.push_back(client);
        }
        return wf::ipc::json_ok();
    };

    wf::signal::connection_t<wf::ipc::client_disconnected_signal> on_client_disconnected =
        [=](wf::ipc::client_disconnected_signal *event) {
        watchers.erase(std::remove(watchers.begin(), watchers.end(), event->client), watchers.end());
    };

    // no program hears keys while something is dragged
    wf::signal::connection_t<wf::input_event_signal<wlr_keyboard_key_event>> on_key =
        [=](wf::input_event_signal<wlr_keyboard_key_event> *event) {
        if (held_drag() && (event->event->keycode == KEY_SPACE) &&
            (event->event->state == WL_KEYBOARD_KEY_STATE_PRESSED))
        {
            tell("space");
        }
    };

  public:
    void init() override
    {
        repo->register_method(WATCH_METHOD, on_watch);
        repo->register_method(READ_METHOD, on_read);
        repo->connect(&on_client_disconnected);
        wf::get_core().connect(&on_key);
        on_start.set_callback([=](void *data) {
            on_destroy.disconnect();
            on_destroy.connect(&static_cast<wlr_drag*>(data)->events.destroy);
            tell("started");
        });
        on_destroy.set_callback([=](void*) {
            on_destroy.disconnect();
            stop_reading();
            tell("ended");
        });
        on_start.connect(&wf::get_core().get_current_seat()->events.start_drag);
    }

    void fini() override
    {
        stop_reading();
        on_start.disconnect();
        on_destroy.disconnect();
        on_key.disconnect();
        on_client_disconnected.disconnect();
        repo->unregister_method(READ_METHOD);
        repo->unregister_method(WATCH_METHOD);
        watchers.clear();
    }
};
} // namespace drag_watch

DECLARE_WAYFIRE_PLUGIN(drag_watch::plugin_t);
