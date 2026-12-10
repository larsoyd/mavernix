// puts a browser window inside the sdl window the way steam embeds its web view: embed WINDOW PARENT
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <X11/Xlib.h>
#include <X11/Xatom.h>

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    Display *dpy = XOpenDisplay(NULL);
    if (!dpy) return 2;
    Window view = strtoul(argv[1], NULL, 0), parent = strtoul(argv[2], NULL, 0);
    XReparentWindow(dpy, view, parent, 20, 20);
    Atom proxy = XInternAtom(dpy, "XdndProxy", False);
    XChangeProperty(dpy, view, proxy, XA_WINDOW, 32, PropModeReplace, (unsigned char *)&view, 1);
    struct timespec pause = {0, 200000000};
    for (int tries = 0; tries < 30; tries++) {
        XMoveWindow(dpy, view, 20, 20);
        XSync(dpy, False);
        nanosleep(&pause, NULL);
        Window root, now_parent, *children;
        unsigned count;
        XQueryTree(dpy, view, &root, &now_parent, &children, &count);
        if (children) XFree(children);
        XWindowAttributes at;
        XGetWindowAttributes(dpy, view, &at);
        if (now_parent == parent && at.x == 20 && at.y == 20) {
            printf("[embed] view=0x%lx parent=0x%lx at=20,20\n", view, parent);
            return 0;
        }
    }
    fprintf(stderr, "[embed] refused: view=0x%lx did not settle under 0x%lx\n", view, parent);
    return 1;
}
