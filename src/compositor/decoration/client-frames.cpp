#include "client-frames.hpp"

extern "C"
{
#include <wayland-server-core.h>
#include <wlr/types/wlr_compositor.h>
}

#include "mavernix-frame-v1-server-protocol.h"

struct wf::client_frames_t::frame_t
{
    client_frames_t *owner;
    wlr_surface *surface;
    bool joined = false;
    wl_listener surface_destroyed{};
};

namespace
{
using frame_t = wf::client_frames_t::frame_t;

frame_t *frame_of(wl_resource *resource)
{
    return static_cast<frame_t*>(wl_resource_get_user_data(resource));
}

void destroy_resource(wl_client*, wl_resource *resource)
{
    wl_resource_destroy(resource);
}

void set_joined(wl_client*, wl_resource *resource, uint32_t joined)
{
    auto frame = frame_of(resource);
    if (frame->surface)
    {
        frame->owner->set(frame, joined != 0);
    }
}

const struct mavernix_frame_v1_interface frame_calls = {
    .destroy    = destroy_resource,
    .set_joined = set_joined,
};

void frame_gone(wl_resource *resource)
{
    auto frame = frame_of(resource);
    if (frame->surface)
    {
        frame->owner->forget(frame, true);
    }

    delete frame;
}

void surface_gone(wl_listener *listener, void*)
{
    frame_t *frame = wl_container_of(listener, frame, surface_destroyed);
    frame->owner->forget(frame, false);
}

void get_frame(wl_client *client, wl_resource *manager, uint32_t id, wl_resource *surface)
{
    auto resource = wl_resource_create(client, &mavernix_frame_v1_interface, wl_resource_get_version(manager), id);
    if (!resource)
    {
        wl_client_post_no_memory(client);
        return;
    }

    auto owner = static_cast<wf::client_frames_t*>(wl_resource_get_user_data(manager));
    auto frame = new frame_t{owner, wlr_surface_from_resource(surface)};
    wl_resource_set_implementation(resource, &frame_calls, frame, frame_gone);
    owner->attach(frame);
}

const struct mavernix_frame_manager_v1_interface manager_calls = {
    .destroy   = destroy_resource,
    .get_frame = get_frame,
};

void bind_manager(wl_client *client, void *owner, uint32_t version, uint32_t id)
{
    auto resource = wl_resource_create(client, &mavernix_frame_manager_v1_interface, version, id);
    if (!resource)
    {
        wl_client_post_no_memory(client);
        return;
    }

    wl_resource_set_implementation(resource, &manager_calls, owner, nullptr);
}
}

wf::client_frames_t::client_frames_t(wl_display *display, changed_t changed) : changed(std::move(changed))
{
    global = wl_global_create(display, &mavernix_frame_manager_v1_interface, 1, this, bind_manager);
}

wf::client_frames_t::~client_frames_t()
{
    while (!frames.empty())
    {
        forget(frames.begin()->second, false);
    }

    wl_global_destroy(global);
}

std::optional<bool> wf::client_frames_t::joined(wlr_surface *surface) const
{
    auto found = frames.find(surface);
    if (found == frames.end())
    {
        return std::nullopt;
    }

    return found->second->joined;
}

std::vector<wlr_surface*> wf::client_frames_t::surfaces() const
{
    std::vector<wlr_surface*> list;
    for (const auto& [surface, frame] : frames)
    {
        list.push_back(surface);
    }

    return list;
}

void wf::client_frames_t::set(frame_t *frame, bool joined)
{
    frame->joined = joined;
    changed(frame->surface);
}

void wf::client_frames_t::attach(frame_t *frame)
{
    auto found = frames.find(frame->surface);
    if (found != frames.end())
    {
        forget(found->second, true);
    }

    frames[frame->surface] = frame;
    frame->surface_destroyed.notify = surface_gone;
    wl_signal_add(&frame->surface->events.destroy, &frame->surface_destroyed);
}

void wf::client_frames_t::forget(frame_t *frame, bool announce)
{
    auto surface = frame->surface;
    frames.erase(surface);
    wl_list_remove(&frame->surface_destroyed.link);
    frame->surface = nullptr;
    if (announce && frame->joined)
    {
        changed(surface);
    }
}
