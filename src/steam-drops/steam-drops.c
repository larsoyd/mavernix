// lets files dropped on a steam window reach the browser view embedded in it
#define _GNU_SOURCE
#include <X11/Xlib.h>
#include <dlfcn.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
#include <xcb/xcb.h>

typedef bool (*event_hook)(void *userdata, XEvent *event);
typedef void (*set_event_hook)(event_hook hook, void *userdata);

#define X11_CALLS(F) F(XCreateWindow) F(XDestroyWindow) F(XSync) F(XInternAtoms) F(XDisplayString) \
    F(XSelectInput) F(XSetErrorHandler)
#define XCB_CALLS(F) F(xcb_connect) F(xcb_disconnect) F(xcb_connection_has_error) F(xcb_send_event_checked) \
    F(xcb_request_check) F(xcb_get_property) F(xcb_get_property_reply) F(xcb_get_property_value) \
    F(xcb_get_property_value_length) F(xcb_change_property) F(xcb_delete_property) F(xcb_translate_coordinates) \
    F(xcb_translate_coordinates_reply) F(xcb_get_window_attributes) F(xcb_get_window_attributes_reply)
#define FIELD(name) __typeof__(name) *name;
static struct { X11_CALLS(FIELD) XCB_CALLS(FIELD) } x;

enum { ENTER, POSITION, STATUS, LEAVE, DROP, FINISHED, AWARE, PROXY, TYPELIST, ACTIONLIST, ACTIONDESC, NAME, NATOMS };
static char *atom_names[NATOMS] = {
    "XdndEnter", "XdndPosition", "XdndStatus", "XdndLeave", "XdndDrop", "XdndFinished",
    "XdndAware", "XdndProxy", "XdndTypeList", "XdndActionList", "XdndActionDescription", "_NET_WM_NAME",
};
static const char library_name[] = "libmavernix-steam-drops.so";
static const char surrogate_name[] = "mavernix-steam-drops";

static struct {
    Display *dpy;
    xcb_connection_t *conn;
    Atom atoms[NATOMS];
    bool refused;
    FILE *trace;
} server;

// one drag session over a steam window, while a child view takes it
static struct {
    Window top, source, child, surrogate;
    long enter[5];
    bool dropped;
} drag;

static void say(FILE *to, const char *fmt, ...) {
    if (!to) return;
    va_list ap;
    va_start(ap, fmt);
    fprintf(to, "[steam-drops] pid=%d ", (int)getpid());
    vfprintf(to, fmt, ap);
    fputc('\n', to);
    fflush(to);
    va_end(ap);
}

static const char *base_name(const char *path) {
    const char *slash = strrchr(path, '/');
    return slash ? slash + 1 : path;
}

enum role { OTHER, CARRIER, TARGET };

static bool is_shell(const char *name) {
    return !strcmp(name, "sh") || !strcmp(name, "bash") || !strcmp(name, "dash");
}

// a path through a folder or file named for steam, where steam keeps its launchers and runtime
static bool steam_owned(const char *path) {
    for (const char *part = path; *part; part += strcspn(part, "/")) {
        part += strspn(part, "/");
        if (!strncasecmp(part, "steam", 5) || !strncasecmp(part, ".steam", 6)) return true;
    }
    return false;
}

// the program sh -c starts, past an exec and without its quotes
static const char *command_word(const char *command, char *word, size_t size) {
    command += strspn(command, " ");
    if (!strncmp(command, "exec ", 5)) command += 5 + strspn(command + 5, " ");
    char quote = *command == '\'' || *command == '"' ? *command++ : 0;
    const char *end = quote ? strchr(command, quote) : command + strcspn(command, " ");
    snprintf(word, size, "%.*s", (int)((end ? end : command + strlen(command)) - command), command);
    return word;
}

// keeps the preload only on the way from steam's launcher to its web helper, so games never inherit it
static enum role role_of(const char *exe, int argc, char **argv) {
    const char *name = base_name(exe);
    if (!strcmp(name, "steamwebhelper")) {
        for (int i = 1; i < argc; i++)
            if (!strncmp(argv[i], "--type=", 7)) return OTHER;
        return TARGET;
    }
    static const char *const carriers[] = {"steam", "srt-client-container", "srt-bwrap", "pv-adverb"};
    for (size_t i = 0; i < sizeof carriers / sizeof *carriers; i++)
        if (!strcmp(name, carriers[i])) return CARRIER;
    bool shell = is_shell(name), command = false;
    if (!shell && strcmp(name, "env")) return OTHER;
    // a shell or env passes it on only into steam's own files, whatever steam names its scripts
    for (int i = 1; i < argc; i++) {
        if (shell && !strcmp(argv[i], "-c")) command = true;
        if (argv[i][0] == '-' || (!shell && is_shell(base_name(argv[i])))) continue;
        char word[4096];
        return steam_owned(command ? command_word(argv[i], word, sizeof word) : argv[i]) ? CARRIER : OTHER;
    }
    return OTHER;
}

// a shell passes on the array main got, not environ, so that is edited in place
static void leave_preload(char **envp) {
    for (char **entry = envp; *entry; entry++) {
        if (strncmp(*entry, "LD_PRELOAD=", 11)) continue;
        char *value = *entry + 11, *copy = strdup(value), *rest = copy, *item, *out = value;
        if (!copy) return;
        while ((item = strsep(&rest, ": "))) {
            if (!*item || !strcmp(base_name(item), library_name)) continue;
            if (out != value) *out++ = ':';
            size_t length = strlen(item);
            memmove(out, item, length);
            out += length;
        }
        *out = 0;
        free(copy);
        if (out == value)
            for (char **next = entry; *next; next++) next[0] = next[1];
        return;
    }
}

static bool bind_calls(void) {
    void *x11 = dlopen("libX11.so.6", RTLD_NOW | RTLD_NOLOAD);
    void *xcb = dlopen("libxcb.so.1", RTLD_NOW | RTLD_NOLOAD);
    if (!x11 || !xcb) {
        say(stderr, "refused: libX11 or libxcb is not loaded, drops stay with SDL");
        return false;
    }
#define BIND(lib, name) \
    if (!(x.name = (__typeof__(name) *)dlsym(lib, #name))) { \
        say(stderr, "refused: %s is missing, drops stay with SDL", #name); \
        return false; \
    }
#define BIND_X11(name) BIND(x11, name)
#define BIND_XCB(name) BIND(xcb, name)
    X11_CALLS(BIND_X11)
    XCB_CALLS(BIND_XCB)
    return true;
}

static bool ready(Display *dpy) {
    if (server.refused) return false;
    if (server.dpy == dpy) return true;
    if (server.dpy || !bind_calls()) {
        say(stderr, "refused: %s, drops stay with SDL", server.dpy ? "events from a second display connection"
                                                                   : "libX11 or libxcb is not loaded");
        server.refused = true;
        return false;
    }
    server.conn = x.xcb_connect(x.XDisplayString(dpy), NULL);
    if (x.xcb_connection_has_error(server.conn)) {
        say(stderr, "refused: cannot open a connection to %s, drops stay with SDL", x.XDisplayString(dpy));
        x.xcb_disconnect(server.conn);
        server.refused = true;
        return false;
    }
    server.dpy = dpy;
    x.XInternAtoms(dpy, atom_names, NATOMS, False, server.atoms);
    return true;
}

// checked requests keep errors about vanished windows on our own connection
static bool send_message(Window dest, Window field, Atom type, const long *data) {
    xcb_client_message_event_t ev = {0};
    ev.response_type = XCB_CLIENT_MESSAGE;
    ev.format = 32;
    ev.window = field;
    ev.type = type;
    for (int i = 0; i < 5; i++) ev.data.data32[i] = (uint32_t)data[i];
    xcb_generic_error_t *err = x.xcb_request_check(server.conn,
        x.xcb_send_event_checked(server.conn, 0, dest, XCB_EVENT_MASK_NO_EVENT, (const char *)&ev));
    if (!err) return true;
    say(server.trace, "send failed dest=0x%lx error=%d", dest, err->error_code);
    free(err);
    return false;
}

static xcb_get_property_reply_t *get_property(Window w, Atom prop) {
    return x.xcb_get_property_reply(server.conn,
        x.xcb_get_property(server.conn, 0, w, prop, XCB_GET_PROPERTY_TYPE_ANY, 0, 4096), NULL);
}

// a toolkit view that takes drops for its parent points XdndProxy at itself
static bool takes_drops(Window w) {
    xcb_get_window_attributes_reply_t *attr = x.xcb_get_window_attributes_reply(server.conn,
        x.xcb_get_window_attributes(server.conn, w), NULL);
    bool viewable = attr && attr->map_state == XCB_MAP_STATE_VIEWABLE;
    free(attr);
    if (!viewable) return false;
    xcb_get_property_reply_t *aware = get_property(w, server.atoms[AWARE]);
    xcb_get_property_reply_t *proxy = get_property(w, server.atoms[PROXY]);
    bool ok = aware && aware->format == 32 && aware->value_len >= 1 && proxy && proxy->format == 32 &&
              proxy->value_len == 1 && *(uint32_t *)x.xcb_get_property_value(proxy) == w;
    free(aware);
    free(proxy);
    return ok;
}

// the store window would open a dropped file as a page, and only it carries the bare product name
// a chat is named for the friend or ends in Chat, so it cannot be picked out by its name
static bool is_store(Window top) {
    static const char store[] = "Steam";
    xcb_get_property_reply_t *name = get_property(top, server.atoms[NAME]);
    bool found = name && name->format == 8 && x.xcb_get_property_value_length(name) == (int)sizeof store - 1 &&
                 !memcmp(x.xcb_get_property_value(name), store, sizeof store - 1);
    free(name);
    return found;
}

static Window view_under(Window top, int root_x, int root_y) {
    Window root = DefaultRootWindow(server.dpy), at = top, found = None;
    for (int depth = 0; depth < 16; depth++) {
        xcb_translate_coordinates_reply_t *t = x.xcb_translate_coordinates_reply(server.conn,
            x.xcb_translate_coordinates(server.conn, root, at, (int16_t)root_x, (int16_t)root_y), NULL);
        Window next = t ? t->child : None;
        free(t);
        if (next == None) break;
        if (takes_drops(next)) found = next;
        at = next;
    }
    return found;
}

static void mirror(Atom prop) {
    xcb_get_property_reply_t *r = get_property(drag.source, prop);
    if (r && r->type != XCB_NONE)
        x.xcb_change_property(server.conn, XCB_PROP_MODE_REPLACE, drag.surrogate, prop, r->type, r->format,
                              r->value_len, x.xcb_get_property_value(r));
    else
        x.xcb_delete_property(server.conn, drag.surrogate, prop);
    free(r);
}

static int ignore_error(Display *dpy, XErrorEvent *error) {
    (void)dpy;
    (void)error;
    return 0;
}

// the view may vanish at any time, so its destruction reaches us through steam's own event queue
static void watch(Window w, long mask) {
    XErrorHandler previous = x.XSetErrorHandler(ignore_error);
    x.XSelectInput(server.dpy, w, mask);
    x.XSync(server.dpy, False);
    x.XSetErrorHandler(previous);
}

static void leave_view(void) {
    if (!drag.child) return;
    long data[5] = {(long)drag.surrogate, 0, 0, 0, 0};
    send_message(drag.child, drag.child, server.atoms[LEAVE], data);
    watch(drag.child, NoEventMask);
    say(server.trace, "leave view=0x%lx", drag.child);
    drag.child = None;
}

static void end_session(void) {
    if (drag.child) watch(drag.child, NoEventMask);
    if (drag.surrogate) x.XDestroyWindow(server.dpy, drag.surrogate);
    memset(&drag, 0, sizeof drag);
}

static void refuse_drop(const char *why) {
    long data[5] = {(long)drag.top, 0, 0, 0, 0};
    send_message(drag.source, drag.source, server.atoms[FINISHED], data);
    say(server.trace, "drop refused reason=%s", why);
    end_session();
}

static void enter_view(Window view) {
    if (!drag.surrogate) {
        // the view answers to this window, which steam's own connection owns, so the answers come back here
        drag.surrogate = x.XCreateWindow(server.dpy, DefaultRootWindow(server.dpy), -10, -10, 1, 1, 0, 0, InputOnly,
                                         CopyFromParent, 0, NULL);
        x.XSync(server.dpy, False);
        x.xcb_change_property(server.conn, XCB_PROP_MODE_REPLACE, drag.surrogate, XCB_ATOM_WM_NAME, XCB_ATOM_STRING, 8,
                              sizeof surrogate_name - 1, surrogate_name);
    }
    mirror(server.atoms[TYPELIST]);
    mirror(server.atoms[ACTIONLIST]);
    mirror(server.atoms[ACTIONDESC]);
    long data[5];
    memcpy(data, drag.enter, sizeof data);
    data[0] = (long)drag.surrogate;
    if (!send_message(view, view, server.atoms[ENTER], data)) return;
    drag.child = view;
    watch(view, StructureNotifyMask);
    say(server.trace, "enter top=0x%lx view=0x%lx source=0x%lx", drag.top, view, drag.source);
}

static void answer_source(XClientMessageEvent *m) {
    long data[5];
    for (int i = 0; i < 5; i++) data[i] = m->data.l[i];
    data[0] = (long)drag.top;
    send_message(drag.source, drag.source, m->message_type, data);
}

static void as_leave(XClientMessageEvent *m, Window source) {
    m->message_type = server.atoms[LEAVE];
    m->data.l[0] = (long)source;
    for (int i = 1; i < 5; i++) m->data.l[i] = 0;
}

static bool from_view(XClientMessageEvent *m) {
    if ((Window)m->data.l[0] != drag.child) return false;
    if (m->message_type == server.atoms[STATUS]) {
        answer_source(m);
        say(server.trace, "status view=0x%lx accept=%ld", drag.child, m->data.l[1] & 1);
    } else if (m->message_type == server.atoms[FINISHED]) {
        answer_source(m);
        say(server.trace, "finished view=0x%lx performed=%ld", drag.child, m->data.l[1] & 1);
        end_session();
    }
    return false;
}

static bool from_source(XClientMessageEvent *m) {
    const Atom t = m->message_type;
    if (t == server.atoms[POSITION]) {
        unsigned long at = (unsigned long)m->data.l[2];
        Window view = view_under(drag.top, (int)(at >> 16), (int)(at & 0xffff));
        if (view != drag.child) {
            leave_view();
            if (view) enter_view(view);
        }
        if (!drag.child) return true;
        mirror(server.atoms[ACTIONLIST]);
        long data[5] = {(long)drag.surrogate, m->data.l[1], m->data.l[2], m->data.l[3], m->data.l[4]};
        if (send_message(drag.child, drag.child, t, data)) return false;
        drag.child = None;
        return true;
    }
    if (t == server.atoms[LEAVE]) {
        leave_view();
        end_session();
        return true;
    }
    if (t == server.atoms[DROP] && !drag.child) {
        end_session();
        return true;
    }
    if (t == server.atoms[DROP]) {
        long data[5] = {(long)drag.surrogate, m->data.l[1], m->data.l[2], m->data.l[3], m->data.l[4]};
        say(server.trace, "drop view=0x%lx", drag.child);
        Window source = drag.source;
        if (send_message(drag.child, drag.child, t, data)) drag.dropped = true;
        else refuse_drop("view_gone");
        // sdl saw this session begin, so it is told it ended rather than left waiting
        as_leave(m, source);
        return true;
    }
    return true;
}

static void view_destroyed(Window view) {
    if (!drag.child || view != drag.child) return;
    say(server.trace, "view destroyed view=0x%lx dropped=%d", view, drag.dropped);
    drag.child = None;
    if (drag.dropped) refuse_drop("view_destroyed");
}

static bool on_event(void *userdata, XEvent *ev) {
    (void)userdata;
    if (ev->type == DestroyNotify) {
        if (server.dpy == ev->xany.display) view_destroyed(ev->xdestroywindow.window);
        return true;
    }
    if (ev->type != ClientMessage || ev->xclient.format != 32 || !ready(ev->xany.display)) return true;
    XClientMessageEvent *m = &ev->xclient;
    if (drag.surrogate && m->window == drag.surrogate) return from_view(m);
    if (m->message_type == server.atoms[ENTER]) {
        end_session();
        if (is_store(m->window)) {
            say(server.trace, "source enter top=0x%lx store window, left with sdl", m->window);
            return true;
        }
        drag.top = m->window;
        drag.source = (Window)m->data.l[0];
        for (int i = 0; i < 5; i++) drag.enter[i] = m->data.l[i];
        say(server.trace, "source enter top=0x%lx source=0x%lx", drag.top, drag.source);
        return true;
    }
    if (!drag.top || m->window != drag.top || (Window)m->data.l[0] != drag.source) return true;
    return from_source(m);
}

static FILE *open_trace(void) {
    const char *where = getenv("MAVERNIX_STEAM_DROPS_LOG");
    if (!where || !*where) return NULL;
    return where[0] == '/' ? fopen(where, "a") : stderr;
}

__attribute__((constructor)) static void start(int argc, char **argv, char **envp) {
    char exe[4096];
    ssize_t n = readlink("/proc/self/exe", exe, sizeof exe - 1);
    exe[n > 0 ? n : 0] = 0;
    const char *off = getenv("MAVERNIX_STEAM_DROPS");
    enum role role = off && !strcmp(off, "0") ? OTHER : role_of(exe, argc, argv);
    server.trace = open_trace();
    say(server.trace, "role=%s exe=%s ppid=%d", role == TARGET ? "target" : role == CARRIER ? "carrier" : "other",
        base_name(exe), (int)getppid());
    if (role != CARRIER) {
        leave_preload(envp);
        if (environ != envp) leave_preload(environ);
    }
    if (role != TARGET) {
        if (server.trace && server.trace != stderr) fclose(server.trace);
        server.trace = NULL;
        return;
    }
    set_event_hook set = (set_event_hook)dlsym(RTLD_DEFAULT, "SDL_SetX11EventHook");
    if (!set) {
        say(stderr, "refused: SDL_SetX11EventHook is missing, drops stay with SDL");
        return;
    }
    set(on_event, NULL);
    say(stderr, "result=hooked");
}
