# drags its files offering copy and move like a file manager, args SECONDS FILE...
import sys

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

seconds, files = int(sys.argv[1]), sys.argv[2:]
TYPES = ["text/uri-list", "application/x-kde4-urilist"]


def say(text):
    print(f"[gtk-source] {text}", flush=True)


def data_get(widget, context, data, info, time):
    say(f"data-get type={TYPES[info]}")
    data.set(data.get_target(), 8, "".join(GLib.filename_to_uri(f, None) + "\r\n" for f in files).encode())


GLib.set_prgname("gtk-source")
window = Gtk.Window(title="gtk-source")
window.set_default_size(300, 200)
box = Gtk.EventBox()
window.add(box)
box.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, [Gtk.TargetEntry.new(t, 0, i) for i, t in enumerate(TYPES)],
                    Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
box.connect("drag-begin", lambda *_: say(f"drag begin files={len(files)}"))
box.connect("drag-data-get", data_get)
box.connect("drag-data-delete", lambda *_: say("delete requested"))
box.connect("drag-failed", lambda w, c, result: say(f"drag failed result={int(result)}") or False)
box.connect("drag-end", lambda w, context: say(f"drag end action={int(context.get_selected_action())}"))
window.connect("destroy", Gtk.main_quit)
window.show_all()
GLib.timeout_add_seconds(seconds, Gtk.main_quit)
Gtk.main()
