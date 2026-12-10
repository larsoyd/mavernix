// a child view that takes drops like chromium's x11 window, args PARENT X Y W H EFFECT [DELAY_MS]
#define _GNU_SOURCE
#include <X11/Xatom.h>
#include <X11/Xlib.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static Display *dpy;
static Window self;
static Atom a_aware, a_proxy, a_enter, a_position, a_status, a_leave, a_drop, a_finished, a_selection, a_typelist,
    a_actionlist, a_copy, a_move, a_uri, a_incr, a_target;

static void say(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    printf("[view] ");
    vprintf(fmt, ap);
    putchar('\n');
    fflush(stdout);
    va_end(ap);
}

static int ignore_error(Display *d, XErrorEvent *e) {
    (void)d;
    say("x-error code=%d request=%d", e->error_code, e->request_code);
    return 0;
}

static unsigned long read_atoms(Window w, Atom prop, Atom *out, unsigned long max) {
    Atom type;
    int format;
    unsigned long n = 0, after;
    unsigned char *data = NULL;
    if (XGetWindowProperty(dpy, w, prop, 0, 1024, False, XA_ATOM, &type, &format, &n, &after, &data) != Success ||
        type != XA_ATOM || format != 32) {
        if (data) XFree(data);
        return 0;
    }
    if (n > max) n = max;
    for (unsigned long i = 0; i < n; i++) out[i] = ((long *)data)[i];
    XFree(data);
    return n;
}

static void reply(Window source, Atom type, long l1, long l2, long l3, long l4) {
    XEvent ev = {0};
    ev.xclient.type = ClientMessage;
    ev.xclient.window = source;
    ev.xclient.message_type = type;
    ev.xclient.format = 32;
    ev.xclient.data.l[0] = (long)self;
    ev.xclient.data.l[1] = l1;
    ev.xclient.data.l[2] = l2;
    ev.xclient.data.l[3] = l3;
    ev.xclient.data.l[4] = l4;
    XSendEvent(dpy, source, False, NoEventMask, &ev);
    XFlush(dpy);
}

static int wait_event(int type, XEvent *ev, int ms) {
    for (int waited = 0; waited < ms; waited += 5) {
        if (XCheckTypedWindowEvent(dpy, self, type, ev)) return 1;
        usleep(5000);
    }
    return 0;
}

// the drop's uri list, read straight from the source's selection, incremental transfers included
static char *fetch_uris(Time when, size_t *length) {
    XDeleteProperty(dpy, self, a_target);
    XConvertSelection(dpy, a_selection, a_uri, a_target, self, when);
    XEvent ev;
    if (!wait_event(SelectionNotify, &ev, 5000) || ev.xselection.property == None) return NULL;
    // the owner's write of the reply came before its notice, so that change is not a chunk
    while (XCheckTypedWindowEvent(dpy, self, PropertyNotify, &ev)) {}
    Atom type;
    int format;
    unsigned long n, after;
    unsigned char *data;
    XGetWindowProperty(dpy, self, a_target, 0, 0x1fffffff, True, AnyPropertyType, &type, &format, &n, &after, &data);
    char *text = NULL;
    size_t size = 0;
    if (type != a_incr) {
        text = malloc(n + 1);
        memcpy(text, data, n);
        size = n;
        XFree(data);
    } else {
        XFree(data);
        say("transfer=incr");
        for (;;) {
            do {
                if (!wait_event(PropertyNotify, &ev, 5000)) {
                    say("transfer stalled received=%zu", size);
                    free(text);
                    return NULL;
                }
            } while (ev.xproperty.atom != a_target || ev.xproperty.state != PropertyNewValue);
            XGetWindowProperty(dpy, self, a_target, 0, 0x1fffffff, True, AnyPropertyType, &type, &format, &n, &after,
                               &data);
            if (n == 0) { XFree(data); break; }
            text = realloc(text, size + n + 1);
            memcpy(text + size, data, n);
            size += n;
            XFree(data);
        }
    }
    if (text) text[size] = 0;
    *length = size;
    return text;
}

static void decode(char *text) {
    char *out = text;
    for (char *in = text; *in; in++) {
        unsigned value;
        if (in[0] == '%' && in[1] && in[2] && sscanf(in + 1, "%2x", &value) == 1) {
            *out++ = (char)value;
            in += 2;
        } else {
            *out++ = *in;
        }
    }
    *out = 0;
}

static void report_drop(char *uris) {
    int files = 0;
    char names[8192] = "";
    for (char *line = strtok(uris, "\r\n"); line; line = strtok(NULL, "\r\n")) {
        if (line[0] == '#') continue;
        files++;
        decode(line);
        const char *name = strrchr(line, '/');
        if (strlen(names) + strlen(name) < sizeof names - 2) {
            if (*names) strcat(names, "|");
            strcat(names, name ? name + 1 : line);
        }
    }
    say("drop files=%d names=%s", files, names);
}

int main(int argc, char **argv) {
    if (argc < 7) return 2;
    setvbuf(stdout, NULL, _IOLBF, 0);
    dpy = XOpenDisplay(NULL);
    if (!dpy) return 3;
    XSetErrorHandler(ignore_error);
    Window parent = strtoul(argv[1], NULL, 0);
    const char *effect = argv[6];
    int finish_delay = argc > 7 ? atoi(argv[7]) : 0;
    self = XCreateSimpleWindow(dpy, parent, atoi(argv[2]), atoi(argv[3]), atoi(argv[4]), atoi(argv[5]), 0, 0, 0xffffff);
    XSelectInput(dpy, self, PropertyChangeMask);
#define ATOM(var, name) var = XInternAtom(dpy, name, False)
    ATOM(a_aware, "XdndAware"); ATOM(a_proxy, "XdndProxy"); ATOM(a_enter, "XdndEnter"); ATOM(a_position, "XdndPosition");
    ATOM(a_status, "XdndStatus"); ATOM(a_leave, "XdndLeave"); ATOM(a_drop, "XdndDrop"); ATOM(a_finished, "XdndFinished");
    ATOM(a_selection, "XdndSelection"); ATOM(a_typelist, "XdndTypeList"); ATOM(a_actionlist, "XdndActionList");
    ATOM(a_copy, "XdndActionCopy"); ATOM(a_move, "XdndActionMove"); ATOM(a_uri, "text/uri-list");
    ATOM(a_incr, "INCR"); ATOM(a_target, "XDND_VIEW_DATA");
    long version = 5;
    XChangeProperty(dpy, self, a_aware, XA_ATOM, 32, PropModeReplace, (unsigned char *)&version, 1);
    XChangeProperty(dpy, self, a_proxy, XA_WINDOW, 32, PropModeReplace, (unsigned char *)&self, 1);
    XMapWindow(dpy, self);
    XSync(dpy, False);
    say("ready window=0x%lx", self);

    Window source = None;
    int has_uris = 0, accepted = 0;
    Atom wanted = !strcmp(effect, "move") ? a_move : a_copy, allowed[16];
    unsigned long n_allowed = 0;
    for (;;) {
        XEvent ev;
        XNextEvent(dpy, &ev);
        if (ev.type != ClientMessage || ev.xclient.format != 32) continue;
        XClientMessageEvent *m = &ev.xclient;
        // chromium ignores a message that names another window, as a spec proxy would send
        if (m->window != self) {
            say("ignored window_field=0x%lx", m->window);
            continue;
        }
        Atom t = m->message_type;
        if (t == a_enter) {
            source = m->data.l[0];
            Atom types[64];
            unsigned long n = 0;
            if (m->data.l[1] & 1) n = read_atoms(source, a_typelist, types, 64);
            else for (int i = 2; i < 5; i++) if (m->data.l[i]) types[n++] = m->data.l[i];
            has_uris = 0;
            for (unsigned long i = 0; i < n; i++) has_uris |= types[i] == a_uri;
            n_allowed = read_atoms(source, a_actionlist, allowed, 15);
            say("enter source=0x%lx types=%lu uris=%d", source, n, has_uris);
        } else if (t == a_position && (Window)m->data.l[0] == source) {
            int offered = (Atom)m->data.l[4] == wanted;
            for (unsigned long i = 0; i < n_allowed; i++) offered |= allowed[i] == wanted;
            accepted = has_uris && offered;
            reply(source, a_status, accepted ? 1 : 0, 0, 0, accepted ? (long)wanted : None);
        } else if (t == a_leave && (Window)m->data.l[0] == source) {
            say("leave");
            source = None;
        } else if (t == a_drop && (Window)m->data.l[0] == source) {
            if (finish_delay) usleep(finish_delay * 1000);
            size_t length = 0;
            char *uris = accepted ? fetch_uris(m->data.l[2], &length) : NULL;
            if (uris) report_drop(uris);
            else say("drop refused accepted=%d", accepted);
            reply(source, a_finished, uris ? 1 : 0, uris ? (long)wanted : None, 0, 0);
            free(uris);
            source = None;
        }
    }
}
