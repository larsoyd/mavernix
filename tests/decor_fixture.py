# windows for the decoration tests, one toolkit per process
# usage: decor_fixture.py TOOLKIT CASE, then commands on stdin, one json line back for each
import json
import os
import select
import sys
import threading

toolkit, case = sys.argv[1], sys.argv[2]
events = []


def say(**fields):
    print(json.dumps(fields), flush=True)


def gtk3():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk
    windows = []

    def bar_window(title):
        window = Gtk.Window(title=title)
        window.set_default_size(480, 300)
        bar = Gtk.HeaderBar(show_close_button=True)
        act = Gtk.Button(label="Act")
        act.connect("clicked", lambda *_: events.append(title + ":act"))
        bar.pack_start(act)
        menu = Gtk.MenuButton(label="Menu")
        popover = Gtk.Popover()
        item = Gtk.Button(label="Item")
        item.connect("clicked", lambda *_: events.append(title + ":item"))
        popover.add(item)
        item.show()
        menu.set_popover(popover)
        bar.pack_end(menu)
        bar.set_custom_title(Gtk.SearchEntry())
        window.set_titlebar(bar)
        window.set_title(title)
        window.add(Gtk.Label(label="content"))
        return window

    builder = """<interface><object class="GtkWindow" id="w"><property name="title">builder</property>
<property name="default-width">480</property><property name="default-height">300</property>
<child type="titlebar"><object class="GtkHeaderBar"><property name="show-close-button">True</property>
<property name="visible">True</property><child><object class="GtkButton"><property name="label">Act</property>
<property name="visible">True</property></object></child></object></child>
<child><object class="GtkLabel"><property name="label">content</property><property name="visible">True</property></object></child>
</object></interface>"""

    if case in ("bar", "replace", "hideshow"):
        windows.append(bar_window(case))
    elif case == "two":
        windows += [bar_window("two-a"), bar_window("two-b")]
    elif case == "fixed":
        windows.append(bar_window(case))
        windows[0].set_resizable(False)
    elif case == "builder":
        windows.append(Gtk.Builder.new_from_string(builder, -1).get_object("w"))
        windows[0].set_title(case)
    elif case == "dialog":
        dialog = Gtk.Dialog(title=case, use_header_bar=1)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Save", Gtk.ResponseType.OK)
        dialog.set_default_size(400, 200)
        windows.append(dialog)
    elif case == "message":
        windows.append(Gtk.MessageDialog(text="message", title=case, buttons=Gtk.ButtonsType.OK))
    elif case == "custom":
        window = Gtk.Window(title=case)
        window.set_default_size(480, 300)
        strip = Gtk.Box()
        strip.add(Gtk.Label(label="own title"))
        window.set_titlebar(strip)
        window.add(Gtk.Label(label="content"))
        windows.append(window)
    elif case in ("plain", "undecorated"):
        window = Gtk.Window(title=case)
        window.set_default_size(480, 300)
        window.set_decorated(case == "plain")
        window.add(Gtk.Label(label="content"))
        windows.append(window)
    else:
        sys.exit(f"unknown case {case}")

    def state():
        return [dict(title=w.get_title(), titlebar=type(w.get_titlebar()).__name__ if w.get_titlebar() else None,
                     csd=w.get_style_context().has_class("csd"), mapped=w.get_mapped()) for w in windows]

    def command(line):
        if line == "hide":
            windows[0].hide()
        elif line == "show":
            windows[0].show()
        elif line == "replace":
            bar = Gtk.HeaderBar(show_close_button=True)
            bar.pack_start(Gtk.Button(label="Act2"))
            bar.show_all()
            windows[0].set_titlebar(bar)
            windows[0].set_title(case)
        elif line == "quit":
            say(ok=True)
            Gtk.main_quit()
            return False
        say(windows=state())
        return False

    for window in windows:
        window.show_all()
    threading.Thread(target=lambda: [GLib.idle_add(command, l.strip()) for l in sys.stdin if l.strip()],
                     daemon=True).start()
    say(ready=case)
    Gtk.main()


def gtk4():
    import gi
    gi.require_version("Gtk", "4.0")
    if case == "adw":
        gi.require_version("Adw", "1")
        from gi.repository import Adw
        Adw.init()
    from gi.repository import GLib, Gtk
    if case == "adw":
        window = Adw.Window(title=case)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(Adw.HeaderBar())
        box.append(Gtk.Label(label="content"))
        window.set_content(box)
    else:
        window = Gtk.Window(title=case)
        if case == "gtk4-bar":
            window.set_titlebar(Gtk.HeaderBar())
        window.set_child(Gtk.Label(label="content"))
    window.set_default_size(480, 300)
    loop = GLib.MainLoop()

    def command(line):
        if line == "quit":
            say(ok=True)
            loop.quit()
            return False
        say(windows=[dict(title=window.get_title(), csd=window.has_css_class("csd"), mapped=window.get_mapped())])
        return False

    window.present()
    threading.Thread(target=lambda: [GLib.idle_add(command, l.strip()) for l in sys.stdin if l.strip()],
                     daemon=True).start()
    say(ready=case)
    loop.run()
    # libadwaita segfaults in interpreter teardown, after the checks are done
    os._exit(0)


def qt():
    from PySide6.QtCore import QSocketNotifier
    from PySide6.QtWidgets import QApplication, QLabel
    app = QApplication(["decor-fixture"])
    window = QLabel("content")
    window.setWindowTitle(case)
    window.resize(480, 300)

    def command():
        line = sys.stdin.readline().strip()
        if line in ("quit", ""):
            say(ok=True)
            app.quit()
            return
        say(windows=[dict(title=window.windowTitle(), mapped=window.isVisible())])

    notifier = QSocketNotifier(sys.stdin.fileno(), QSocketNotifier.Type.Read)
    notifier.activated.connect(command)
    window.show()
    say(ready=case)
    app.exec()


def sdl3():
    import ctypes
    sdl = ctypes.CDLL("libSDL3.so.0")
    sdl.SDL_CreateWindow.restype = ctypes.c_void_p
    sdl.SDL_CreateWindow.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_uint64]
    sdl.SDL_GetError.restype = ctypes.c_char_p
    if not sdl.SDL_Init(0x20):
        sys.exit(f"SDL_Init failed: {sdl.SDL_GetError().decode()}")
    window = sdl.SDL_CreateWindow(case.encode(), 480, 300, 0x20)
    if not window:
        sys.exit(f"SDL_CreateWindow failed: {sdl.SDL_GetError().decode()}")
    sdl.SDL_CreateRenderer.restype = ctypes.c_void_p
    sdl.SDL_CreateRenderer.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    renderer = sdl.SDL_CreateRenderer(window, None)
    if not renderer:
        sys.exit(f"SDL_CreateRenderer failed: {sdl.SDL_GetError().decode()}")
    event = ctypes.create_string_buffer(128)
    say(ready=case)
    for _ in range(6000):
        while sdl.SDL_PollEvent(event):
            pass
        # a wayland window maps with its first buffer
        sdl.SDL_RenderClear(ctypes.c_void_p(renderer))
        sdl.SDL_RenderPresent(ctypes.c_void_p(renderer))
        if select.select([sys.stdin], [], [], 0.01)[0]:
            line = sys.stdin.readline().strip()
            if line in ("quit", ""):
                say(ok=True)
                break
            say(windows=[dict(title=case, mapped=True)])
    sdl.SDL_DestroyWindow(ctypes.c_void_p(window))
    sdl.SDL_Quit()


{"gtk3": gtk3, "gtk4": gtk4, "qt": qt, "sdl3": sdl3}[toolkit]()
