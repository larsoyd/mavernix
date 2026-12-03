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
    gi.require_version("Gdk", "3.0")
    from gi.repository import GLib
    # the desktop entry an app is matched by comes from its program name, set before gtk starts
    GLib.set_prgname(f"decor-{case}")
    from gi.repository import Gdk, Gtk
    windows = []
    parts = {}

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
        search = Gtk.SearchEntry()
        bar.set_custom_title(search)
        window.set_titlebar(bar)
        window.set_title(title)
        window.add(Gtk.Label(label="content"))
        parts.setdefault(window, dict(bar=bar, act=act, menu=menu, item=item, popover=popover, search=search))
        return window

    builder = """<interface><object class="GtkWindow" id="w"><property name="title">builder</property>
<property name="default-width">480</property><property name="default-height">300</property>
<child type="titlebar"><object class="GtkHeaderBar"><property name="show-close-button">True</property>
<property name="visible">True</property><child><object class="GtkButton"><property name="label">Act</property>
<property name="visible">True</property></object></child></object></child>
<child><object class="GtkLabel"><property name="label">content</property><property name="visible">True</property></object></child>
</object></interface>"""

    if case in ("bar", "replace", "hideshow", "keep-env", "keep-entry", "layout"):
        windows.append(bar_window(case))
    elif case == "utility":
        windows.append(bar_window(case))
        # set twice, so the bar is prepared twice before the hint refuses it
        bar = windows[0].get_titlebar()
        windows[0].set_titlebar(None)
        windows[0].set_titlebar(bar)
        windows[0].set_title(case)
        windows[0].set_type_hint(Gdk.WindowTypeHint.UTILITY)
    elif case == "pointer":
        bar = Gtk.HeaderBar(show_close_button=True)
        bar.connect("button-press-event", lambda *_: False)
        bar.pack_start(Gtk.Button(label="Act"))
        window = Gtk.Window(title=case)
        window.set_default_size(480, 300)
        window.set_titlebar(bar)
        window.set_title(case)
        window.add(Gtk.Label(label="content"))
        windows.append(window)
    elif case == "popup":
        window = Gtk.Window(type=Gtk.WindowType.POPUP, title=case)
        window.set_titlebar(Gtk.HeaderBar(title=case))
        window.add(Gtk.Label(label="content"))
        windows.append(window)
    elif case == "inner":
        window = bar_window(case)
        window.remove(window.get_child())
        inner = Gtk.HeaderBar()
        inner_act = Gtk.Button(label="Inner")
        inner.pack_start(inner_act)
        window.add(inner)
        windows.append(window)
        parts[window].update(inner=inner, inner_act=inner_act)
    elif case == "empty":
        window = Gtk.Window(title=case)
        window.set_default_size(480, 300)
        bar = Gtk.HeaderBar(show_close_button=True, title=case)
        window.set_titlebar(bar)
        content = Gtk.Label(label="content")
        window.add(content)
        windows.append(window)
        parts[window] = dict(bar=bar, content=content)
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
        dialog.connect("response", lambda _d, response: events.append(f"response:{response}"))
        windows.append(dialog)
        parts[dialog] = dict(bar=dialog.get_header_bar(), save=dialog.get_widget_for_response(Gtk.ResponseType.OK))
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

    def place(widget, window):
        if widget is None or not widget.get_mapped():
            return None
        x, y = widget.translate_coordinates(window, 0, 0)
        box = widget.get_allocation()
        return [x, y, box.width, box.height]

    def state():
        listed = []
        for w in windows:
            style = w.get_style_context()
            surface = w.get_window()
            found = dict(title=w.get_title(), titlebar=type(w.get_titlebar()).__name__ if w.get_titlebar() else None,
                         csd=style.has_class("csd"), ssd=style.has_class("mavernix-ssd"),
                         maximized=style.has_class("maximized"), mapped=w.get_mapped(), size=list(w.get_size()),
                         surface=[surface.get_width(), surface.get_height()] if surface else None, events=events)
            bar = w.get_titlebar()
            if isinstance(bar, Gtk.HeaderBar):
                found["layout"] = bar.get_decoration_layout()
            if "inner" in parts.get(w, {}):
                found["inner_layout"] = parts[w]["inner"].get_decoration_layout()
            for name, widget in parts.get(w, {}).items():
                found[name] = place(widget, w) if isinstance(widget, Gtk.Widget) and name != "popover" else None
            if "popover" in parts.get(w, {}):
                found["popover_mapped"] = parts[w]["popover"].get_mapped()
            listed.append(found)
        return listed

    def command(line):
        if line == "hide":
            windows[0].hide()
        elif line == "show":
            windows[0].show()
        elif line == "replace":
            bar = Gtk.HeaderBar(show_close_button=True)
            act = Gtk.Button(label="Act2")
            act.connect("clicked", lambda *_: events.append("act2"))
            bar.pack_start(act)
            bar.show_all()
            windows[0].set_titlebar(bar)
            windows[0].set_title(case)
            parts[windows[0]].update(bar=bar, act=act, menu=None, item=None, search=None)
        elif line == "fill":
            # a wrapping label makes the bar ask for its height for a given width
            act = Gtk.Button()
            act.add(Gtk.Label(label="Act", wrap=True))
            act.connect("clicked", lambda *_: events.append("filled:act"))
            # shown before packing, so only its arrival in the bar announces it
            act.show_all()
            parts[windows[0]]["bar"].pack_start(act)
            parts[windows[0]]["act"] = act
        elif line == "unfill":
            parts[windows[0]]["act"].hide()
        elif line == "remove":
            parts[windows[0]]["bar"].remove(parts[windows[0]]["act"])
            parts[windows[0]]["act"] = None
        elif line == "fill-title":
            search = Gtk.SearchEntry()
            parts[windows[0]]["bar"].set_custom_title(search)
            search.show()
            parts[windows[0]]["search"] = search
        elif line == "unfill-title":
            parts[windows[0]]["bar"].set_custom_title(None)
            parts[windows[0]]["search"] = None
        elif line == "empty-inner":
            parts[windows[0]]["inner_act"].hide()
        elif line == "modal":
            windows[0].set_modal(not windows[0].get_modal())
        elif line == "focus-away":
            other = Gtk.Window(title="other")
            other.set_default_size(200, 100)
            other.show_all()
            parts["other"] = other
        elif line == "focus-back":
            parts.pop("other").destroy()
        elif line == "layout":
            parts[windows[0]]["bar"].set_decoration_layout("menu:minimize,close")
            parts[windows[0]]["bar"].set_show_close_button(True)
        elif line.startswith("title "):
            windows[0].set_title(line.split(" ", 1)[1])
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
