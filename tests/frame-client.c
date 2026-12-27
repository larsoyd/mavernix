// bare xdg window that joins or leaves its title bar on commands from stdin
#define _GNU_SOURCE
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>

#include "mavernix-frame-v1-client-protocol.h"
#include "xdg-decoration-unstable-v1-client-protocol.h"
#include "xdg-shell-client-protocol.h"

enum { HEIGHT = 200 };
static int width = 400;

static struct wl_compositor *compositor;
static struct wl_shm *shm;
static struct xdg_wm_base *wm_base;
static struct mavernix_frame_manager_v1 *frames;
static struct zxdg_decoration_manager_v1 *decorations;
static struct zxdg_toplevel_decoration_v1 *decoration;
static struct wl_surface *surface;
static struct xdg_surface *xdg;
static struct xdg_toplevel *toplevel;
static struct mavernix_frame_v1 *frame;
static struct mavernix_frame_v1 *old_frame;
static struct wl_buffer *buffer;
static int configured;

static void global(void *data, struct wl_registry *registry, uint32_t name, const char *interface, uint32_t version)
{
    (void)data;
    (void)version;
    if (!strcmp(interface, wl_compositor_interface.name))
        compositor = wl_registry_bind(registry, name, &wl_compositor_interface, 4);
    else if (!strcmp(interface, wl_shm_interface.name))
        shm = wl_registry_bind(registry, name, &wl_shm_interface, 1);
    else if (!strcmp(interface, xdg_wm_base_interface.name))
        wm_base = wl_registry_bind(registry, name, &xdg_wm_base_interface, 1);
    else if (!strcmp(interface, mavernix_frame_manager_v1_interface.name))
        frames = wl_registry_bind(registry, name, &mavernix_frame_manager_v1_interface, 1);
    else if (!strcmp(interface, zxdg_decoration_manager_v1_interface.name))
        decorations = wl_registry_bind(registry, name, &zxdg_decoration_manager_v1_interface, 1);
}

static void global_remove(void *data, struct wl_registry *registry, uint32_t name)
{
    (void)data;
    (void)registry;
    (void)name;
}

static const struct wl_registry_listener registry_listener = {global, global_remove};

static void ping(void *data, struct xdg_wm_base *base, uint32_t serial)
{
    (void)data;
    xdg_wm_base_pong(base, serial);
}

static const struct xdg_wm_base_listener wm_base_listener = {ping};

static void xdg_configure(void *data, struct xdg_surface *surface_, uint32_t serial)
{
    (void)data;
    xdg_surface_ack_configure(surface_, serial);
    // the compositor holds a move or resize until the client commits its answer
    if (configured)
        wl_surface_commit(surface);
    configured = 1;
}

static const struct xdg_surface_listener xdg_listener = {xdg_configure};

static void toplevel_configure(void *data, struct xdg_toplevel *t, int32_t w, int32_t h, struct wl_array *states)
{
    (void)data;
    (void)t;
    (void)w;
    (void)h;
    (void)states;
}

static void toplevel_close(void *data, struct xdg_toplevel *t)
{
    (void)data;
    (void)t;
}

static const struct xdg_toplevel_listener toplevel_listener = {.configure = toplevel_configure, .close = toplevel_close};

static struct wl_buffer *gray_buffer(void)
{
    const int stride = width * 4, size = stride * HEIGHT;
    int fd = memfd_create("frame-client", 0);
    if (fd < 0 || ftruncate(fd, size) < 0)
        return NULL;
    uint32_t *pixels = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (pixels == MAP_FAILED)
        return NULL;
    for (int i = 0; i < width * HEIGHT; i++)
        pixels[i] = 0xff808080;
    munmap(pixels, size);
    struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, size);
    struct wl_buffer *made = wl_shm_pool_create_buffer(pool, 0, width, HEIGHT, stride, WL_SHM_FORMAT_XRGB8888);
    wl_shm_pool_destroy(pool);
    close(fd);
    return made;
}

static int map_window(struct wl_display *display, const char *title)
{
    xdg = xdg_wm_base_get_xdg_surface(wm_base, surface);
    xdg_surface_add_listener(xdg, &xdg_listener, NULL);
    toplevel = xdg_surface_get_toplevel(xdg);
    xdg_toplevel_add_listener(toplevel, &toplevel_listener, NULL);
    xdg_toplevel_set_title(toplevel, title);
    xdg_toplevel_set_app_id(toplevel, title);
    decoration = zxdg_decoration_manager_v1_get_toplevel_decoration(decorations, toplevel);
    zxdg_toplevel_decoration_v1_set_mode(decoration, ZXDG_TOPLEVEL_DECORATION_V1_MODE_SERVER_SIDE);
    configured = 0;
    wl_surface_commit(surface);
    for (int i = 0; i < 100 && !configured; i++)
        if (wl_display_roundtrip(display) < 0)
            return 0;
    if (!configured)
        return 0;
    wl_surface_attach(surface, buffer, 0, 0);
    wl_surface_damage(surface, 0, 0, width, HEIGHT);
    wl_surface_commit(surface);
    return 1;
}

static void unmap_window(void)
{
    zxdg_toplevel_decoration_v1_destroy(decoration);
    xdg_toplevel_destroy(toplevel);
    xdg_surface_destroy(xdg);
    wl_surface_attach(surface, NULL, 0, 0);
    wl_surface_commit(surface);
}

static void join(unsigned joined)
{
    if (!frame)
        frame = mavernix_frame_manager_v1_get_frame(frames, surface);
    mavernix_frame_v1_set_joined(frame, joined);
}

int main(int argc, char **argv)
{
    if (argc < 2)
        return 2;
    struct wl_display *display = wl_display_connect(NULL);
    if (!display)
    {
        fprintf(stderr, "[frame-client] refused: no wayland display\n");
        return 1;
    }
    struct wl_registry *registry = wl_display_get_registry(display);
    wl_registry_add_listener(registry, &registry_listener, NULL);
    wl_display_roundtrip(display);
    if (!compositor || !shm || !wm_base || !frames || !decorations)
    {
        fprintf(stderr, "[frame-client] refused: missing global compositor=%d shm=%d xdg=%d frames=%d decorations=%d\n",
            !!compositor, !!shm, !!wm_base, !!frames, !!decorations);
        return 1;
    }
    xdg_wm_base_add_listener(wm_base, &wm_base_listener, NULL);
    surface = wl_compositor_create_surface(compositor);
    for (int i = 2; i < argc; i++)
        if (!strcmp(argv[i], "--narrow"))
            width = 160;
    buffer = gray_buffer();
    for (int i = 2; i < argc; i++)
        if (!strcmp(argv[i], "--join-before-map"))
            join(1);
    if (!buffer || !map_window(display, argv[1]))
    {
        fprintf(stderr, "[frame-client] refused: window did not map\n");
        return 1;
    }
    wl_display_roundtrip(display);
    printf("ready\n");
    fflush(stdout);

    char line[128];
    struct pollfd fds[2] = {{wl_display_get_fd(display), POLLIN, 0}, {STDIN_FILENO, POLLIN, 0}};
    for (int round = 0; round < 60000; round++)
    {
        wl_display_flush(display);
        if (poll(fds, 2, 10) < 0)
            break;
        if ((fds[0].revents & POLLIN) && wl_display_dispatch(display) < 0)
            break;
        if (!(fds[1].revents & (POLLIN | POLLHUP)))
            continue;
        if (!fgets(line, sizeof line, stdin) || !strncmp(line, "quit", 4))
            break;
        unsigned joined;
        if (sscanf(line, "join %u", &joined) == 1)
            join(joined);
        else if (!strncmp(line, "drop", 4) && frame)
        {
            mavernix_frame_v1_destroy(frame);
            frame = NULL;
        }
        else if (!strncmp(line, "renew", 5))
        {
            old_frame = frame;
            frame = mavernix_frame_manager_v1_get_frame(frames, surface);
        }
        else if (sscanf(line, "old-join %u", &joined) == 1 && old_frame)
            mavernix_frame_v1_set_joined(old_frame, joined);
        else if (!strncmp(line, "lose-surface", 12))
        {
            unmap_window();
            wl_surface_destroy(surface);
        }
        else if (!strncmp(line, "unmap", 5))
            unmap_window();
        else if (!strncmp(line, "map", 3) && !map_window(display, argv[1]))
            break;
        wl_display_roundtrip(display);
        printf("ok\n");
        fflush(stdout);
    }
    wl_display_disconnect(display);
    return 0;
}
